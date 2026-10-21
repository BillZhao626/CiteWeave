"""Trusted identity conversion followed by unchanged provenance/state guards."""

import json
from uuid import uuid4

import pytest
from test_conversation_history import source
from test_history_relevance import candidate_context, historical_fact, wire

from citeweave.conversation_contract import CoreConflict, ResolvedSignals, Scope
from citeweave.history_fact_selection import fact_catalogue, materialize_selection, offer_selection
from citeweave.history_relevance import resolve_response
from citeweave.settings import settings


def sample():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)), question="Is Device B failing?")
    context, candidates = candidate_context(scope, (old,))
    return old, context, candidates


def test_exact_selected_identity_preserves_all_old_semantic_results(monkeypatch):
    from conversation_evidence_fixtures import Fixture
    from test_navigation_query import catalogue

    from citeweave.conversation_interpretation import interpret

    old, context, candidates = sample()
    payload = candidates.validate_for(context)
    facts = fact_catalogue(payload)
    wanted = historical_fact(old)
    ident = "F" + str(facts.index(wanted) + 1)
    navigation = catalogue(Fixture(uuid4(), context.request.scope))
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    raw = wire(
        old.ref,
        references=[dict(mention=dict(quote="它", occurrence=0), candidates=[wanted])],
        navigation_queries=[],
        turn_task=dict(
            kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
        ),
    )
    expected = resolve_response(
        raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    value = json.loads(raw)
    value["references"][0]["candidates"] = [dict(fact_id=ident)]
    monkeypatch.setattr(settings(), "interpretation_fact_selection", True)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    actual = resolve_response(
        json.dumps(value), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    assert actual[1] == expected[1]
    before, after = interpret(expected[0], draft=expected[1]), interpret(actual[0], draft=actual[1])
    assert after.selected_query == before.selected_query
    assert after.sources == before.sources
    assert after.bindings == before.bindings
    assert context.history.selected == ()


@pytest.mark.parametrize(
    "fact",
    [
        {"fact_id": "F999"},
        {"fact_id": "F1", "value": "invented"},
        {"fact_id": True},
        {"kind": "constraint", "value": "Is Device B failing?", "origin": {"type": "history"}},
    ],
)
def test_audit_question_cannot_be_selected_or_relabelled_as_a_history_fact(fact):
    _, context, candidates = sample()
    with pytest.raises(CoreConflict, match="fact_selection"):
        materialize_selection(json.dumps(dict(facts=[fact])), candidates.validate_for(context))


def test_empty_catalogue_does_not_turn_action_source_into_fact_permission():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(), question="Only TCP standards, not application policy")
    context, candidates = candidate_context(scope, (old,), question="Current complete question")
    payload = candidates.validate_for(context)
    assert fact_catalogue(payload) == []
    with pytest.raises(CoreConflict):
        materialize_selection(json.dumps(dict(facts=[dict(fact_id="F1")])), payload)
    independent = wire(topic="shift", dependency="none")
    assert json.loads(materialize_selection(independent, payload)) == json.loads(independent)


def test_fact_selection_does_not_supply_missing_relevant_source(monkeypatch):
    _, context, candidates = sample()
    monkeypatch.setattr(settings(), "interpretation_fact_selection", True)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve_response(
            wire(
                facts=[dict(fact_id="F1")],
                navigation_queries=[],
                turn_task=dict(
                    kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
                ),
            ),
            context=context,
            candidates=candidates,
            run_id=uuid4(),
        )


def test_current_fact_corrections_relations_and_ambiguities_are_not_invented():
    _, context, candidates = sample()
    current = dict(kind="constraint", value="它", origin=dict(type="current", occurrence=0))
    raw = dict(
        topic_relation="return",
        dependency="unresolved",
        facts=[current],
        corrections=[dict(item_id=str(uuid4()), mention=dict(quote="它", occurrence=0))],
        ambiguities=[dict(reason="unresolved_intent", candidates=[])],
        relevant_sources=[],
    )
    assert json.loads(materialize_selection(json.dumps(raw), candidates.validate_for(context))) == raw


def test_offered_table_is_the_exact_typed_catalogue_not_audit_or_action_text():
    _, context, candidates = sample()
    from citeweave.history_relevance import RelevanceDraft

    value = dict(
        history_fact_catalogue=fact_catalogue(candidates.validate_for(context)),
        output_schema=RelevanceDraft.model_json_schema(),
    )
    original = list(value["history_fact_catalogue"])
    offer_selection(value)
    assert [{k: v for k, v in f.items() if k != "fact_id"} for f in value["history_fact_choices"]] == original
    assert not any(f["value"] == "Is Device B failing?" for f in value["history_fact_choices"])


def test_real_v10_messages_align_system_wire_with_selection_schema(monkeypatch):
    from conversation_evidence_fixtures import Fixture
    from test_navigation_query import catalogue

    from citeweave.history_relevance import candidate_messages

    _, context, candidates = sample()
    navigation = catalogue(Fixture(uuid4(), context.request.scope))
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    before = candidate_messages(context, candidates, navigation=navigation)
    monkeypatch.setattr(settings(), "interpretation_fact_selection", True)
    after = candidate_messages(context, candidates, navigation=navigation)
    old, new = json.loads(before[1]["content"]), json.loads(after[1]["content"])
    assert after[0]["content"].startswith(before[0]["content"])
    assert "application-materialized facts" in after[0]["content"]
    assert new["candidate_history"] == old["candidate_history"]
    assert new["identity_namespaces"] == old["identity_namespaces"]
    assert [
        dict(kind=f["kind"], value=f["value"], origin=f["origin"]) for f in new["history_fact_choices"]
    ] == old["history_fact_catalogue"]


def test_turn_task_schema_cannot_offer_a_history_id_that_the_response_contract_rejects(monkeypatch):
    from conversation_evidence_fixtures import Fixture
    from test_navigation_query import catalogue

    from citeweave.history_relevance import candidate_messages

    old, context, candidates = sample()
    navigation = catalogue(Fixture(uuid4(), context.request.scope))
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    monkeypatch.setattr(settings(), "interpretation_fact_selection", True)
    messages = candidate_messages(context, candidates, navigation=navigation)
    schema = json.loads(messages[1]["content"])["output_schema"]
    task = schema["properties"]["turn_task"]
    assert set(task["required"]) == {"kind", "value", "origin"}
    assert task["additionalProperties"] is False
    assert task["properties"]["origin"] == {"$ref": "#/$defs/CurrentOrigin"}
    assert "fact_id" not in task["properties"]
    # The shared fact type must still offer identities for actual inheritance.
    assert "fact_id" in schema["$defs"]["FormatFact"]["anyOf"][1]["properties"]

    def resolve(turn_task):
        return resolve_response(
            wire(
                topic="shift",
                dependency="none",
                turn_task=turn_task,
                navigation_queries=[],
            ),
            context=context,
            candidates=candidates,
            run_id=uuid4(),
            navigation=navigation,
        )

    current = dict(kind="task", value=context.request.question, origin=dict(type="current", occurrence=0))
    assert resolve(current)[2].turn_task.model_dump(mode="json") == current
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(dict(fact_id="F1"))
    with pytest.raises(CoreConflict, match="interpretation_turn_task_origin"):
        resolve(historical_fact(old))
