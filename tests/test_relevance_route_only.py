"""Route-only wire controls; synthetic inputs are not real model-quality scores."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_history_relevance import candidate_context, wire
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import settings


@pytest.fixture(autouse=True, params=["relevance-v10", "relevance-v11", "relevance-v12"])
def route_contract(monkeypatch, request):
    monkeypatch.setattr(settings(), "interpretation_contract", request.param)


def route_only(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    context, candidates = candidate_context(scope, question="Explain both conditions in this source.")
    raw = json.loads(
        wire(
            topic="shift",
            dependency="none",
            turn_task=dict(
                kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
            ),
            navigation_queries=[dict(alias="N1", query="both conditions")],
        )
    )
    return context, candidates, catalogue(fixture), raw


def test_route_only_has_no_second_search_representation_and_preserves_exact_intent(monkeypatch):
    context, candidates, outline, raw = route_only(monkeypatch)
    messages = candidate_messages(context, candidates, navigation=outline)
    payload = json.loads(messages[1]["content"])
    assert "lexical_hint" not in payload["output_schema"]["properties"]
    assert "navigation_queries" in payload["output_schema"]["required"]
    assert payload["history_fact_catalogue"] == []
    final, draft, parsed = resolve_response(
        json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=outline
    )
    result = interpret(final, draft=draft)
    assert result.selected_query == context.request.question and result.scope == context.request.scope
    assert result.lexical_hint == "" and len(result.navigation.routes) == 1
    assert "lexical_hint" not in parsed.model_dump()


def test_route_only_empty_routes_keep_original_question_without_synthetic_translation(monkeypatch):
    context, candidates, outline, raw = route_only(monkeypatch)
    raw["navigation_queries"] = []
    final, draft, _ = resolve_response(
        json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=outline
    )
    result = interpret(final, draft=draft)
    assert result.selected_query == context.request.question and result.lexical_hint == ""
    assert result.navigation.routes == ()


@pytest.mark.parametrize("extra", [{"lexical_hint": "x" * 128}, {"lexical_hint": ""}, {"notes": "extra"}])
def test_new_wire_never_silently_strips_old_or_extra_fields(monkeypatch, extra):
    context, candidates, outline, raw = route_only(monkeypatch)
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve_response(
            json.dumps(dict(raw, **extra)),
            context=context,
            candidates=candidates,
            run_id=uuid4(),
            navigation=outline,
        )


@pytest.mark.parametrize(
    "queries",
    [
        [dict(alias="N2", query="rule")],
        [dict(alias="N1", query="x" * 121)],
        [dict(alias="N1", query="rule")] * 4,
    ],
)
def test_new_wire_keeps_route_alias_scope_and_length_guards(monkeypatch, queries):
    context, candidates, outline, raw = route_only(monkeypatch)
    raw["navigation_queries"] = queries
    with pytest.raises(ValueError):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=outline
        )


def test_legacy_navigation_still_requires_its_original_hint_contract(monkeypatch):
    context, candidates, outline, raw = route_only(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v9")
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=outline
        )
    raw["lexical_hint"] = "x" * 128
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=outline
        )
