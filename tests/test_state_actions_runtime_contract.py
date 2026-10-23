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


def empty_independent_wire(context):
    return json.loads(draft_wire(context, facts=[], references=[], ambiguities=[], corrections=[], put=[]))


def test_missing_action_container_for_empty_independent_turn_preserves_legacy_core_with_receipt(
    monkeypatch, tmp_path
):
    import citeweave.history_relevance as relevance

    context, candidates, navigation = fresh_context(monkeypatch)
    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    value = empty_independent_wire(context)
    before = copy.deepcopy(value)
    run_id = uuid4()
    final, draft, _ = resolve_response(
        json.dumps(value), context=context, candidates=candidates, run_id=run_id, navigation=navigation
    )
    decision = interpret(final, draft=draft)
    assert decision.mode == "USE_ORIGINAL" and decision.selected_query == context.request.question
    assert decision.scope == context.request.scope and not decision.facts and not decision.sources
    explicit, explicit_draft, _ = resolve_response(
        json.dumps(dict(value, state_actions=[])),
        context=context,
        candidates=candidates,
        run_id=uuid4(),
        navigation=navigation,
    )
    assert interpret(explicit, draft=explicit_draft) == decision
    receipt = json.loads(
        (
            tmp_path / ".runtime/interpretation-state-action-representations" / str(run_id) / "receipt.json"
        ).read_text("utf8")
    )
    assert receipt["revision"] == "validated-independent-empty-actions-v1"
    assert receipt["repairs"][0]["effect"] == "no_action_identity_or_fact_added"
    assert value == before


@pytest.mark.parametrize(
    "fault",
    [
        "dependent",
        "continue",
        "selected_source",
        "facts",
        "references",
        "ambiguities",
        "put",
        "corrections",
        "missing_control",
        "wrong_task",
        "not_full_question",
        "wrong_occurrence",
        "null_array",
    ],
)
def test_missing_actions_do_not_repair_contextual_state_or_incomplete_current_intent(monkeypatch, fault):
    from citeweave.state_actions import materialize_state_actions

    context, candidates, _ = fresh_context(monkeypatch)
    raw = empty_independent_wire(context)
    if fault == "dependent":
        raw["dependency"] = "required"
    elif fault == "continue":
        raw["topic_relation"] = "continue"
    elif fault == "selected_source":
        raw["relevant_sources"] = [dict(acceptance_id=str(uuid4()), turn_id=str(uuid4()))]
    elif fault == "missing_control":
        raw.pop("corrections")
    elif fault == "wrong_task":
        raw["turn_task"]["kind"] = "entity"
    elif fault == "not_full_question":
        raw["turn_task"]["value"] = "Device A"
    elif fault == "wrong_occurrence":
        raw["turn_task"]["origin"]["occurrence"] = 1
    elif fault == "null_array":
        raw["state_actions"] = None
    else:
        raw[fault] = [{}]
    with pytest.raises(CoreConflict, match="interpretation_state_actions_schema"):
        materialize_state_actions(
            json.dumps(raw), context=context, payload=candidates.validate_for(context), enabled=True
        )


@pytest.mark.parametrize("has_ambiguity", [False, True])
def test_missing_empty_container_conversion_cannot_be_used_without_durable_receipt(
    monkeypatch, tmp_path, has_ambiguity
):
    import citeweave.history_relevance as relevance

    context, candidates, navigation = fresh_context(monkeypatch)
    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    (tmp_path / ".runtime").write_text("blocked-parent", encoding="utf8")
    raw = empty_independent_wire(context)
    if has_ambiguity:
        raw["ambiguities"] = [dict(reason="pending_ambiguity", candidates=[])]
    with pytest.raises(CoreConflict, match="interpretation_state_action_receipt_unavailable"):
        resolve_response(
            json.dumps(raw),
            context=context,
            candidates=candidates,
            run_id=uuid4(),
            navigation=navigation,
        )


@pytest.mark.parametrize("reason", ["pending_ambiguity", "unresolved_intent", "unresolved_reference"])
def test_missing_container_preserves_candidate_free_clarification_with_exact_explicit_result(
    monkeypatch, tmp_path, reason
):
    import citeweave.history_relevance as relevance

    context, candidates, navigation = fresh_context(monkeypatch)
    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    value = empty_independent_wire(context)
    value["ambiguities"] = [dict(reason=reason, candidates=[])]
    before = copy.deepcopy(value)
    decisions = []
    for raw in (value, dict(value, state_actions=[])):
        run_id = uuid4()
        final, draft, _ = resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=run_id, navigation=navigation
        )
        decisions.append(interpret(final, draft=draft))
        if "state_actions" not in raw:
            receipt = json.loads(
                (
                    tmp_path
                    / ".runtime/interpretation-state-action-representations"
                    / str(run_id)
                    / "receipt.json"
                ).read_text("utf8")
            )
            assert receipt["revision"] == "validated-candidate-free-empty-actions-v1"
            assert receipt["repairs"][0]["ambiguities_preserved"] == 1
    assert decisions[0] == decisions[1]
    decision = decisions[0]
    assert decision.mode == "CLARIFY" and len(decision.ambiguities) == 1
    assert not decision.facts and decision.scope == context.request.scope
    assert value == before


@pytest.mark.parametrize("fault", ["candidate", "unknown_reason", "null", "missing", "bad_mention"])
def test_missing_container_never_repairs_ambiguous_fact_choice_or_invalid_ambiguity(monkeypatch, fault):
    context, candidates, navigation = fresh_context(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    raw = empty_independent_wire(context)
    raw["ambiguities"] = [dict(reason="pending_ambiguity", candidates=[])]
    if fault == "candidate":
        raw["ambiguities"][0]["candidates"] = [
            dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0))
        ]
    elif fault == "unknown_reason":
        raw["ambiguities"][0]["reason"] = "invented"
    elif fault == "null":
        raw["ambiguities"] = None
    elif fault == "missing":
        del raw["ambiguities"]
    else:
        raw["ambiguities"][0]["mention"] = dict(quote="not in current question", occurrence=0)
    with pytest.raises(CoreConflict):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
        )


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
