"""Synthetic scope contracts; no real Human score or protected material."""

import pytest
from test_development_human import fixture
from test_evaluation_core_v1 import ref

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.development_human import development_result
from citeweave.evaluation.foundation.owner_scoring_scope import (
    OwnerScoringScope,
    scope_plan_version,
    scoped_aspects,
    scoped_segmentation,
    validate_scope_plan,
)


def scoped_fixture():
    plan, submission, bindings = fixture()
    scope = OwnerScoringScope(
        decision_id="synthetic-direction-decision",
        authority=ref("synthetic-owner"),
        question_sha256=digest(plan.judge_input.question),
        gold_sha256=plan.judge_input.gold.sha256,
        original_aspect_ids=tuple(plan.judge_input.planned_aspects) + ("invalid-sender",),
        excluded_aspects={"invalid-sender": "Synthetic question direction mismatch, visibly unresolved"},
    )
    segmentation = plan.judge_input.segmentation.model_copy(
        update={
            "version": "owner-scope-v2",
            "sha256": scoped_segmentation(
                plan.judge_input.planned_claims, plan.judge_input.planned_aspects, scope
            ),
        }
    )
    plan = plan.model_copy(
        update={
            "version": scope_plan_version(scope),
            "judge_input": plan.judge_input.model_copy(update={"segmentation": segmentation}),
        }
    )
    submission = submission.model_copy(
        update={"grade": submission.grade.model_copy(update={"plan_sha256": digest(plan)})}
    )
    return plan, submission, dict(bindings, scoring_scope=scope), scope


def test_exclusion_keeps_original_denominator_and_cannot_create_task_pass():
    plan, submission, bindings, scope = scoped_fixture()
    assert validate_scope_plan(plan, scope) == scope
    pending = development_result(plan, **bindings)
    assert pending["status"] == "HUMAN_PENDING" and pending["task_pass"] is None
    result = development_result(plan, submission, **bindings)
    assert result["task_pass"] is None
    assert result["original_aspect_denominator"] == result["aspect_denominator"] + 1
    assert result["unscorable_required_aspects"] == scope.excluded_aspects
    assert result["aspect_pass"] == result["aspect_denominator"]


def test_scope_cannot_mask_real_failure():
    plan, submission, bindings, _ = scoped_fixture()
    for change in ({"task_verdict": "FAIL"}, {"severe_blocking_error": True}):
        result = development_result(plan, submission.model_copy(update=change), **bindings)
        assert result["task_pass"] is False


def test_missing_cross_gold_or_tampered_segmentation_scope_is_rejected():
    plan, _, _, scope = scoped_fixture()
    for bad in (
        None,
        scope.model_copy(update={"gold_sha256": "0" * 64}),
        scope.model_copy(update={"question_sha256": "0" * 64}),
        scope.model_copy(update={"authority": ref("other-owner")}),
    ):
        with pytest.raises(ValueError):
            validate_scope_plan(plan, bad)
    old, _, _ = fixture()
    with pytest.raises(ValueError, match="unexpected_scope"):
        validate_scope_plan(old, scope)


def test_record_scope_must_bind_original_gold_question_and_owner_source():
    gold = {"id": "synthetic-gold", "version": "1"}
    record = dict(
        task={"question": "synthetic receiver question"},
        gold=gold,
        required_aspects=[
            dict(aspect_id="valid", description="Valid direction"),
            dict(aspect_id="invalid-sender", description="Sender Gold"),
        ],
        owner_decisions_ref=ref("synthetic-owner").model_dump(mode="json"),
    )
    scope = OwnerScoringScope(
        decision_id="synthetic",
        authority=ref("synthetic-owner"),
        question_sha256=digest(record["task"]["question"]),
        gold_sha256=digest(gold),
        original_aspect_ids=("valid", "invalid-sender"),
        excluded_aspects={"invalid-sender": "Question mismatch"},
    )
    record["owner_scoring_scope"] = scope.model_dump(mode="json")
    assert scoped_aspects(record)[0] == {"valid": "Valid direction"}
    with pytest.raises(ValueError, match="actual_record_identity"):
        scoped_aspects(dict(record, gold={"id": "other", "version": "1"}))
    with pytest.raises(ValueError, match="actual_record_identity"):
        scoped_aspects(dict(record, owner_decisions_ref=ref("other-owner").model_dump(mode="json")))


def test_exclusion_cannot_remove_all_units_or_hide_blank_reasons():
    _, _, _, scope = scoped_fixture()
    for update in (
        dict(excluded_aspects={k: "exclude" for k in scope.original_aspect_ids}),
        dict(excluded_aspects={"invalid-sender": " "}),
        dict(original_aspect_ids=("same", "same")),
    ):
        with pytest.raises(ValueError):
            OwnerScoringScope.model_validate({**scope.model_dump(mode="json"), **update})


def test_cohort_metrics_keep_original_denominators_and_pending_task(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from import_development_human import cohort_metrics

    plan, submission, bindings, _ = scoped_fixture()
    result = development_result(plan, submission, **bindings)
    record = dict(
        position_id=plan.id,
        execution_name="synthetic-cohort",
        planned=dict(execution_class="SINGLE_TURN_RETRIEVAL"),
        task_kind="synthetic",
        actual=dict(accepted=True),
        required_aspects=[dict(aspect_id=i) for i in ("valid", "invalid-sender")],
    )
    metrics = cohort_metrics({plan.id: record}, {plan.id: result})["synthetic-cohort"]
    assert metrics["main_task_denominator"] == 1 and metrics["aspect_denominator"] == 2
    assert metrics["unscorable_required_aspects"] == metrics["unresolved_submitted_tasks"] == 1
    assert metrics["task_success_rate"] is metrics["aspect_coverage"] is None
    assert metrics["observed_task_pass"] == metrics["by_type"]["synthetic"]["observed_complete_pass"] == 0
