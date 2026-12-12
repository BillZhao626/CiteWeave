"""Authored state transitions, not live conversation or answer-quality scores."""

import copy
import json
from uuid import uuid4

import pytest
from test_conversation_history import state_step
from test_conversation_interpretation import publish_local
from test_history_relevance import candidate_context, compact_source
from test_state_fact_writes import current, setup

from citeweave.conversation_contract import CoreConflict, ResolvedSignals, Scope, StateValue
from citeweave.conversation_interpretation import InterpretationDraft, StateCorrection, TextSpan, interpret
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import ROOT, settings
from citeweave.state_restoration import restoration_candidates


def retired_case(monkeypatch, tmp_path, *, withdrawal=False):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    item = StateValue(id=uuid4(), kind="constraint", key="canary.backend", value="Canary uses backend A")
    first = state_step(scope, put=(item,))
    first = first.model_copy(
        update={
            "state": first.state.model_copy(
                update={
                    "delta": first.state.delta.model_copy(
                        update={"signals": ResolvedSignals(constraints=(item.value,))}
                    )
                }
            )
        }
    )
    original = compact_source(first)
    shift_context, _ = candidate_context(scope, (original,), previous=first, question="Switch topic")
    shift_context = shift_context.model_copy(
        update={
            "history": shift_context.history.model_copy(update={"selected": shift_context.history.candidates})
        }
    )
    draft = InterpretationDraft(
        topic_relation="continue" if withdrawal else "shift",
        dependency="none",
        corrections=(StateCorrection(item_id=item.id, mention=TextSpan(start=0, end=6)),)
        if withdrawal
        else (),
    )
    retired = publish_local(shift_context, interpret(shift_context, draft=draft))
    context, candidates, navigation = setup(
        monkeypatch,
        sources=(original, compact_source(retired)),
        previous=retired,
        question="Back to Canary: which backend is configured?",
    )
    cfg = settings()
    for name in [
        "interpretation_memory_lifecycle",
        "interpretation_state_replacements",
        "interpretation_state_actions",
    ]:
        monkeypatch.setattr(cfg, name, True)
    monkeypatch.setattr(cfg, "interpretation_state_use_profile", "exclusive-return-v2")
    import citeweave.conversation_runtime as runtime
    import citeweave.history_relevance as relevance

    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    raw = dict(
        topic_relation="return",
        dependency="required",
        relevant_sources=[original.ref.model_dump(mode="json")],
        turn_task=current(context.request.question, "task"),
        navigation_queries=[],
        facts=[],
        put=[],
        corrections=[],
        state_uses=[
            dict(item_id=str(item.id), use="restore_value", mention=dict(quote="Canary", occurrence=0))
        ],
    )
    return context, candidates, navigation, item, raw


def resolve(values):
    context, candidates, navigation, _, value = values
    final, draft, _ = resolve_response(
        json.dumps(value), context=context, candidates=candidates, navigation=navigation, run_id=uuid4()
    )
    return final, draft, interpret(final, draft=draft)


def test_explicit_restore_preserves_original_key_without_reactivating_old_identity(monkeypatch, tmp_path):
    values = retired_case(monkeypatch, tmp_path)
    before = copy.deepcopy(values[4])
    final, draft, decision = resolve(values)
    item = values[3]
    assert values[4] == before
    assert decision.selected_query == values[0].request.question + "\n" + item.value
    assert decision.delta.put[0].key == item.key and not decision.delta.put[0].replaces
    after = publish_local(final, decision)
    assert not next(e for e in after.state.entries if e.item.id == item.id).active
    assert [(e.item.key, e.item.value) for e in after.state.entries if e.active] == [(item.key, item.value)]
    assert draft.topic_relation == "return" and draft.dependency == "required"


def test_withdrawal_is_not_eligible_and_cannot_be_reinterpreted_as_retirement(monkeypatch, tmp_path):
    values = retired_case(monkeypatch, tmp_path, withdrawal=True)
    context, candidates, _, _, _ = values
    assert restoration_candidates(context, candidates.validate_for(context)) == {}
    with pytest.raises(CoreConflict, match="unavailable_target"):
        resolve(values)


