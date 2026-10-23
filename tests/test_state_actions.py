"""Synthetic ID/transition witnesses, never protocol answers or Provider calls."""

import copy
import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_active_choice import active_pair
from test_conversation_interpretation import publish_local, state_context
from test_history_relevance import candidate_context, compact_source
from test_navigation_query import catalogue

from citeweave.active_choice import try_active_choice_resolution
from citeweave.conversation_contract import CoreConflict, Scope, SourceRef
from citeweave.conversation_interpretation import IntentFact, InterpretationDraft, RetrievalRewrite, interpret
from citeweave.history_fact_selection import fact_catalogue, materialize_selection, offer_selection
from citeweave.history_relevance import CandidateInput, candidate_messages, resolve_response
from citeweave.interpretation_format import decode_format
from citeweave.settings import settings
from citeweave.state_actions import CONTRACT, materialize_state_actions, offer_state_actions
from citeweave.state_fact_writes import materialize_state_writes


def current(value, kind="entity"):
    return dict(kind=kind, value=value, origin=dict(type="current", occurrence=0))


def action(item_id, operation, quote, occurrence=0):
    return dict(item_id=str(item_id), action=operation, mention=dict(quote=quote, occurrence=occurrence))


def setup(monkeypatch):
    old, _, first, second, entities, pending = active_pair()
    context, candidates = candidate_context(
        old.request.scope,
        sources=(compact_source(first), compact_source(second)),
        previous=second,
        question=old.request.question,
    )
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    monkeypatch.setattr(settings(), "interpretation_state_writes", True)
    monkeypatch.setattr(settings(), "interpretation_fact_selection", False)
    payload = candidates.validate_for(context)
    raw = dict(
        topic_relation="return",
        dependency="required",
        relevant_sources=[first.state.source.model_dump(mode="json")],
        turn_task=current(context.request.question, "task"),
        navigation_queries=[],
        facts=[
            dict(
                kind="constraint",
                value="RFC 9000",
                origin=dict(type="history", source=first.state.source.model_dump(mode="json")),
            )
        ],
        references=[],
        ambiguities=[],
        corrections=[],
        put=[],
        state_actions=[
            action(entities[0].id, "retain", "Device A"),
            action(entities[1].id, "withdraw", "Remove Device B"),
        ],
    )
    navigation = catalogue(Fixture(uuid4(), context.request.scope))
    return context, candidates, payload, raw, navigation, entities, pending


def materialize(value, context, payload):
    return materialize_state_actions(json.dumps(value), context=context, payload=payload, enabled=True)


