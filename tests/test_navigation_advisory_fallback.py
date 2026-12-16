"""Bounded authored controls; not a model-quality or real E2E success claim."""

import hashlib
import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_history_relevance import candidate_context, wire
from test_navigation_query import catalogue

import citeweave.history_relevance as relevance
from citeweave.conversation_contract import CoreConflict, Scope, SourceRef
from citeweave.conversation_interpretation import interpret
from citeweave.settings import settings


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    monkeypatch.setattr(settings(), "interpretation_route_fallback", True)
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    context, candidates = candidate_context(scope, question="Explain the complete source rule.")
    outline = catalogue(Fixture(uuid4(), scope))
    proposal = json.loads(
        wire(
            topic="shift",
            dependency="none",
            turn_task=dict(
                kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
            ),
            navigation_queries=[dict(alias="N1", query=f"rule condition {n}") for n in range(4)],
        )
    )
    return context, candidates, outline, proposal


def resolve(setup, proposal=None, **changes):
    context, candidates, outline, original = setup
    raw = json.dumps(proposal if proposal is not None else original, ensure_ascii=False)
    return relevance.resolve_response(
        raw,
        context=changes.get("context", context),
        candidates=changes.get("candidates", candidates),
        run_id=uuid4(),
        navigation=changes.get("navigation", outline),
    )


def test_default_remains_off_and_old_route_limit_rejects(setup, monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_route_fallback", False)
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)


@pytest.mark.parametrize("count", (4, 5))
def test_unavailable_advisory_uses_full_original_scope_with_separate_rejected_wire_receipt(setup, count):
    context, _, _, value = setup
    value["navigation_queries"] = [dict(alias="N1", query=f"rule condition {n}") for n in range(count)]
    raw = json.dumps(value, ensure_ascii=False)
    final, draft, receipt = resolve(setup)
    decision = interpret(final, draft=draft)
    assert decision.mode == "USE_ORIGINAL"
    assert decision.selected_query == context.request.question
    assert decision.scope == context.request.scope
    assert decision.navigation.routes == ()
    assert not decision.sources and not decision.bindings and not decision.ambiguities
    assert receipt.provider_wire_status == "REJECTED_NAVIGATION_ADVISORY_COUNT"
    assert len(receipt.rejected_navigation_queries) == count
    assert receipt.application_wire.navigation_queries == ()
    assert receipt.original_validation_errors[0]["type"] == "too_long"
    assert receipt.original_raw_sha256 == hashlib.sha256(raw.encode()).hexdigest()
    # Original proposal is unchanged and still violates the same frozen schema.
    with pytest.raises(ValueError):
        relevance.RelevanceRouteOnlyDraft.model_validate(value)


def test_empty_projection_with_original_history_forbids_forged_locators(setup, monkeypatch):
    context, candidates, outline, proposal = setup
    empty = outline.model_copy(update=dict(nodes=()))

    def maximum(catalogue):
        messages = relevance.candidate_messages(context, candidates, navigation=catalogue)
        return json.loads(messages[1]["content"])["output_schema"]["properties"]["navigation_queries"][
            "maxItems"
        ]

    assert maximum(empty) == 3
    monkeypatch.setattr(settings(), "interpretation_empty_catalogue", True)
    assert maximum(empty) == 0 and maximum(outline) == 3
    proposal["navigation_queries"] = proposal["navigation_queries"][:1]
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="navigation_alias_not_offered"):
        resolve(setup, navigation=empty)


def test_flag_changes_no_prompt_schema_and_no_legal_reply(setup, monkeypatch):
    context, candidates, outline, value = setup
    enabled = relevance.candidate_messages(context, candidates, navigation=outline)
    assert (
        json.loads(enabled[1]["content"])["output_schema"]["properties"]["navigation_queries"]["maxItems"]
        == 3
    )
    value["navigation_queries"] = value["navigation_queries"][:3]
    final, draft, parsed = resolve(setup)
    assert isinstance(parsed, relevance.RelevanceRouteOnlyDraft)
    monkeypatch.setattr(settings(), "interpretation_route_fallback", False)
    assert enabled == relevance.candidate_messages(context, candidates, navigation=outline)
    old_final, old_draft, old_parsed = resolve(setup)
    assert (final, draft, parsed) == (old_final, old_draft, old_parsed)


def test_capacity_fallback_query_receipt_cannot_change_scope_query_or_claim_executed_routes(setup):
    from types import SimpleNamespace

    from citeweave.retrieval_planning import actual_retrieval_query

    context, _, _, proposal = setup
    proposal["navigation_queries"] = proposal["navigation_queries"][:3]
    final, draft, _ = resolve(setup)
    decision = interpret(final, draft=draft)
    receipt = dict(
        reason="navigation_capacity_original_scope_v1",
        selection=decision.navigation.model_dump(mode="json"),
        unavailable_aliases=["N1"],
        membership_limit=512,
        actual_query=context.request.question,
        actual_profile="telecom-structural-v1",
    )
    assert actual_retrieval_query(decision, SimpleNamespace(decisions=[receipt])) == context.request.question
    for change in [
        dict(unavailable_aliases=["N2"]),
        dict(unavailable_aliases=[]),
        dict(membership_limit=513),
        dict(actual_query="changed"),
        dict(actual_profile="different"),
    ]:
        with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
            actual_retrieval_query(decision, SimpleNamespace(decisions=[receipt | change]))
    with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
        actual_retrieval_query(
            decision, SimpleNamespace(decisions=[receipt, dict(reason="published_node_queries_v1")])
        )


