"""Origin-bound state writes; no model output is repaired into factual authority."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_conversation_history import source, state_step
from test_history_relevance import candidate_context, compact_source, historical_fact, wire
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, HistoryRelation, ResolvedSignals, Scope, StateValue
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import settings
from citeweave.state_fact_writes import materialize_state_writes


def current(value, kind="entity"):
    return dict(kind=kind, value=value, origin=dict(type="current", occurrence=0))


def setup(monkeypatch, *, sources=(), previous=None, question="Remember Device A and Device B"):
    scope = (
        previous.state.scope
        if previous
        else sources[0].request.scope
        if sources
        else Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    )
    context, candidates = candidate_context(scope, sources, previous=previous, question=question)
    navigation = catalogue(Fixture(uuid4(), scope))
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    monkeypatch.setattr(settings(), "interpretation_state_writes", True)
    return context, candidates, navigation


def draft_wire(context, *sources, **fields):
    return wire(
        *sources,
        topic=fields.pop("topic", "shift"),
        dependency=fields.pop("dependency", "none"),
        turn_task=current(context.request.question, "task"),
        navigation_queries=[],
        **fields,
    )


def resolve(raw, context, candidates, navigation):
    final, draft, _ = resolve_response(
        raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    return interpret(final, draft=draft)


def test_current_facts_assign_stable_turn_scoped_ids_without_model_uuid(monkeypatch):
    context, candidates, navigation = setup(monkeypatch)
    raw = draft_wire(
        context,
        facts=[current("Device A")],
        put=[dict(fact_index=0, key="device")],
    )
    decision = resolve(raw, context, candidates, navigation)
    assert decision.delta.put[0].kind == "entity"
    assert decision.delta.put[0].value == "Device A"
    assert decision.delta.put == resolve(raw, context, candidates, navigation).delta.put
    other_turn = context.model_copy(update={"turn_id": uuid4()})
    assert decision.delta.put[0].id != resolve(raw, other_turn, candidates, navigation).delta.put[0].id


def test_lifecycle_profile_does_not_invent_a_write_from_raw_remember_text(monkeypatch):
    context, candidates, navigation = setup(
        monkeypatch, question="Remember for this conversation that Probe A uses mode X. What is mode X?"
    )
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_memory_lifecycle", True)
    # The observed old model failure must remain an observable failure. The
    # application does not manufacture a semantic declaration from keywords.
    raw = draft_wire(context, facts=[], put=[], state_actions=[])
    assert resolve(raw, context, candidates, navigation).delta.put == ()


def test_same_fact_different_keys_have_distinct_ids_and_duplicate_writes_still_fail(monkeypatch):
    context, candidates, navigation = setup(monkeypatch)
    value = json.loads(draft_wire(context, facts=[current("Device A")]))
    value["put"] = [dict(fact_index=0, key="first"), dict(fact_index=0, key="second")]
    decision = resolve(json.dumps(value), context, candidates, navigation)
    assert len({p.id for p in decision.delta.put}) == 2
    value["put"] = [value["put"][0], value["put"][0]]
    with pytest.raises(CoreConflict, match="state_identity_conflict"):
        resolve(json.dumps(value), context, candidates, navigation)


def test_identity_follows_declared_fact_not_array_position(monkeypatch):
    context, candidates, navigation = setup(monkeypatch)
    value = json.loads(
        draft_wire(
            context,
            facts=[current("Device A"), current("Device B")],
            put=[dict(fact_index=0, key="device")],
        )
    )
    before = resolve(json.dumps(value), context, candidates, navigation).delta.put
    value["facts"].reverse()
    value["put"][0]["fact_index"] = 1
    assert resolve(json.dumps(value), context, candidates, navigation).delta.put == before


@pytest.mark.parametrize(
    "fact,put",
    [
        ([], [dict(fact_index=0, key="topic")]),
        ([], [dict(id=str(uuid4()), kind="topic", key="topic", value="Device A")]),
        ([current("Device A")], [dict(fact_index=True, key="topic")]),
        ([current("Device A")], [dict(fact_index=-1, key="topic")]),
        ([current("Device A")], [dict(fact_index=1, key="topic")]),
        ([current("Device A")], [dict(fact_index=0, key="", replaces=[])]),
        ([current("Device A")], [dict(fact_index=0, key="topic", value="forged")]),
        ([current("not in question")], [dict(fact_index=0, key="topic")]),
        ([dict(kind="entity", value="Device A")], [dict(fact_index=0, key="topic")]),
    ],
)
def test_missing_fact_invalid_origin_index_and_legacy_free_put_are_not_repaired(monkeypatch, fact, put):
    context, candidates, _ = setup(monkeypatch)
    with pytest.raises(CoreConflict, match="state_write_reference|format_quote_occurrence"):
        materialize_state_writes(
            draft_wire(context, facts=fact, put=put),
            context=context,
            payload=candidates.validate_for(context),
        )


def test_reference_candidates_and_turn_task_are_not_state_write_fact_indices(monkeypatch):
    context, candidates, _ = setup(monkeypatch)
    raw = draft_wire(
        context,
        references=[dict(mention=dict(quote="Device A", occurrence=0), candidates=[current("Device A")])],
        put=[dict(fact_index=0, key="device")],
    )
    with pytest.raises(CoreConflict, match="state_write_reference"):
        materialize_state_writes(raw, context=context, payload=candidates.validate_for(context))


def test_mixed_ambiguity_keeps_all_candidates_and_discards_proposed_persistence(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A", "Device B")))
    context, candidates, navigation = setup(monkeypatch, sources=(old,), question="Remember it")
    raw = draft_wire(
        context,
        old.ref,
        topic="continue",
        dependency="unresolved",
        facts=[historical_fact(old)],
        references=[
            dict(
                mention=dict(quote="it", occurrence=0),
                candidates=[historical_fact(old), historical_fact(old, "Device B")],
            )
        ],
        put=[dict(fact_index=0, key="device")],
    )
    result = resolve(raw, context, candidates, navigation)
    assert result.mode == "CLARIFY"
    assert {f.value for f in result.ambiguities[0].candidates} == {"Device A", "Device B"}
    assert len(result.delta.put) == 1 and result.delta.put[0].kind == "ambiguity"


@pytest.mark.parametrize("fact_selection", [False, True])
def test_inherited_fact_and_selected_source_survive_old_guards(monkeypatch, fact_selection):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates, navigation = setup(monkeypatch, sources=(old,), question="Remember it")
    monkeypatch.setattr(settings(), "interpretation_fact_selection", fact_selection)
    chosen = dict(fact_id="F1") if fact_selection else historical_fact(old)
    raw = draft_wire(
        context,
        old.ref,
        topic="continue",
        dependency="required",
        facts=[chosen],
        put=[dict(fact_index=0, key="device")],
    )
    result = resolve(raw, context, candidates, navigation)
    assert result.delta.put[0].value == "Device A" and result.sources == (old.ref,)
    missing_source = json.loads(raw)
    missing_source["relevant_sources"] = []
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(json.dumps(missing_source), context, candidates, navigation)


def test_corrected_historical_fact_cannot_be_reactivated_by_a_write_index(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    new = source(
        scope,
        2,
        signals=ResolvedSignals(entities=("Device B",)),
        relations=(HistoryRelation(target=old.ref, kind="correction"),),
    )
    context, candidates, navigation = setup(monkeypatch, sources=(old, new))
    raw = draft_wire(
        context,
        old.ref,
        topic="continue",
        dependency="required",
        facts=[historical_fact(old)],
        put=[dict(fact_index=0, key="device")],
    )
    with pytest.raises(CoreConflict, match="source_superseded"):
        resolve(raw, context, candidates, navigation)


def test_return_and_continue_semantics_are_unchanged_without_state_writes(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(topic="Device A"))
    context, candidates, navigation = setup(monkeypatch, sources=(old,))
    raw = draft_wire(
        context,
        old.ref,
        topic="return",
        dependency="required",
        facts=[historical_fact(old, "Device A", "topic")],
        put=[],
    )
    actual = resolve(raw, context, candidates, navigation)
    monkeypatch.setattr(settings(), "interpretation_state_writes", False)
    expected = resolve(raw, context, candidates, navigation)
    assert actual == expected
    assert actual.topic_relation == "return" and actual.sources == (old.ref,)


def test_explicit_current_correction_keeps_exact_old_item_and_replaces_guards(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    item = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    previous = state_step(scope, put=(item,))
    old = compact_source(previous)
    context, candidates, navigation = setup(
        monkeypatch, sources=(old,), previous=previous, question="Use Device B"
    )
    value = json.loads(
        draft_wire(
            context,
            old.ref,
            topic="continue",
            facts=[current("Device B")],
            corrections=[dict(item_id=str(item.id), mention=dict(quote="Device B", occurrence=0))],
            put=[dict(fact_index=0, key="device", replaces=[str(item.id)])],
        )
    )
    result = resolve(json.dumps(value), context, candidates, navigation)
    assert result.delta.put[0].replaces == (item.id,)
    assert result.delta.put[0].value == "Device B"
    value["put"][0]["replaces"] = [str(uuid4())]
    with pytest.raises(CoreConflict, match="correction_provenance_missing"):
        resolve(json.dumps(value), context, candidates, navigation)


def test_schema_changes_only_put_contract_and_opt_out_keeps_original_wire(monkeypatch):
    context, candidates, navigation = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_writes", False)
    before = candidate_messages(context, candidates, navigation=navigation)
    monkeypatch.setattr(settings(), "interpretation_state_writes", True)
    after = candidate_messages(context, candidates, navigation=navigation)
    old, new = json.loads(before[1]["content"]), json.loads(after[1]["content"])
    assert after[0]["content"].startswith(before[0]["content"])
    assert new.pop("state_write_contract")
    schema = new["output_schema"]["properties"]["put"]["items"]
    assert set(schema["properties"]) == {"fact_index", "key", "replaces"}
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"fact_index", "key"}
    new["output_schema"]["properties"]["put"] = old["output_schema"]["properties"]["put"]
    assert new == old
    monkeypatch.setattr(settings(), "interpretation_state_writes", False)
    assert candidate_messages(context, candidates, navigation=navigation) == before
