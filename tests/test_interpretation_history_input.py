"""Typed history authority boundaries, not model-quality or E2E claims."""

import copy
import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_conversation_history import source, state_step
from test_conversation_interpretation import publish_local, span
from test_history_relevance import candidate_context, compact_source, historical_fact, wire
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, HistoryRelation, ResolvedSignals, Scope, StateValue
from citeweave.conversation_interpretation import IntentFact, InterpretationDraft, interpret
from citeweave.history_relevance import candidate_history_input, candidate_messages, resolve_response
from citeweave.settings import Settings, settings


@pytest.fixture(autouse=True)
def explicit_v10(monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    monkeypatch.setattr(settings(), "interpretation_history_input", "audit-and-signals-v1")


@pytest.fixture
def scope():
    return Scope(kb_id=uuid4(), version_ids=(uuid4(),))


def projected(context, candidates, monkeypatch):
    outline = catalogue(Fixture(uuid4(), context.request.scope))
    before = context.model_dump_json(), candidates.model_dump_json()
    original = candidate_messages(context, candidates, navigation=outline)
    monkeypatch.setattr(settings(), "interpretation_history_input", "typed-signals-v1")
    current = candidate_messages(context, candidates, navigation=outline)
    old, new = json.loads(original[1]["content"]), json.loads(current[1]["content"])
    expected = copy.deepcopy(old)
    for group in expected["candidate_history"]["groups"]:
        for s in group["sources"]:
            del s["original_question"]
    assert new == expected
    assert original[0] == current[0] and old["output_schema"] == new["output_schema"]
    assert (context.model_dump_json(), candidates.model_dump_json()) == before
    return old, new, outline


def reply(context, *refs, **fields):
    return wire(
        *refs,
        turn_task=dict(
            kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
        ),
        navigation_queries=[],
        **fields,
    )


def compare_decision(context, candidates, raw, outline, monkeypatch):
    results = []
    for profile in ["audit-and-signals-v1", "typed-signals-v1"]:
        monkeypatch.setattr(settings(), "interpretation_history_input", profile)
        final, draft, parsed = resolve_response(
            raw, context=context, candidates=candidates, run_id=uuid4(), navigation=outline
        )
        results.append((final, draft, parsed, interpret(final, draft=draft)))
    assert results[0] == results[1]
    return results[1]


def test_default_and_first_turn_model_input_remain_exact(scope, monkeypatch):
    assert Settings.model_fields["interpretation_history_input"].default == "audit-and-signals-v1"
    context, candidates = candidate_context(scope, question="Explain a checksum.")
    old, new, _ = projected(context, candidates, monkeypatch)
    assert old == new


def test_audit_only_question_is_not_sent_or_promoted_to_a_fact(scope, monkeypatch):
    audit = "AUDIT_ONLY_APPLICATION_POLICY_NOT_AN_ACCEPTED_FACT"
    old_source = source(scope, question=audit, signals=ResolvedSignals())
    context, candidates = candidate_context(
        scope, (old_source,), question="What does the normative rule require?"
    )
    old, new, outline = projected(context, candidates, monkeypatch)
    assert old["candidate_history"]["groups"][0]["sources"][0]["original_question"] == audit
    assert audit not in json.dumps(new) and new["history_fact_catalogue"] == []
    raw = reply(context, old_source.ref, facts=[historical_fact(old_source, audit, "constraint")])
    for profile in ["audit-and-signals-v1", "typed-signals-v1"]:
        monkeypatch.setattr(settings(), "interpretation_history_input", profile)
        final, draft, _ = resolve_response(
            raw, context=context, candidates=candidates, run_id=uuid4(), navigation=outline
        )
        with pytest.raises(CoreConflict, match="incomplete_provenance"):
            interpret(final, draft=draft)
    assert old_source.request.question == audit


def test_a_full_question_that_is_an_actual_signal_remains_available(scope, monkeypatch):
    literal = "The exact accepted prior task question?"
    old_source = source(scope, question=literal, signals=ResolvedSignals(topic=literal))
    context, candidates = candidate_context(scope, (old_source,), question="Continue its topic.")
    _, new, outline = projected(context, candidates, monkeypatch)
    assert new["candidate_history"]["groups"][0]["sources"][0]["signals"]["topic"] == literal
    assert any(f["value"] == literal for f in new["history_fact_catalogue"])
    _, _, _, result = compare_decision(
        context,
        candidates,
        reply(context, old_source.ref, facts=[historical_fact(old_source, literal, "topic")]),
        outline,
        monkeypatch,
    )
    assert result.selected_query.endswith(literal)


@pytest.mark.parametrize("kind,value", [("entity", "Device A"), ("constraint", "only C")])
def test_entity_or_constraint_only_dependency_has_the_same_legal_decision(scope, monkeypatch, kind, value):
    signals = ResolvedSignals(**{"entities" if kind == "entity" else "constraints": (value,)})
    old_source = source(scope, question="Audit description differs from accepted signals", signals=signals)
    context, candidates = candidate_context(scope, (old_source,), question="How does it behave?")
    _, _, outline = projected(context, candidates, monkeypatch)
    _, _, _, result = compare_decision(
        context,
        candidates,
        reply(context, old_source.ref, facts=[historical_fact(old_source, value, kind)]),
        outline,
        monkeypatch,
    )
    assert result.mode == "USE_REWRITE" and result.sources == (old_source.ref,)


@pytest.mark.parametrize("mixed", [False, True])
def test_real_historical_and_mixed_ambiguities_preserve_all_candidates(scope, monkeypatch, mixed):
    old = source(scope, 1, signals=ResolvedSignals(entities=("Device A",)))
    second = source(scope, 2, signals=ResolvedSignals(entities=("Device B",)))
    context, candidates = candidate_context(
        scope,
        (old,) if mixed else (old, second),
        question="Device B 和它，哪个需要重传？" if mixed else "它如何重传？",
    )
    _, _, outline = projected(context, candidates, monkeypatch)
    other = (
        dict(kind="entity", value="Device B", origin=dict(type="current", occurrence=0))
        if mixed
        else historical_fact(second, "Device B")
    )
    raw = reply(
        context,
        old.ref,
        *((second.ref,) if not mixed else ()),
        dependency="unresolved",
        ambiguities=[
            dict(
                reason="multiple_candidates",
                mention=dict(quote="它", occurrence=0),
                candidates=[historical_fact(old), other],
            )
        ],
    )
    _, _, _, result = compare_decision(context, candidates, raw, outline, monkeypatch)
    assert result.mode == "CLARIFY" and len(result.ambiguities[0].candidates) == 2


def test_current_only_state_correction_and_replacement_remain_authorized(scope, monkeypatch):
    item = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    previous = state_step(scope, put=(item,))
    old = compact_source(previous, "Audit question is not a replacement target")
    context, candidates = candidate_context(scope, (old,), previous=previous, question="Use Device B")
    before, after, outline = projected(context, candidates, monkeypatch)
    assert before["candidate_history"]["working_state"] == after["candidate_history"]["working_state"]
    replacement = StateValue(id=uuid4(), kind="entity", key="device", value="Device B", replaces=(item.id,))
    raw = reply(
        context,
        old.ref,
        dependency="none",
        facts=[dict(kind="entity", value="Device B", origin=dict(type="current", occurrence=0))],
        corrections=[dict(item_id=str(item.id), mention=dict(quote="Device B", occurrence=0))],
        put=[replacement.model_dump(mode="json")],
    )
    _, _, _, result = compare_decision(context, candidates, raw, outline, monkeypatch)
    assert result.mode == "USE_ORIGINAL"
    assert any(r.target == old.ref and r.kind == "correction" for r in result.delta.relations)


def test_partial_correction_preserves_full_group_and_active_sibling(scope, monkeypatch):
    removed = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    keep = StateValue(id=uuid4(), kind="constraint", key="limit", value="only C")
    first = state_step(scope, put=(removed, keep))
    second = state_step(
        scope,
        first,
        deactivate=(removed.id,),
        relations=(
            HistoryRelation(target=first.state.source, kind="correction", state_item_ids=(removed.id,)),
        ),
    )
    old, current = compact_source(first), compact_source(second)
    context, candidates = candidate_context(scope, (old, current), previous=second)
    _, new, outline = projected(context, candidates, monkeypatch)
    assert sum(len(g["sources"]) for g in new["candidate_history"]["groups"]) == 2
    raw = reply(context, old.ref, facts=[historical_fact(old, "only C", "constraint", item_id=keep.id)])
    final, _, _, result = compare_decision(context, candidates, raw, outline, monkeypatch)
    assert len(final.history.selected[0].sources) == 2 and result.facts[0].state_item_id == keep.id


def test_return_to_retired_topic_is_not_lost_or_changed_to_continue(scope, monkeypatch):
    initial, _ = candidate_context(scope, question="Explain Device A")
    decision = interpret(
        initial,
        draft=InterpretationDraft(
            topic_relation="shift",
            dependency="none",
            facts=(IntentFact(kind="topic", value="Device A", span=span(initial, "Device A")),),
            put=(StateValue(id=uuid4(), kind="topic", key="topic", value="Device A"),),
        ),
    )
    first = publish_local(initial, decision)
    middle, middle_candidates = candidate_context(
        scope, (compact_source(first),), previous=first, question="Explain a checksum."
    )
    outline = catalogue(Fixture(uuid4(), scope))
    final, draft, _ = resolve_response(
        reply(middle, dependency="none", topic="shift"),
        context=middle,
        candidates=middle_candidates,
        run_id=uuid4(),
        navigation=outline,
    )
    second = publish_local(final, interpret(final, draft=draft))
    old = compact_source(first)
    context, candidates = candidate_context(
        scope,
        (old, compact_source(second)),
        previous=second,
        question="Return to the old device; how does it behave?",
    )
    _, _, outline = projected(context, candidates, monkeypatch)
    _, _, _, result = compare_decision(
        context,
        candidates,
        reply(context, old.ref, topic="return", facts=[historical_fact(old, "Device A", "topic")]),
        outline,
        monkeypatch,
    )
    assert result.topic_relation == "return" and result.sources == (old.ref,)


def test_full_history_bound_is_checked_before_projection(scope, monkeypatch):
    from citeweave.conversation_history import MAX_BYTES

    old = source(scope, question="x" * (MAX_BYTES + 1))
    context, candidates = candidate_context(scope, (old,))
    outline = catalogue(Fixture(uuid4(), scope))
    for profile in ["audit-and-signals-v1", "typed-signals-v1"]:
        monkeypatch.setattr(settings(), "interpretation_history_input", profile)
        with pytest.raises(CoreConflict, match="candidate_payload_cap"):
            candidate_messages(context, candidates, navigation=outline)


def test_unknown_profile_or_other_contract_never_silently_changes_inputs(scope, monkeypatch):
    context, candidates = candidate_context(scope)
    payload = candidates.validate_for(context)
    with pytest.raises(CoreConflict, match="profile_invalid"):
        candidate_history_input(payload, "not-authorized")
    monkeypatch.setattr(settings(), "interpretation_history_input", "typed-signals-v1")
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-mode-v1")
    with pytest.raises(CoreConflict, match="requires_v10"):
        candidate_messages(context, candidates, navigation=catalogue(Fixture(uuid4(), scope)))


@pytest.mark.parametrize("clarify", [False, True])
def test_pending_ambiguity_state_and_its_real_correction_are_preserved(monkeypatch, clarify):
    from test_clarification_recovery import pending_context

    context, candidates, old = pending_context(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    before, after, outline = projected(context, candidates, monkeypatch)
    assert before["candidate_history"]["working_state"] == after["candidate_history"]["working_state"]
    assert after["history_fact_catalogue"] == []
    raw = reply(
        context,
        topic="continue" if clarify else "shift",
        dependency="unresolved" if clarify else "none",
        ambiguities=[dict(reason="pending_ambiguity")] if clarify else [],
    )
    _, _, _, result = compare_decision(context, candidates, raw, outline, monkeypatch)
    assert result.mode == ("CLARIFY" if clarify else "USE_ORIGINAL")
    assert result.facts == ()
    assert any(r.kind == "correction" and r.target == old.ref for r in result.delta.relations)