@pytest.mark.parametrize(
    "tail",
    [
        dict(alias="N2", query="rule"),
        dict(alias="N1", query="条件"),
        dict(alias="N1", query="x" * 121),
        dict(alias="N1", query=" "),
        dict(alias="N1", query="rule", invented="field"),
        dict(alias="N1", query="rule condition 0"),
    ],
)
def test_every_tail_route_still_validates_shape_alias_ascii_bounds_and_duplicate(setup, tail):
    setup[3]["navigation_queries"][-1] = tail
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)


@pytest.mark.parametrize(
    "change",
    [
        dict(dependency="required"),
        dict(dependency="unresolved"),
        dict(topic_relation="return"),
        dict(topic_relation="continue"),
        dict(ambiguities=[dict(reason="unresolved_intent")]),
        dict(extra="not allowed"),
    ],
)
def test_only_independent_shift_not_ambiguity_return_or_other_schema_failure(setup, change):
    setup[3].update(change)
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)


def test_bad_current_fact_still_fails_exact_literal_domain_guard(setup):
    setup[3]["facts"] = [
        dict(kind="entity", value="unmentioned entity", origin=dict(type="current", occurrence=0))
    ]
    with pytest.raises(CoreConflict, match="interpretation_format_quote_occurrence"):
        resolve(setup)


def test_illegal_source_and_inheritance_are_not_discarded(setup):
    source = SourceRef(turn_id=uuid4(), acceptance_id=uuid4())
    setup[3]["relevant_sources"] = [source.model_dump(mode="json")]
    setup[3]["facts"] = [
        dict(
            kind="entity", value="device", origin=dict(type="history", source=source.model_dump(mode="json"))
        )
    ]
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)


def test_head_and_scope_mismatch_fail_before_application_fallback(setup):
    context, _, _, _ = setup
    request = context.request.model_copy(update={"expected_head": uuid4()})
    with pytest.raises(CoreConflict, match="head_conflict|interpretation_candidate_input_conflict"):
        resolve(setup, context=context.model_copy(update={"request": request}))
    request = context.request.model_copy(update={"scope": Scope(kb_id=uuid4(), version_ids=(uuid4(),))})
    with pytest.raises(CoreConflict, match="interpretation_candidate_input_conflict"):
        resolve(setup, context=context.model_copy(update={"request": request}))


def test_well_shaped_current_state_writes_not_suppressed_by_route_failure(setup):
    context = setup[0]
    setup[3]["put"] = [dict(id=str(uuid4()), kind="task", key="task", value=context.request.question)]
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)


def test_overlarge_reply_does_not_gain_budget_by_dropping_routes(setup):
    context, candidates, outline, value = setup
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        relevance.resolve_response(
            " " * relevance.MAX_BYTES + json.dumps(value),
            context=context,
            candidates=candidates,
            run_id=uuid4(),
            navigation=outline,
        )


def test_other_wire_profiles_cannot_silently_use_this_v10_policy(setup, monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v12")
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)


def test_duplicate_raw_key_cannot_be_normalized_into_a_recovered_wire(setup):
    context, candidates, outline, value = setup
    original = json.dumps(value)
    duplicated = original.replace('"dependency": "none"', '"dependency": "required", "dependency": "none"')
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        relevance.resolve_response(
            duplicated,
            context=context,
            candidates=candidates,
            run_id=uuid4(),
            navigation=outline,
        )


def test_receipt_preserves_original_raw_and_explicit_application_fallback(setup, monkeypatch, tmp_path):
    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    monkeypatch.setenv("CW_INTERPRETATION_CONTEXT_RECEIPTS", "1")
    context, candidates, _, value = setup
    raw = json.dumps(value, ensure_ascii=False)
    final, _, receipt = resolve(setup)
    run_id = uuid4()
    relevance.record_context_receipt(
        run_id,
        messages=[],
        candidates=candidates,
        context=final,
        wire=receipt,
        raw=raw,
    )
    saved = json.loads(
        (tmp_path / ".runtime/interpretation-context" / str(run_id) / "receipt.json").read_text()
    )
    assert saved["raw_interpretation_response"] == raw
    assert saved["relevance_decision"]["provider_wire_status"] == "REJECTED_NAVIGATION_ADVISORY_COUNT"
    assert len(saved["relevance_decision"]["rejected_navigation_queries"]) == 4
    assert saved["relevance_decision"]["application_wire"]["navigation_queries"] == []


def test_new_route_profile_retains_a_verified_locator_and_records_the_rejected_proposal(setup, monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_source_balanced_routes", True)
    context, _, _, original = setup
    final, draft, receipt = resolve(setup)
    decision = interpret(final, draft=draft)
    assert decision.selected_query == context.request.question
    assert decision.scope == context.request.scope
    assert [r.query for r in decision.navigation.routes] == ["rule condition 0"]
    assert receipt.application_fallback == "offered-source-balanced-routes-v1"
    assert [r.query for r in receipt.rejected_navigation_queries] == [
        r["query"] for r in original["navigation_queries"]
    ]
    original["navigation_queries"][-1]["alias"] = "N9999"
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(setup)
