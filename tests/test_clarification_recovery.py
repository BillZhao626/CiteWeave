"""Authored clarification/provenance boundaries; not answer-quality scores."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_conversation_history import state_step
from test_history_relevance import candidate_context, compact_source, wire
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, Scope, StateValue
from citeweave.conversation_evidence import produce
from citeweave.conversation_interpretation import Ambiguity, AmbiguityBundle, interpret
from citeweave.history_relevance import resolve_response
from citeweave.settings import settings

PROFILE = "provenance-and-payload-v2"
VALIDATED = "validated-provenance-v3"


def pending_context(monkeypatch, *, kind="ambiguity"):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v3")
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    value = (
        AmbiguityBundle(items=(Ambiguity(reason="unresolved_intent"),)).model_dump_json()
        if kind == "ambiguity"
        else "Original entity"
    )
    previous = state_step(scope, put=(StateValue(id=uuid4(), kind=kind, key="context", value=value),))
    source = compact_source(previous)
    context, candidates = candidate_context(scope, (source,), previous=previous, question="Clarify intent.")
    return context, candidates, source


def response(context, *refs, **changes):
    fields = dict(
        turn_task=dict(
            kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
        ),
        facts=[],
        references=[],
        ambiguities=[dict(reason="pending_ambiguity", mention=None, candidates=[])],
        put=[],
        corrections=[],
    )
    fields.update(changes)
    return wire(*refs, topic="return", dependency="required", **fields)


def resolve(context, candidates, raw, profile="strict-v1", **kwargs):
    return resolve_response(
        raw,
        context=context,
        candidates=candidates,
        run_id=uuid4(),
        clarification_profile=profile,
        **kwargs,
    )


def test_existing_automatic_ambiguity_correction_is_a_real_provenance_use(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    raw = response(context, old.ref)
    original_state = old.acceptance.state.model_dump_json()
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(context, candidates, raw)
    final, draft, parsed = resolve(context, candidates, raw, PROFILE)
    decision = interpret(final, draft=draft)
    assert parsed.relevant_sources == (old.ref,)  # No dropped choice or rewritten model output.
    assert decision.mode == "CLARIFY" and decision.selected_query is None
    assert decision.facts == () and decision.delta.signals.task is None
    assert decision.sources == (old.ref,)
    assert len(decision.delta.relations) == 1
    relation = decision.delta.relations[0]
    assert relation.kind == "correction" and relation.target == old.ref
    assert relation.state_item_ids == tuple(e.item.id for e in context.history.state_projection)
    assert decision.control_result.kind == "clarification"
    assert old.acceptance.state.model_dump_json() == original_state
    assert not context.history.selected


def test_other_working_state_is_not_permission_for_unused_history(monkeypatch):
    context, candidates, old = pending_context(monkeypatch, kind="entity")
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(context, candidates, response(context, old.ref), PROFILE)


def test_no_declared_ambiguity_does_not_relax_source_usage_guard(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(context, candidates, response(context, old.ref, ambiguities=[]), PROFILE)


@pytest.mark.parametrize("reference", [False, True])
def test_domain_validates_pending_or_reference_ambiguity_before_provenance_use(monkeypatch, reference):
    context, candidates, old = pending_context(monkeypatch)
    references = [dict(mention=dict(quote="intent", occurrence=0), candidates=[])] if reference else []
    raw = response(context, old.ref, ambiguities=[], references=references)
    unchanged = old.acceptance.model_dump_json()
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(context, candidates, raw, PROFILE)
    final, draft, parsed = resolve(context, candidates, raw, VALIDATED)
    decision = interpret(final, draft=draft)
    assert parsed.relevant_sources == (old.ref,)
    assert not parsed.ambiguities and not parsed.facts and not parsed.corrections
    assert decision.mode == "CLARIFY" and decision.selected_query is None
    assert not decision.facts and decision.delta.signals.task is None
    assert decision.sources == (old.ref,)
    assert decision.delta.relations[0].kind == "correction"
    assert decision.delta.relations[0].target == old.ref
    assert old.acceptance.model_dump_json() == unchanged


def test_validated_profile_cannot_use_unretired_entity_as_automatic_correction(monkeypatch):
    context, candidates, old = pending_context(monkeypatch, kind="entity")
    with pytest.raises(CoreConflict, match="relevance_origin_conflict"):
        resolve(context, candidates, response(context, old.ref), VALIDATED)


def test_validated_profile_still_rejects_unavailable_choice_before_domain(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    invented = old.ref.model_copy(update={"acceptance_id": uuid4()})
    with pytest.raises(CoreConflict, match="relevance_source_unavailable"):
        resolve(context, candidates, response(context, invented, ambiguities=[]), VALIDATED)


def test_validated_profile_does_not_hide_invalid_correction(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    raw = response(
        context,
        old.ref,
        ambiguities=[],
        corrections=[dict(item_id=str(uuid4()), mention=dict(quote="intent", occurrence=0))],
    )
    with pytest.raises(CoreConflict, match="correction_unavailable"):
        resolve(context, candidates, raw, VALIDATED)


def test_validated_profile_does_not_invent_a_current_literal(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    raw = response(
        context,
        old.ref,
        ambiguities=[],
        facts=[dict(kind="entity", value="Invented literal", origin=dict(type="current", occurrence=0))],
    )
    with pytest.raises(CoreConflict, match="format_quote_occurrence"):
        resolve(context, candidates, raw, VALIDATED)


def test_validated_profile_keeps_candidate_scope_and_head_guards(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    tampered = context.model_copy(
        update={"request": context.request.model_copy(update={"expected_head": uuid4()})}
    )
    with pytest.raises(CoreConflict, match="^head_conflict$"):
        resolve(tampered, candidates, response(context, old.ref, ambiguities=[]), VALIDATED)


def test_recovery_does_not_authorize_unavailable_source(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    invented = old.ref.model_copy(update={"acceptance_id": uuid4()})
    with pytest.raises(CoreConflict, match="relevance_source_unavailable"):
        resolve(context, candidates, response(context, invented), PROFILE)


def test_current_literal_validation_still_runs_after_provenance_recognition(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    raw = response(
        context,
        old.ref,
        facts=[dict(kind="entity", value="Invented literal", origin=dict(type="current", occurrence=0))],
    )
    with pytest.raises(CoreConflict, match="format_quote_occurrence"):
        resolve(context, candidates, raw, PROFILE)


def test_unrelated_correction_is_not_hidden_by_clarification(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    raw = response(
        context,
        old.ref,
        corrections=[dict(item_id=str(uuid4()), mention=dict(quote="intent", occurrence=0))],
    )
    final, draft, _ = resolve(context, candidates, raw, PROFILE)
    with pytest.raises(CoreConflict, match="correction_unavailable"):
        interpret(final, draft=draft)


def test_candidate_scope_and_head_validation_still_precedes_recovery(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    tampered = context.model_copy(
        update={"request": context.request.model_copy(update={"expected_head": uuid4()})}
    )
    with pytest.raises(CoreConflict, match="^head_conflict$"):
        resolve(tampered, candidates, response(context, old.ref), PROFILE)


def test_candidate_scope_change_still_rejects_before_recovery(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    narrowed = Scope(kb_id=context.request.scope.kb_id, version_ids=(uuid4(),))
    tampered = context.model_copy(update={"request": context.request.model_copy(update={"scope": narrowed})})
    with pytest.raises(CoreConflict, match="candidate_input_conflict"):
        resolve(tampered, candidates, response(context, old.ref), PROFILE)


class ForbiddenDocumentaryWork:
    def retrieve(self, *args, **kwargs):
        raise AssertionError("Clarification must not retrieve documentary evidence")

    def generate(self, *args, **kwargs):
        raise AssertionError("Clarification must not call a generator")


def large_navigation_clarification(monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    outline = catalogue(fixture)
    node = outline.nodes[0]
    outline = outline.model_copy(
        update={
            "nodes": tuple(
                node.model_copy(update={"alias": f"N{i}", "node_id": uuid4(), "number": str(i)})
                for i in range(1, 241)
            )
        }
    )
    # The model-facing outline fits; the internal decision repeats more metadata.
    assert len(json.dumps(outline.model_payload()).encode()) < 65536
    context, candidates = candidate_context(scope, question="Clarify intent.")
    raw = response(context, navigation_queries=[])
    final, draft, _ = resolve(context, candidates, raw, navigation=outline)
    decision = interpret(final, draft=draft)
    assert decision.mode == "CLARIFY" and len(decision.model_dump_json().encode()) > 65536
    return fixture, final, draft, decision


def test_large_internal_locator_metadata_does_not_overflow_small_clarification(monkeypatch):
    fixture, context, draft, before = large_navigation_clarification(monkeypatch)
    kwargs = dict(
        draft=draft,
        retriever=ForbiddenDocumentaryWork(),
        generator=ForbiddenDocumentaryWork(),
        max_input_bytes=65536,
    )
    with pytest.raises(CoreConflict, match="context_overflow"):
        produce(fixture.workspace, uuid4(), context, **kwargs)
    result, after = produce(fixture.workspace, uuid4(), context, **kwargs, clarification_profile=PROFILE)
    assert after == before and result == before.control_result
    assert result.kind == "clarification" and len(result.model_dump_json().encode()) < 65536


@pytest.mark.parametrize("limit", [0, -1, 1])
def test_actual_control_payload_bound_remains_enforced(monkeypatch, limit):
    fixture, context, draft, _ = large_navigation_clarification(monkeypatch)
    with pytest.raises(CoreConflict, match="context_overflow"):
        produce(
            fixture.workspace,
            uuid4(),
            context,
            draft=draft,
            retriever=ForbiddenDocumentaryWork(),
            generator=ForbiddenDocumentaryWork(),
            max_input_bytes=limit,
            clarification_profile=PROFILE,
        )


def test_unknown_recovery_profile_is_rejected(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    with pytest.raises(CoreConflict, match="clarification_profile_invalid"):
        resolve(context, candidates, response(context, old.ref), "unknown")
