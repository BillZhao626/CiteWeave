"""Synthetic routing controls; natural-language improvement needs real runs."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeGenerator, Fixture
from pydantic import ValidationError
from test_history_relevance import candidate_context, wire

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_evidence import produce
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_interpretation import LexicalInterpretationResult, interpret
from citeweave.generation_context import generation_user_content
from citeweave.history_relevance import RelevanceLexicalDraft, candidate_messages, resolve_response
from citeweave.retrieval_planning import LexicalQueryPlan, actual_retrieval_query
from citeweave.settings import Settings, settings


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v7")
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    context, candidates = candidate_context(scope, question="请说明该协议在资源不足时的窗口通知规则。")
    return context, candidates


def resolve(
    context, candidates, *, dependency="none", hint="protocol receive window resource pressure", **extra
):
    raw = wire(
        topic="shift",
        dependency=dependency,
        turn_task=dict(
            kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
        ),
        lexical_hint=hint,
        **extra,
    )
    final, draft, parsed = resolve_response(raw, context=context, candidates=candidates, run_id=uuid4())
    return final, draft, interpret(final, draft=draft), parsed


def test_lexical_terms_never_replace_authoritative_intent_scope_or_state(setup):
    context, candidates = setup
    final, draft, decision, parsed = resolve(context, candidates)
    assert isinstance(decision, LexicalInterpretationResult)
    assert decision.mode == "USE_ORIGINAL"
    assert decision.selected_query == context.request.question
    assert decision.scope == context.request.scope
    assert decision.sources == decision.facts == decision.delta.put == ()
    assert decision.lexical_hint == parsed.lexical_hint == draft.lexical_hint
    schema = json.loads(candidate_messages(context, candidates)[1]["content"])["output_schema"]
    assert schema["properties"]["lexical_hint"]["maxLength"] == 120
    assert Settings.model_fields["structural_lexical_query"].default is False
    assert Settings.model_fields["interpretation_contract"].default == "relevance-v1"


def test_underspecified_typed_intent_uses_existing_clarification_without_generation(setup):
    context, candidates = setup
    final, draft, decision, _ = resolve(context, candidates, dependency="unresolved", hint="")
    assert decision.mode == "CLARIFY" and decision.selected_query is None

    class Forbidden:
        def retrieve(self, *args, **kwargs):
            pytest.fail("clarification must not invoke documentary retrieval")

        def generate(self, *args, **kwargs):
            pytest.fail("clarification must not dispatch generation")

    result, observed = produce(
        uuid4(),
        uuid4(),
        final,
        draft=draft,
        retriever=Forbidden(),
        generator=Forbidden(),
        max_input_bytes=65536,
    )
    assert observed.mode == "CLARIFY" and result == decision.control_result
    assert decision.delta.put[0].kind == "ambiguity"


def test_exact_scope_and_literal_guards_still_reject_new_wire_invention(setup):
    context, candidates = setup
    with pytest.raises(CoreConflict, match="format_schema"):
        resolve(context, candidates, scope=context.request.scope.model_dump(mode="json"))
    value = dict(
        topic_relation="shift",
        dependency="none",
        relevant_sources=[],
        turn_task=dict(kind="task", value="invented task", origin=dict(type="current", occurrence=0)),
        lexical_hint="search terms",
    )
    with pytest.raises(CoreConflict):
        resolve_response(json.dumps(value), context=context, candidates=candidates, run_id=uuid4())


@pytest.mark.parametrize("hint", ["x" * 121, "非ASCII", "line\nbreak"])
def test_hint_bounds_are_not_truncated_or_repaired(hint):
    with pytest.raises(ValidationError):
        RelevanceLexicalDraft(
            topic_relation="shift",
            dependency="none",
            relevant_sources=[],
            turn_task=dict(kind="task", value="task", origin=dict(type="current", occurrence=0)),
            lexical_hint=hint,
        )


def test_original_query_token_admission_cannot_be_bypassed_by_short_hint(monkeypatch):
    seen = []

    class Model:
        def query_tokens(self, question):
            seen.append(question)
            raise ValueError("query_token_limit")

    monkeypatch.setattr(settings(), "structural_lexical_query", True)
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    with pytest.raises(ValueError, match="query_token_limit"):
        StructuralEvidenceRetriever(model=Model()).retrieve(
            uuid4(), scope, "over token budget original", lexical_hint="short"
        )
    assert seen == ["over token budget original"]


def test_generation_keeps_original_intent_and_exact_actual_query_separate(setup):
    context, candidates = setup
    final, draft, decision, _ = resolve(context, candidates)
    fixture = Fixture(uuid4(), context.request.scope)

    class PlannedFixture:
        def retrieve(self, workspace, scope, query, *, lexical_hint=None):
            material = fixture.retrieve(workspace, scope, lexical_hint)
            plan = LexicalQueryPlan(original_query=query, lexical_hint=lexical_hint)
            material.pack.decisions.append(
                dict(reason="lexical_query_plan_v1", plan=plan.model_dump(mode="json"))
            )
            return material

    generator = FakeGenerator()
    result, interpreted = produce(
        fixture.workspace,
        uuid4(),
        final,
        draft=draft,
        retriever=PlannedFixture(),
        generator=generator,
        max_input_bytes=131072,
    )
    assembled = generator.inputs[0]
    actual = json.loads(generation_user_content(assembled).split("\n", 1)[0])
    assert actual["original_question"] == actual["validated_query"] == context.request.question
    assert actual["actual_retrieval_query"] == interpreted.lexical_hint
    assert "not_user_intent_or_evidence" in actual["retrieval_query_role"]
    assert result.trace.selected_query == decision.lexical_hint
    assert fixture.calls[0][1] == context.request.scope


def test_tampered_or_duplicated_plan_is_rejected_before_generation(setup):
    context, candidates = setup
    _, _, decision, _ = resolve(context, candidates)
    plan = LexicalQueryPlan(original_query="different question", lexical_hint=decision.lexical_hint)
    pack = SimpleNamespace(
        decisions=[dict(reason="lexical_query_plan_v1", plan=plan.model_dump(mode="json"))]
    )
    with pytest.raises(CoreConflict, match="lexical_query_plan_identity"):
        actual_retrieval_query(decision, pack)
    pack.decisions *= 2
    with pytest.raises(CoreConflict, match="lexical_query_plan_identity"):
        actual_retrieval_query(decision, pack)
