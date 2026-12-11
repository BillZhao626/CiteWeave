"""Correction identity use is not permission to inherit a retired fact."""

import json
from uuid import uuid4

import pytest
from test_conversation_history import state_step
from test_history_relevance import compact_source
from test_state_fact_writes import current, draft_wire, setup

from citeweave.conversation_contract import CoreConflict, Scope, StateValue
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import resolve_response
from citeweave.settings import settings


def scenario(monkeypatch, tmp_path):
    import citeweave.conversation_runtime as runtime

    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    item = StateValue(id=uuid4(), kind="constraint", key="probe-a.mode", value="Probe A uses mode X")
    previous = state_step(scope, put=(item,))
    old = compact_source(previous)
    context, candidates, navigation = setup(
        monkeypatch,
        sources=(old,),
        previous=previous,
        question="Correct Probe A to mode Y. What happens in mode Y?",
    )
    monkeypatch.setattr(settings(), "interpretation_memory_lifecycle", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    raw = json.loads(
        draft_wire(
            context,
            old.ref,
            topic="continue",
            dependency="required",
            facts=[current("Probe A to mode Y", "constraint")],
            corrections=[
                dict(item_id=str(item.id), mention=dict(quote="Correct Probe A to mode Y", occurrence=0))
            ],
            put=[dict(fact_index=0, key="probe-a.mode", replaces=[str(item.id)])],
        )
    )
    return context, candidates, navigation, item, raw


def resolve(values, run_id=None):
    context, candidates, navigation, _, raw = values
    return resolve_response(
        json.dumps(raw),
        context=context,
        candidates=candidates,
        navigation=navigation,
        run_id=run_id or uuid4(),
    )


def test_correction_identity_only_keeps_current_query_and_exact_state_update(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path)
    run_id = uuid4()
    final, draft, _ = resolve(values, run_id)
    decision = interpret(final, draft=draft)
    assert decision.selected_query == values[0].request.question
    assert decision.delta.put[0].replaces == (values[3].id,)
    assert decision.delta.put[0].value == "Probe A to mode Y"
    assert draft.dependency == "none" and values[4]["dependency"] == "required"
    receipt = (
        tmp_path
        / ".runtime/interpretation-operations/explicit-scoped-lifecycle-v2"
        / str(run_id)
        / "receipt.json"
    )
    saved = json.loads(receipt.read_bytes())
    assert saved["changed_fields"] == ["dependency"]
    assert saved["decision_delta_identity"] == decision.delta_identity


@pytest.mark.parametrize("fault", ["wrong_key", "invented_target", "wrong_current_fact", "missing_source"])
def test_identity_operation_does_not_legalize_invalid_corrections(monkeypatch, tmp_path, fault):
    values = scenario(monkeypatch, tmp_path)
    raw = values[4]
    if fault == "wrong_key":
        raw["put"][0]["key"] = "probe-b.mode"
    elif fault == "invented_target":
        raw["corrections"][0]["item_id"] = str(uuid4())
    elif fault == "wrong_current_fact":
        raw["facts"][0]["value"] = "unseen value"
    else:
        raw["relevant_sources"] = []
    with pytest.raises(CoreConflict):
        final, draft, _ = resolve(values)
        interpret(final, draft=draft)


def test_operation_receipt_failure_blocks_effective_use(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path)
    (tmp_path / ".runtime").write_text("blocked", encoding="utf8")
    with pytest.raises(CoreConflict, match="interpretation_operation_receipt_unavailable"):
        resolve(values)


def test_legacy_profile_retains_original_failure(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path)
    monkeypatch.setattr(settings(), "interpretation_memory_lifecycle", False)
    final, draft, _ = resolve(values)
    with pytest.raises(CoreConflict, match="rewrite_required"):
        interpret(final, draft=draft)