def test_withdrawn_status_is_explicit_before_selection_but_invalid_output_is_still_rejected(
    monkeypatch, tmp_path
):
    values = retired_case(monkeypatch, tmp_path, withdrawal=True)
    context, candidates, navigation, item, raw = values
    import citeweave.history_relevance as relevance

    monkeypatch.setattr(relevance, "ROOT", ROOT)
    wire = json.loads(candidate_messages(context, candidates, navigation=navigation)[1]["content"])
    assert wire["effective_state_status"]["active_ids"] == []
    assert wire["effective_state_status"]["restoration_ids"] == []
    assert wire["effective_state_status"]["bindings"][0]["status"] == "INACTIVE_NOT_RESTORABLE"
    assert wire["effective_state_status"]["bindings"][0]["change_relation"] == "continue"
    assert wire["history_fact_catalogue"] == []
    assert wire["unavailable_historical_state_facts"][0]["value"] == item.value
    before = copy.deepcopy(raw)
    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    with pytest.raises(CoreConflict, match="unavailable_target"):
        resolve(values)
    assert raw == before


@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing_source", "source_not_selected"),
        ("invented_id", "unavailable_target"),
        ("wrong_mention", "format_quote_occurrence"),
        ("continue", "requires_declared_return"),
        ("independent", "requires_declared_return"),
        ("duplicate_role", "conflicting_roles"),
        ("duplicate_fact", "duplicate_fact"),
        ("direct_key_drift", "explicit_identity_required"),
    ],
)
def test_no_inferred_source_rewrite_or_new_owner_key(monkeypatch, tmp_path, fault, code):
    values = retired_case(monkeypatch, tmp_path)
    context, candidates, _, item, raw = values
    eligible = restoration_candidates(context, candidates.validate_for(context))
    if fault == "missing_source":
        raw["relevant_sources"] = []
    elif fault == "invented_id":
        raw["state_uses"][0]["item_id"] = str(uuid4())
    elif fault == "wrong_mention":
        raw["state_uses"][0]["mention"]["quote"] = "absent"
    elif fault == "continue":
        raw["topic_relation"] = "continue"
    elif fault == "independent":
        raw["dependency"] = "none"
    elif fault == "duplicate_role":
        raw["state_uses"].append(dict(raw["state_uses"][0], use="inherit_value"))
    elif fault == "duplicate_fact":
        raw["facts"] = [eligible[item.id][1]]
    elif fault == "direct_key_drift":
        raw["state_uses"] = []
        raw["facts"] = [eligible[item.id][1]]
        raw["put"] = [dict(fact_index=0, key="other_owner.backend", replaces=[])]
    with pytest.raises(CoreConflict, match=code):
        resolve(values)


def test_catalogue_distinguishes_retired_and_active_id_namespaces(monkeypatch, tmp_path):
    context, candidates, navigation, item, _ = retired_case(monkeypatch, tmp_path)
    import citeweave.history_relevance as relevance

    monkeypatch.setattr(relevance, "ROOT", ROOT)
    wire = json.loads(candidate_messages(context, candidates, navigation=navigation)[1]["content"])
    assert wire["candidate_history"]["working_state"] == []
    assert wire["state_restoration_catalogue"][0]["item_id"] == str(item.id)
    assert wire["state_restoration_catalogue"][0]["original_key"] == item.key
    assert wire["output_schema"]["properties"]["state_uses"]["maxItems"] == 1


def test_unexpected_core_error_is_not_hidden_as_no_eligible_state(monkeypatch, tmp_path):
    context, candidates, _, _, _ = retired_case(monkeypatch, tmp_path)
    import citeweave.state_restoration as module

    def fail(*args, **kwargs):
        raise CoreConflict("unexpected_core_failure")

    monkeypatch.setattr(module, "interpret", fail)
    with pytest.raises(CoreConflict, match="unexpected_core_failure"):
        restoration_candidates(context, candidates.validate_for(context))


