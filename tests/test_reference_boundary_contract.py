"""Authored differential guards; prompt semantics need actual model E2E evidence."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_clarification_recovery import pending_context
from test_conversation_history import source
from test_history_relevance import candidate_context, historical_fact, wire
from test_navigation_query import catalogue

from citeweave.conversation_contract import ResolvedSignals, Scope
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import candidate_messages, resolve_response, response_type
from citeweave.settings import settings

CONTRACTS = ("relevance-v10", "relevance-v12")


def payload(context, *refs, topic="shift", dependency="none", **fields):
    return wire(
        *refs,
        topic=topic,
        dependency=dependency,
        turn_task=dict(
            kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
        ),
        navigation_queries=[],
        **fields,
    )


def differential(monkeypatch, context, candidates, raw, *, rejected=False):
    outline = catalogue(Fixture(uuid4(), context.request.scope))
    before = context.model_dump_json(), candidates.model_dump_json(), raw
    outcomes = []
    for contract in CONTRACTS:
        monkeypatch.setattr(settings(), "interpretation_contract", contract)
        try:
            final, draft, declared = resolve_response(
                raw, context=context, candidates=candidates, run_id=uuid4(), navigation=outline
            )
            decision = interpret(final, draft=draft)
        except ValueError as exc:
            assert rejected
            outcomes.append((type(exc).__name__, str(exc)))
        else:
            assert not rejected
            outcomes.append((decision.model_dump(mode="json"), declared.model_dump(mode="json")))
    assert outcomes[0] == outcomes[1]
    assert before == (context.model_dump_json(), candidates.model_dump_json(), raw)
    return outcomes[0]


def test_same_actual_input_schema_and_outline_only_system_prompt_differs(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, question="Previously discussed a different direction.")
    context, candidates = candidate_context(
        scope, (old,), question="Under Solace v7, how is the named token zeta handled?"
    )
    outline = catalogue(Fixture(uuid4(), scope))
    messages, types = [], []
    for contract in CONTRACTS:
        monkeypatch.setattr(settings(), "interpretation_contract", contract)
        messages.append(candidate_messages(context, candidates, navigation=outline))
        types.append(response_type())
    assert types[0] is types[1]
    assert messages[0][1] == messages[1][1]
    assert messages[0][0] != messages[1][0]
    assert messages[1][0]["content"].startswith(messages[0][0]["content"])
    actual = json.loads(messages[1][1]["content"])
    assert actual["history_fact_catalogue"] == []
    assert actual["published_outline"] == outline.model_payload()


def test_independent_question_retires_previous_ambiguity_with_existing_provenance(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    decision, _ = differential(monkeypatch, context, candidates, payload(context))
    assert decision["mode"] == "USE_ORIGINAL"
    assert decision["selected_query"] == context.request.question
    assert not decision["facts"] and not decision["ambiguities"]
    assert decision["delta"]["relations"][0]["target"] == old.ref.model_dump(mode="json")
    assert decision["delta"]["relations"][0]["kind"] == "correction"


def test_actual_contextual_reference_still_uses_exact_history_origin(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="它如何处理超时？")
    raw = payload(
        context,
        old.ref,
        topic="continue",
        dependency="required",
        references=[dict(mention=dict(quote="它", occurrence=0), candidates=[historical_fact(old)])],
    )
    decision, _ = differential(monkeypatch, context, candidates, raw)
    assert decision["mode"] == "USE_REWRITE"
    assert decision["selected_query"] == context.request.question + "\nDevice A"
    assert decision["sources"] == [old.ref.model_dump(mode="json")]


def test_competing_real_referents_remain_clarification(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    first = source(scope, 1, signals=ResolvedSignals(entities=("Device A",)))
    second = source(scope, 2, signals=ResolvedSignals(entities=("Device B",)))
    context, candidates = candidate_context(scope, (first, second), question="它如何处理超时？")
    raw = payload(
        context,
        first.ref,
        second.ref,
        topic="continue",
        dependency="required",
        references=[
            dict(
                mention=dict(quote="它", occurrence=0),
                candidates=[historical_fact(first), historical_fact(second, "Device B")],
            )
        ],
    )
    decision, _ = differential(monkeypatch, context, candidates, raw)
    assert decision["mode"] == "CLARIFY" and decision["selected_query"] is None
    assert decision["ambiguities"][0]["reason"] == "multiple_candidates"


def test_named_current_concept_bad_wire_is_not_silently_rewritten(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, question="Earlier scope declaration without a structured fact")
    context, candidates = candidate_context(scope, (old,), question="How does token zeta behave?")
    raw = payload(
        context,
        old.ref,
        topic="return",
        dependency="required",
        references=[dict(mention=dict(quote="zeta", occurrence=0), candidates=[])],
    )
    error = differential(monkeypatch, context, candidates, raw, rejected=True)
    assert error[1] == "interpretation_relevance_origin_conflict"


def test_independence_preserves_explicitly_requested_current_persistence(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    context, candidates = candidate_context(
        scope, question="Remember Device A for subsequent questions. How does Device A handle a timeout?"
    )
    item_id = uuid4()
    raw = payload(
        context,
        facts=[dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0))],
        put=[dict(id=str(item_id), kind="entity", key="device", value="Device A", replaces=[])],
    )
    decision, _ = differential(monkeypatch, context, candidates, raw)
    assert decision["mode"] == "USE_ORIGINAL"
    assert decision["delta"]["put"][0]["id"] == str(item_id)
    assert decision["delta"]["put"][0]["value"] == "Device A"


@pytest.mark.parametrize("fault", ["unavailable_source", "invented_literal", "scope", "head"])
def test_reference_definition_cannot_relax_identity_or_literal_guards(monkeypatch, fault):
    context, candidates, old = pending_context(monkeypatch)
    fields = {}
    refs = ()
    if fault == "unavailable_source":
        refs = (old.ref.model_copy(update={"acceptance_id": uuid4()}),)
    elif fault == "invented_literal":
        fields["facts"] = [
            dict(kind="entity", value="Absent text", origin=dict(type="current", occurrence=0))
        ]
    else:
        updates = (
            {"expected_head": uuid4()}
            if fault == "head"
            else {"scope": Scope(kb_id=context.request.scope.kb_id, version_ids=(uuid4(),))}
        )
        context = context.model_copy(update={"request": context.request.model_copy(update=updates)})
    differential(monkeypatch, context, candidates, payload(context, *refs, **fields), rejected=True)


def test_scope_declaration_without_question_still_allows_existing_unresolved_intent(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    context, candidates = candidate_context(scope, question="Next only discuss the client direction.")
    raw = payload(
        context,
        topic="continue",
        dependency="unresolved",
        ambiguities=[dict(reason="unresolved_intent", mention=None, candidates=[])],
    )
    decision, _ = differential(monkeypatch, context, candidates, raw)
    assert decision["mode"] == "CLARIFY" and decision["selected_query"] is None
