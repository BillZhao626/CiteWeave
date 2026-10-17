"""Synthetic declarations test binding, never supply real Human release labels."""

import pytest
from test_evaluation_core_v1 import human, ref, review_plan

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.development_human import (
    DevelopmentHumanSubmission,
    bind_development_human,
    blank_development_submission,
    development_result,
)
from citeweave.evaluation.foundation.hybrid import import_human


def fixture(*, status="ACCEPTED"):
    plan = review_plan(status=status).model_copy(update={"origin": "REAL_DEVELOPMENT"})
    units = dict(plan.units)
    units.update({m: ("c1",) for m in ("faithfulness", "source_attribution", "unsupported_claims")})
    units.update({m: (plan.judge_input.task.id,) for m in ("refusal_correctness", "context_sufficiency")})
    plan = plan.model_copy(update={"units": units})
    old = human(plan, support="PASS")
    submission = DevelopmentHumanSubmission(
        id="synthetic-human-submission",
        version="1",
        submitted_by_human=True,
        receipt_sha256="a" * 64,
        position_id=plan.id,
        reviewer=old.reviewer,
        timestamp="2026-10-17T10:00:00+00:00",
        owner_policy=ref("owner-policy"),
        grade=old.grade,
        task_verdict="PASS",
        task_reason="Synthetic all aspects checked",
        gold_candidate_decision="APPROVE",
        gold_reason="Synthetic candidate checked; no real approval",
        severe_blocking_error=False,
        severity_reason="Synthetic no blocking error",
        claim_roles={"c1": "CRITICAL"},
        claim_role_reasons={"c1": "Synthetic central assertion"},
    )
    bindings = dict(receipt_sha256="a" * 64, position_id=plan.id, owner_policy=ref("owner-policy"))
    return plan, submission, bindings


def test_missing_human_never_creates_numerators_or_signatures():
    plan, _, bindings = fixture()
    pending = development_result(plan)
    assert pending["status"] == "HUMAN_PENDING" and pending["task_pass"] is None
    form = blank_development_submission(plan, **bindings)
    assert not form["reviewer"]["id"] and not form["timestamp"]
    assert all(v["verdict"] == "PENDING" for rows in form["grade"]["labels"].values() for v in rows)


def test_nonblind_declaration_uses_core_binder_but_cannot_claim_independent_review():
    plan, submission, bindings = fixture()
    result = development_result(plan, submission, **bindings)
    assert result["task_pass"] is True
    assert result["critical_support_pass"] == result["critical_support_denominator"] == 1
    assert result["independent_test_eligible"] is False
    assert result["formal_gold_approval"] == "NOT_CREATED_BY_ANSWER_REVIEW"
    assert result["assessment"]["reviewer_reference"]["sha256"] == digest(submission)
    old = human(plan).model_copy(update={"independent_blind": False})
    with pytest.raises(ValueError, match="independent_blind_human_required"):
        import_human(plan, old)


@pytest.mark.parametrize(
    "field,value",
    [("receipt_sha256", "b" * 64), ("position_id", "other"), ("owner_policy", ref("other-policy"))],
)
def test_cross_receipt_position_or_authority_rejected(field, value):
    plan, submission, bindings = fixture()
    bindings[field] = value
    with pytest.raises(ValueError, match="human_receipt_or_owner_policy_mismatch"):
        bind_development_human(plan, submission, **bindings)


def test_missing_or_duplicated_labels_and_claim_roles_cannot_reduce_denominators():
    plan, submission, bindings = fixture()
    for labels in (
        {},
        {**submission.grade.labels, "context_support": ()},
        {**submission.grade.labels, "context_support": submission.grade.labels["context_support"] * 2},
    ):
        bad = submission.model_copy(update={"grade": submission.grade.model_copy(update={"labels": labels})})
        with pytest.raises(ValueError):
            bind_development_human(plan, bad, **bindings)
    with pytest.raises(ValueError, match="all_actual_claim_roles"):
        bind_development_human(plan, submission.model_copy(update={"claim_roles": {}}), **bindings)


@pytest.mark.parametrize(
    "change",
    [
        {"severe_blocking_error": True},
        {"gold_candidate_decision": "UNSURE"},
        {"claim_roles": {"c1": "UNSURE"}},
        {"claim_roles": {"c1": "STRUCTURAL"}},
    ],
)
def test_task_pass_requires_reviewed_gold_critical_support_and_no_blocking_error(change):
    plan, submission, bindings = fixture()
    assert development_result(plan, submission.model_copy(update=change), **bindings)["task_pass"] is False


def test_failed_execution_remains_in_denominator_despite_human_pass_declaration():
    plan, submission, bindings = fixture(status="UNKNOWN")
    assert development_result(plan, submission, **bindings)["task_pass"] is False


def test_tampered_actual_plan_grade_and_missing_rationale_fail_closed():
    plan, submission, bindings = fixture()
    bad = submission.model_copy(
        update={"grade": submission.grade.model_copy(update={"plan_sha256": "c" * 64})}
    )
    with pytest.raises(ValueError, match="grade_plan_identity_mismatch"):
        bind_development_human(plan, bad, **bindings)
    with pytest.raises(ValueError, match="actual_timezone_timestamp_required"):
        DevelopmentHumanSubmission.model_validate(
            {**submission.model_dump(mode="json"), "timestamp": "2026-10-17"}
        )
