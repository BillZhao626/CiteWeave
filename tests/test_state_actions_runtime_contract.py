"""Integrated wire-to-verified-operation checks; no Provider or protocol Gold."""

import copy
import json
from uuid import uuid4

import pytest
from test_conversation_history import source
from test_history_relevance import candidate_context
from test_state_actions import setup
from test_state_fact_writes import draft_wire
from test_state_fact_writes import setup as fresh_context

from citeweave.conversation_contract import CoreConflict, ResolvedSignals
from citeweave.conversation_interpretation import interpret
from citeweave.conversation_runtime import apply_active_choice
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import settings


def test_actual_wire_path_preserves_corrected_object_as_operation_not_inherited_fact(monkeypatch, tmp_path):
    import citeweave.conversation_runtime as runtime

    context, candidates, _, raw, navigation, entities, pending = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_active_choice", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    original = copy.deepcopy(raw)
    messages = candidate_messages(context, candidates, navigation=navigation)
    offered = json.loads(messages[1]["content"])
    assert "state_actions" in offered["output_schema"]["required"]
    assert offered["state_action_contract"] in messages[0]["content"]
    actual_raw = json.dumps(raw)
    final, draft, _ = resolve_response(
        actual_raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    assert interpret(final, draft=draft).mode == "CLARIFY"
    effective = apply_active_choice(final, draft, run_id=uuid4(), raw=actual_raw)
    result = interpret(final, draft=effective)
    assert result.mode == "USE_REWRITE"
    assert result.delta.signals.entities == ("Device A",)
    assert result.delta.signals.constraints == ("RFC 9000",)
    assert set(result.delta.deactivate) == {entities[1].id, pending.id}
    assert not any(f.state_item_id == entities[1].id for f in result.facts)
    assert raw == original


def test_actions_do_not_invent_a_missing_selected_source(monkeypatch):
    context, candidates, _, raw, navigation, *_ = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    raw["relevant_sources"] = []
    with pytest.raises(CoreConflict, match="interpretation_relevance_origin_conflict"):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
        )


def test_selected_ambiguity_source_requires_exact_closed_choice_proof_and_runtime_receipt(
    monkeypatch, tmp_path
):
    import citeweave.conversation_runtime as runtime

    context, candidates, _, raw, navigation, entities, pending = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_active_choice", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    raw["relevant_sources"].append(context.previous.state.source.model_dump(mode="json"))
    before = copy.deepcopy(raw)
    run_id = uuid4()
    final, draft, _ = resolve_response(
        json.dumps(raw), context=context, candidates=candidates, run_id=run_id, navigation=navigation
    )
    assert interpret(final, draft=draft).mode == "CLARIFY"
    assert not (tmp_path / ".runtime/interpretation-operations" / str(run_id)).exists()
    effective = apply_active_choice(final, draft, run_id=run_id, raw=json.dumps(raw))
    decision = interpret(final, draft=effective)
    assert decision.mode == "USE_REWRITE"
    assert set(decision.delta.deactivate) == {entities[1].id, pending.id}
    assert set(decision.sources) == {f.source for f in draft.facts if f.source is not None} | {
        context.previous.state.source
    }
    assert set(decision.sources) == {
        source for group in final.history.selected for source in (s.ref for s in group.sources)
    }
    assert (tmp_path / ".runtime/interpretation-operations" / str(run_id) / "receipt.json").exists()
    assert raw == before


@pytest.mark.parametrize("fault", ["disabled", "no_withdrawal", "missing_origin_choice", "unrelated_choice"])
def test_closed_choice_source_check_still_rejects_unproven_or_unrelated_choices(monkeypatch, fault):
    context, candidates, _, raw, navigation, *_ = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_active_choice", fault != "disabled")
    raw["relevant_sources"].append(context.previous.state.source.model_dump(mode="json"))
    if fault == "no_withdrawal":
        raw["state_actions"] = raw["state_actions"][:1]
    elif fault == "missing_origin_choice":
        raw["relevant_sources"] = raw["relevant_sources"][1:]
    elif fault == "unrelated_choice":
        noise = source(context.request.scope, signals=ResolvedSignals(entities=("Unrelated",)))
        sources = tuple(s for group in context.history.candidates for s in group.sources)
        context, candidates = candidate_context(
            context.request.scope,
            sources=(*sources, noise),
            previous=context.previous,
            question=context.request.question,
        )
        raw["relevant_sources"].append(noise.ref.model_dump(mode="json"))
    with pytest.raises(CoreConflict, match="interpretation_relevance_origin_conflict"):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
        )


def test_proven_source_use_does_not_bypass_mandatory_runtime_operation_receipt(monkeypatch, tmp_path):
    import citeweave.conversation_runtime as runtime

    context, candidates, _, raw, navigation, *_ = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_active_choice", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    raw["relevant_sources"].append(context.previous.state.source.model_dump(mode="json"))
    actual_raw = json.dumps(raw)
    final, draft, _ = resolve_response(
        actual_raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    (tmp_path / ".runtime").write_text("unwritable-parent", encoding="utf-8")
    with pytest.raises(CoreConflict, match="active_choice_receipt_unavailable"):
        apply_active_choice(final, draft, run_id=uuid4(), raw=actual_raw)
    assert interpret(final, draft=draft).mode == "CLARIFY"


def test_new_empty_actions_keep_current_writes_identical_and_disabled_messages_exact(monkeypatch):
    context, candidates, navigation = fresh_context(monkeypatch)
    raw = draft_wire(
        context,
        facts=[dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0))],
        put=[dict(fact_index=0, key="device")],
    )
    original_messages = candidate_messages(context, candidates, navigation=navigation)
    final, draft, _ = resolve_response(
        raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    expected = interpret(final, draft=draft)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    wire = dict(json.loads(raw), state_actions=[])
    final, draft, _ = resolve_response(
        json.dumps(wire), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    assert interpret(final, draft=draft) == expected
    monkeypatch.setattr(settings(), "interpretation_state_actions", False)
    assert candidate_messages(context, candidates, navigation=navigation) == original_messages