def resolve(raw, context, candidates, navigation):
    final, draft, _ = resolve_response(
        raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    return final, draft, interpret(final, draft=draft)


def test_explicit_identity_actions_preserve_raw_and_core_proof_required(monkeypatch):
    context, candidates, payload, raw, navigation, entities, pending = setup(monkeypatch)
    original = copy.deepcopy(raw)
    converted = materialize(raw, context, payload)
    value = json.loads(converted)
    assert raw == original
    assert value["facts"][:-1] == raw["facts"]
    assert value["facts"][-1] == dict(
        kind="entity",
        value="Device A",
        origin=dict(
            type="state",
            source=entities_source(payload, entities[0].id),
            state_item_id=str(entities[0].id),
        ),
    )
    assert value["corrections"] == [
        dict(item_id=str(entities[1].id), mention=dict(quote="Remove Device B", occurrence=0))
    ]
    assert value["relevant_sources"] == raw["relevant_sources"]
    final, draft, baseline = resolve(converted, context, candidates, navigation)
    assert baseline.mode == "CLARIFY"  # Actions alone never declare ambiguity resolved.
    assert try_active_choice_resolution(final, draft) is None  # Separate capability stays OFF.
    result = try_active_choice_resolution(final, draft, enabled=True)
    assert result is not None and result.decision.mode == "USE_REWRITE"
    assert result.decision.delta.signals.entities == ("Device A",)
    assert result.decision.delta.signals.constraints == ("RFC 9000",)
    assert set(result.decision.delta.deactivate) == {entities[1].id, pending.id}
    after = publish_local(final, result.decision)
    active = {e.item.id for e in after.state.entries if e.active}
    assert entities[0].id in active and entities[1].id not in active and pending.id not in active
    assert result.receipt.original_topic_relation == "return"


def entities_source(payload, identity):
    return next(
        e.introduced_by.model_dump(mode="json") for e in payload.working_state if e.item.id == identity
    )


def test_disabled_call_is_byte_identical_and_performs_no_parsing():
    raw = "not JSON; previous contract owns this input"
    assert materialize_state_actions(raw, context=None, payload=None) is raw


def test_empty_actions_keep_current_facts_and_original_write_indices(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    context, candidates = candidate_context(scope, question="Remember Device A and Device B")
    payload = candidates.validate_for(context)
    raw = dict(
        topic_relation="shift",
        dependency="none",
        turn_task=current(context.request.question, "task"),
        relevant_sources=[],
        navigation_queries=[],
        facts=[current("Device A"), current("Device B")],
        put=[dict(fact_index=1, key="device")],
        state_actions=[],
    )
    out = json.loads(materialize(raw, context, payload))
    expected = dict(raw)
    del expected["state_actions"]
    assert out == expected
    materialized = json.loads(materialize_state_writes(json.dumps(out), context=context, payload=payload))
    assert materialized["put"][0]["value"] == "Device B"
    assert out["facts"] == raw["facts"] and out["put"] == raw["put"]


@pytest.mark.parametrize("index", [1, 2, True, -1, "0"])
def test_retained_fact_append_cannot_legalize_a_missing_original_put_index(monkeypatch, index):
    context, _, payload, raw, _, _, _ = setup(monkeypatch)
    raw["put"] = [dict(fact_index=index, key="device")]
    with pytest.raises(CoreConflict, match="state_actions_put_index"):
        materialize(raw, context, payload)


def test_retained_append_keeps_valid_existing_fact_write_binding(monkeypatch):
    context, _, payload, raw, _, _, _ = setup(monkeypatch)
    raw["put"] = [dict(fact_index=0, key="standard")]
    out = materialize(raw, context, payload)
    written = json.loads(materialize_state_writes(out, context=context, payload=payload))
    assert written["put"][0]["value"] == "RFC 9000"


@pytest.mark.parametrize("location", ["facts", "references", "ambiguities"])
@pytest.mark.parametrize("origin", ["state", "history", "current"])
def test_withdrawn_original_binding_is_rejected_and_never_filtered(monkeypatch, location, origin):
    context, _, payload, raw, _, entities, _ = setup(monkeypatch)
    fact = dict(kind="entity", value="Device B", origin=dict(type=origin, occurrence=0))
    if origin != "current":
        fact["origin"] = dict(type=origin, source=entities_source(payload, entities[1].id))
        if origin == "state":
            fact["origin"]["state_item_id"] = str(entities[1].id)
    if location == "facts":
        raw["facts"].append(fact)
    else:
        entry = dict(mention=dict(quote="Device A", occurrence=0), candidates=[fact])
        if location == "ambiguities":
            entry["reason"] = "multiple_candidates"
        raw[location] = [entry]
    before = copy.deepcopy(raw)
    with pytest.raises(CoreConflict, match="state_actions_withdrawn_binding"):
        materialize(raw, context, payload)
    assert raw == before


def test_fact_id_alias_is_checked_after_identity_materialization(monkeypatch):
    context, _, payload, raw, _, entities, _ = setup(monkeypatch)
    facts = fact_catalogue(payload)
    index = next(
        i
        for i, f in enumerate(facts, 1)
        if f["kind"] == "entity" and f["value"] == "Device B" and f["origin"]["type"] == "history"
    )
    constraint_index = next(
        i
        for i, f in enumerate(facts, 1)
        if f["kind"] == "constraint" and f["value"] == "RFC 9000" and f["origin"]["type"] == "history"
    )
    raw["facts"] = [dict(fact_id=f"F{constraint_index}"), dict(fact_id=f"F{index}")]
    expanded = materialize_selection(json.dumps(raw), payload)
    with pytest.raises(CoreConflict, match="state_actions_withdrawn_binding"):
        materialize_state_actions(expanded, context=context, payload=payload, enabled=True)
    assert str(entities[1].id) in expanded  # Explicit withdrawal itself stays present.


@pytest.mark.parametrize("operation", ["retain", "withdraw"])
def test_each_id_has_one_action_not_two_incompatible_or_repeated_roles(monkeypatch, operation):
    context, _, payload, raw, _, entities, _ = setup(monkeypatch)
    raw["state_actions"].append(action(entities[0].id, operation, "Device A"))
    with pytest.raises(CoreConflict, match="state_actions_duplicate_identity"):
        materialize(raw, context, payload)


@pytest.mark.parametrize("target", [0, 1])
def test_legacy_correction_and_action_cannot_declare_same_id_twice(monkeypatch, target):
    context, _, payload, raw, _, entities, _ = setup(monkeypatch)
    raw["corrections"] = [
        dict(item_id=str(entities[target].id), mention=dict(quote="Device A", occurrence=0))
    ]
    with pytest.raises(CoreConflict, match="state_actions_legacy_correction_conflict"):
        materialize(raw, context, payload)


@pytest.mark.parametrize("problem", ["unknown", "pending", "mention", "occurrence", "value", "source"])
def test_unavailable_identity_invented_authority_and_absent_current_mention_fail(monkeypatch, problem):
    context, _, payload, raw, _, _, pending = setup(monkeypatch)
    if problem == "unknown":
        raw["state_actions"][0]["item_id"] = str(uuid4())
    elif problem == "pending":
        raw["state_actions"][0]["item_id"] = str(pending.id)
    elif problem == "mention":
        raw["state_actions"][0]["mention"]["quote"] = "not in this question"
    elif problem == "occurrence":
        raw["state_actions"][0]["mention"]["occurrence"] = 1
    elif problem == "value":
        raw["state_actions"][0]["value"] = "invented"
    else:
        raw["state_actions"][0]["source"] = SourceRef(acceptance_id=uuid4(), turn_id=uuid4()).model_dump(
            mode="json"
        )
    with pytest.raises(CoreConflict, match="state_actions_|format_quote_occurrence"):
        materialize(raw, context, payload)


def test_scope_and_previous_projection_are_not_reconstructed_from_wire(monkeypatch):
    context, _, payload, raw, _, _, _ = setup(monkeypatch)
    other = context.model_copy(
        update={
            "request": context.request.model_copy(
                update={"scope": Scope(kb_id=uuid4(), version_ids=context.request.scope.version_ids)}
            )
        }
    )
    with pytest.raises(CoreConflict, match="state_actions_projection"):
        materialize(raw, other, payload)
    changed = payload.model_copy(update={"working_state": payload.working_state[1:]})
    with pytest.raises(CoreConflict, match="state_actions_projection"):
        materialize(raw, context, changed)


def test_source_choice_is_not_added_or_repaired_and_old_guard_still_rejects(monkeypatch):
    context, candidates, payload, raw, navigation, _, _ = setup(monkeypatch)
    raw["relevant_sources"] = []
    converted = materialize(raw, context, payload)
    assert json.loads(converted)["relevant_sources"] == []
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(converted, context, candidates, navigation)


def test_empty_actions_preserve_genuine_multiple_candidates(monkeypatch):
    context, candidates, payload, raw, navigation, entities, _ = setup(monkeypatch)
    raw.update(state_actions=[], facts=[], topic_relation="continue", dependency="unresolved")
    raw["references"] = [
        dict(
            mention=dict(quote="Device A", occurrence=0),
            candidates=[
                dict(
                    kind="entity",
                    value=e.value,
                    origin=dict(type="state", source=entities_source(payload, e.id), state_item_id=str(e.id)),
                )
                for e in entities
            ],
        )
    ]
    converted = materialize(raw, context, payload)
    assert json.loads(converted)["references"] == raw["references"]
    final, draft, decision = resolve(converted, context, candidates, navigation)
    assert decision.mode == "CLARIFY"
    assert try_active_choice_resolution(final, draft, enabled=True) is None
    assert {f.value for a in decision.ambiguities for f in a.candidates} == {"Device A", "Device B"}


def test_true_inactive_return_uses_original_history_rules_not_action_reactivation(monkeypatch):
    old, _, first, second, entities, _ = active_pair()
    shifted = publish_local(
        old, interpret(old, draft=InterpretationDraft(topic_relation="shift", dependency="none"))
    )
    return_context = state_context(old.model_copy(update={"turn_id": uuid4()}), shifted, first, second)
    return_draft = InterpretationDraft(
        topic_relation="return",
        dependency="required",
        facts=(IntentFact(kind="entity", value="Device A", source=first.state.source),),
        rewrite=RetrievalRewrite(
            text=return_context.request.question + "\nDevice A", scope=return_context.request.scope
        ),
    )
    before = interpret(return_context, draft=return_draft)
    assert before.mode == "USE_REWRITE"
    assert try_active_choice_resolution(return_context, return_draft, enabled=True) is None
    raw = dict(
        topic_relation="return",
        dependency="required",
        state_actions=[],
        facts=[
            dict(
                kind="entity",
                value="Device A",
                origin=dict(type="history", source=first.state.source.model_dump(mode="json")),
            )
        ],
    )
    payload = CandidateInput(groups=(), working_state=())
    converted = materialize(raw, return_context, payload)
    actual = interpret(return_context, draft=decode_format(converted, return_context))
    assert actual.model_dump_json() == before.model_dump_json()
    # This helper has no operation that silently activates an inactive item
    # instead of letting the unchanged core validate a true return.
    assert not return_context.history.state_projection
    raw["state_actions"] = [action(entities[0].id, "retain", "Device A")]
    with pytest.raises(CoreConflict, match="state_actions_unavailable"):
        materialize(raw, return_context, payload)


def test_retaining_one_id_does_not_resolve_an_actual_multi_candidate_reference(monkeypatch):
    context, candidates, payload, raw, navigation, entities, _ = setup(monkeypatch)
    raw.update(facts=[], topic_relation="continue", dependency="required")
    raw["state_actions"] = raw["state_actions"][:1]
    raw["references"] = [
        dict(
            mention=dict(quote="Device A", occurrence=0),
            candidates=[
                dict(
                    kind="entity",
                    value=e.value,
                    origin=dict(type="state", source=entities_source(payload, e.id), state_item_id=str(e.id)),
                )
                for e in entities
            ],
        )
    ]
    final, draft, decision = resolve(materialize(raw, context, payload), context, candidates, navigation)
    assert decision.mode == "CLARIFY"
    assert try_active_choice_resolution(final, draft, enabled=True) is None
    assert {f.value for a in decision.ambiguities for f in a.candidates} == {"Device A", "Device B"}


def test_duplicate_json_keys_cannot_hide_a_conflicting_action(monkeypatch):
    context, _, payload, raw, _, _, _ = setup(monkeypatch)
    text = json.dumps(raw)[:-1] + ',"state_actions":[]}'
    with pytest.raises(CoreConflict, match="state_actions_duplicate_key"):
        materialize_state_actions(text, context=context, payload=payload, enabled=True)


def test_preceding_json_decoder_cannot_erase_original_duplicate_key_evidence(monkeypatch):
    context, _, payload, raw, _, _, _ = setup(monkeypatch)
    text = json.dumps(raw)[:-1] + ',"state_actions":[]}'
    reserialized = json.dumps(json.loads(text))
    with pytest.raises(CoreConflict, match="state_actions_duplicate_key"):
        materialize_state_actions(
            reserialized, context=context, payload=payload, enabled=True, original_raw=text
        )


def test_schema_adds_explicit_actions_without_changing_other_original_fields(monkeypatch):
    context, candidates, _, _, navigation, _, _ = setup(monkeypatch)
    value = json.loads(candidate_messages(context, candidates, navigation=navigation)[1]["content"])
    before = copy.deepcopy(value)
    offer_state_actions(value)
    assert value["state_action_contract"] == CONTRACT
    assert value["output_schema"]["properties"]["state_actions"]["items"]["additionalProperties"] is False
    assert set(value["output_schema"]["properties"]["state_actions"]["items"]["properties"]) == {
        "item_id",
        "action",
        "mention",
    }
    assert "state_actions" in value["output_schema"]["required"]
    assert "#/$defs/Mention" in json.dumps(value["output_schema"]["properties"]["state_actions"])
    value.pop("state_action_contract")
    value["output_schema"]["properties"].pop("state_actions")
    value["output_schema"]["required"].remove("state_actions")
    assert value == before


def test_schema_composes_after_fact_selection_and_empty_catalogue(monkeypatch):
    context, candidates, _, _, navigation, _, _ = setup(monkeypatch)
    value = json.loads(candidate_messages(context, candidates, navigation=navigation)[1]["content"])
    offer_selection(value)
    offer_state_actions(value)
    assert value["output_schema"]["properties"]["facts"]["items"] == {"$ref": "#/$defs/FormatFact"}
    value["candidate_history"]["working_state"] = []
    value["output_schema"]["required"].remove("state_actions")
    offer_state_actions(value)
    assert value["output_schema"]["properties"]["state_actions"]["maxItems"] == 0


def test_legacy_valid_state_facts_are_preserved_with_identical_retain_and_core_deduplicates(monkeypatch):
    context, candidates, payload, raw, navigation, entities, _ = setup(monkeypatch)
    # No pending ambiguity in this original accepted first-turn context.
    first = context.previous
    initial = next(s for g in context.history.candidates for s in g.sources if s.ref == first.state.source)
    assert initial is not None
    raw.update(topic_relation="continue", corrections=[], state_actions=raw["state_actions"][:1])
    raw["facts"].append(
        dict(
            kind="entity",
            value="Device A",
            origin=dict(
                type="state",
                source=entities_source(payload, entities[0].id),
                state_item_id=str(entities[0].id),
            ),
        )
    )
    before = copy.deepcopy(raw)
    converted = materialize(raw, context, payload)
    materialized = json.loads(converted)
    assert raw == before and materialized["facts"][:2] == raw["facts"]
    assert materialized["facts"][1] == materialized["facts"][2]
    final, draft, decision = resolve(converted, context, candidates, navigation)
    assert len(draft.facts) == 3
    assert decision.mode == "CLARIFY"  # Genuine existing ambiguity was not removed.
    assert try_active_choice_resolution(final, draft, enabled=True) is None


@pytest.mark.parametrize("fault", ["source", "kind", "value", "identity"])
def test_legacy_state_fact_is_still_individually_validated_before_core_dedup(monkeypatch, fault):
    context, candidates, payload, raw, navigation, entities, _ = setup(monkeypatch)
    raw.update(state_actions=raw["state_actions"][:1], corrections=[])
    item = dict(
        kind="entity",
        value="Device A",
        origin=dict(
            type="state", source=entities_source(payload, entities[0].id), state_item_id=str(entities[0].id)
        ),
    )
    if fault == "source":
        item["origin"]["source"] = SourceRef(acceptance_id=uuid4(), turn_id=uuid4()).model_dump(mode="json")
    elif fault == "kind":
        item["kind"] = "constraint"
    elif fault == "value":
        item["value"] = "invented"
    else:
        item["origin"]["state_item_id"] = str(uuid4())
    raw["facts"].append(item)
    converted = materialize(raw, context, payload)
    assert json.loads(converted)["facts"][:2] == raw["facts"]
    with pytest.raises(
        CoreConflict, match="origin_conflict|state_source_identity|state_value_identity|state_value_conflict"
    ):
        resolve(converted, context, candidates, navigation)