def test_v1_does_not_offer_or_infer_the_new_operation(monkeypatch, tmp_path):
    values = retired_case(monkeypatch, tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_use_profile", "exclusive-v1")
    with pytest.raises(CoreConflict):
        resolve(values)


def test_restored_corrected_withdrawn_binding_never_revives_older_alias(monkeypatch, tmp_path):
    values = retired_case(monkeypatch, tmp_path)
    context, candidates, _, old, _ = values
    sources = tuple(s for g in candidates.history.candidates for s in g.sources)
    final, _, decision = resolve(values)
    restored = publish_local(final, decision)
    sources += (compact_source(restored),)
    active = next(e for e in restored.state.entries if e.active)
    correction, offered, navigation = setup(
        monkeypatch, sources=sources, previous=restored, question="Change Canary to backend B. Explain it."
    )
    declaration = dict(
        topic_relation="continue",
        dependency="none",
        relevant_sources=[active.introduced_by.model_dump(mode="json")],
        turn_task=current(correction.request.question, "task"),
        navigation_queries=[],
        facts=[],
        put=[],
        corrections=[],
        state_uses=[
            dict(
                item_id=str(active.item.id),
                use="replace_target",
                mention=dict(quote="Change Canary", occurrence=0),
                replacement=dict(quote="Canary to backend B", occurrence=0),
            )
        ],
    )
    fixed, _, update = resolve((correction, offered, navigation, old, declaration))
    replaced = publish_local(fixed, update)
    sources += (compact_source(replaced),)
    new = next(e for e in replaced.state.entries if e.active)
    assert new.item.key == old.key
    shifted, offered = candidate_context(
        context.request.scope, sources, previous=replaced, question="Switch topic"
    )
    shifted = shifted.model_copy(
        update={"history": shifted.history.model_copy(update={"selected": shifted.history.candidates})}
    )
    retired = publish_local(
        shifted, interpret(shifted, draft=InterpretationDraft(topic_relation="shift", dependency="none"))
    )
    sources += (compact_source(retired),)
    returned, offered, navigation = setup(
        monkeypatch, sources=sources, previous=retired, question="Back to Canary: which backend?"
    )
    eligible = restoration_candidates(returned, offered.validate_for(returned))
    assert set(eligible) == {new.item.id}
    raw = copy.deepcopy(values[4])
    raw["turn_task"] = current(returned.request.question, "task")
    raw["state_uses"][0]["item_id"] = str(new.item.id)
    raw["relevant_sources"] = [new.introduced_by.model_dump(mode="json")]
    fixed, _, result = resolve((returned, offered, navigation, old, raw))
    live = publish_local(fixed, result)
    sources += (compact_source(live),)
    current_item = next(e for e in live.state.entries if e.active)
    withdrawal, offered, navigation = setup(
        monkeypatch, sources=sources, previous=live, question="Withdraw Canary setting. Explain defaults."
    )
    raw = dict(
        topic_relation="continue",
        dependency="none",
        relevant_sources=[current_item.introduced_by.model_dump(mode="json")],
        turn_task=current(withdrawal.request.question, "task"),
        navigation_queries=[],
        facts=[],
        put=[],
        corrections=[],
        state_uses=[
            dict(
                item_id=str(current_item.item.id),
                use="invalidate_target",
                mention=dict(quote="Withdraw Canary setting", occurrence=0),
            )
        ],
    )
    fixed, _, result = resolve((withdrawal, offered, navigation, old, raw))
    withdrawn = publish_local(fixed, result)
    sources += (compact_source(withdrawn),)
    back, offered, _ = setup(monkeypatch, sources=sources, previous=withdrawn, question="Back to Canary")
    assert restoration_candidates(back, offered.validate_for(back)) == {}
    # An original historical alias cannot outlive a corrected/withdrawn descendant.
    back, offered, navigation = setup(
        monkeypatch, sources=sources, previous=withdrawn, question="Back to Canary"
    )
    alias = dict(
        kind=old.kind,
        value=old.value,
        origin=dict(
            type="history", source=context.previous.state.entries[0].introduced_by.model_dump(mode="json")
        ),
    )
    raw = dict(
        topic_relation="return",
        dependency="required",
        relevant_sources=[alias["origin"]["source"]],
        turn_task=current(back.request.question, "task"),
        navigation_queries=[],
        state_uses=[],
        corrections=[],
        facts=[alias],
        put=[],
    )
    with pytest.raises(CoreConflict, match="obsolete_fact_alias"):
        resolve((back, offered, navigation, old, raw))
