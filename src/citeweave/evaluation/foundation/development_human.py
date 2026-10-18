"""Nonblind Development declarations over existing Core plans; no automatic Human labels."""

from datetime import datetime
from typing import Literal

from pydantic import Field, StrictBool, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, digest
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.gold_workflow import HumanReviewer
from citeweave.evaluation.foundation.hybrid import ReviewPlan, StructuredGrade, bind_assessment
from citeweave.evaluation.foundation.judge_preparation import JudgeInput
from citeweave.evaluation.foundation.owner_scoring_scope import (
    scope_plan_version,
    scoped_aspects,
    scoped_segmentation,
    scoped_task_outcome,
    validate_scope_plan,
)

INSTRUCTIONS = "Review actual Development output and actual sent evidence separately from proposed Gold. AI suggestions are visible; this is not independent or blind review. Every critical claim needs a cited reason. No signature, identity or decision is inferred."


def development_plan(record, rubric):
    """Bind the actual final and all visible conversation turns, including failed positions."""
    from citeweave.evaluation.foundation.contracts import Task

    actual = record["actual"]
    task = Task.model_validate(record["task"])
    if task.split != "Development":
        raise ValueError("development_only_review_required")
    text = record["actual_user_visible_answer"]
    claims = {}
    for n, turn in enumerate(actual.get("turns", []), 1):
        accepted = turn["readback"].get("accepted")
        if accepted:
            claims.update(
                {
                    f"T{n}-L{i}": t
                    for i, t in enumerate(accepted["result"]["text"].splitlines(), 1)
                    if t.strip()
                }
            )
    if not actual.get("turns") and text is not None:
        claims = {f"L{i}": t for i, t in enumerate(text.splitlines(), 1) if t.strip()}
    # Preserve all nonempty lines; reviewer identifies critical/ancillary/structural roles.
    aspects, scoring_scope = scoped_aspects(record)
    context = []
    for req in record["actual_sent_requests"]:
        context.append(dict(role="ACTUAL_SENT_REQUEST", byte_sha256=req["byte_sha256"], request=req["body"]))
    for event in actual.get("view", {}).get("trace", []):
        if event["kind"] == "model_request":
            context.append(dict(role="ACTUAL_AGENT_SENT_REQUEST", request=event["body"]))
    ji = JudgeInput(
        id=record["position_id"],
        task=task_ref(task),
        gold=ArtifactRef(
            id=record["gold"]["id"], version=record["gold"]["version"], sha256=digest(record["gold"])
        ),
        rubric=artifact_ref(rubric),
        output=ArtifactRef(
            id=record["position_id"] + ":actual-final", version="1", sha256=digest(text or "")
        ),
        evidence=ArtifactRef(
            id=record["position_id"] + ":actual-context", version="1", sha256=digest(context)
        ),
        segmentation=ArtifactRef(
            id=record["position_id"] + ":line-units",
            version="owner-scope-v2" if scoring_scope else "1",
            sha256=scoped_segmentation(claims, aspects, scoring_scope)
            if scoring_scope
            else digest(dict(claims=claims, aspects=aspects)),
        ),
        question=task.question,
        candidate_output=text or "",
        planned_claims=claims,
        planned_aspects=aspects,
        authorized_excerpts=tuple(context),
        answerability_proposal=record["answerability"],
        prompt=ArtifactRef(id="development-human-review", version="1", sha256=digest(INSTRUCTIONS)),
        context_assessment_status="ACTUAL_RECEIPTS" if context else "NOT_AVAILABLE_NO_SENT_CONTEXT",
    )
    units = {
        name: tuple(claims)
        for name in (
            "claim_correctness",
            "context_support",
            "cited_span_support",
            "faithfulness",
            "source_attribution",
            "unsupported_claims",
        )
    }
    units.update(
        aspect_completeness=tuple(aspects), refusal_correctness=(task.id,), context_sufficiency=(task.id,)
    )
    if len(actual.get("turns", [])) > 1:
        units.update(
            {
                name: (task.id,)
                for name in (
                    "followup_intent",
                    "history_correction",
                    "historical_contamination",
                    "conversation_success",
                )
            }
        )
    return ReviewPlan(
        id=record["position_id"],
        version=scope_plan_version(scoring_scope) if scoring_scope else "development-line-review-1",
        judge_input=ji,
        execution=ArtifactRef(
            id=record["position_id"] + ":actual-execution", version="1", sha256=record["exact_row_sha256"]
        ),
        execution_status="ACCEPTED" if actual.get("accepted") else actual["status"],
        gold_status="PROVISIONAL",
        units=units,
        author_id="AI_CODEX",
        origin="REAL_DEVELOPMENT",
    )


class DevelopmentHumanSubmission(Contract):
    revision: Literal["development-human-submission-v1"] = "development-human-submission-v1"
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    submitted_by_human: Literal[True]
    receipt_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    position_id: str
    reviewer: HumanReviewer
    timestamp: str
    owner_policy: ArtifactRef
    independent_blind: Literal[False] = False
    exposure: Literal["DEVELOPMENT_WITH_AI_VISIBLE"] = "DEVELOPMENT_WITH_AI_VISIBLE"
    grade: StructuredGrade
    task_verdict: Literal["PASS", "PARTIAL", "FAIL", "UNSURE"]
    task_reason: str = Field(min_length=1)
    gold_candidate_decision: Literal["APPROVE", "REVISE", "UNSURE"]
    gold_reason: str = Field(min_length=1)
    severe_blocking_error: StrictBool | None
    severity_reason: str = Field(min_length=1)
    claim_roles: dict[str, Literal["CRITICAL", "ANCILLARY", "STRUCTURAL", "UNSURE"]]
    claim_role_reasons: dict[str, str]

    @model_validator(mode="after")
    def actual_timestamp(self):
        stamp = datetime.fromisoformat(self.timestamp.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("actual_timezone_timestamp_required")
        return self


def bind_development_human(
    plan, submission, *, receipt_sha256, position_id, owner_policy, scoring_scope=None
):
    """Caller supplies a real Owner attestation; this function never creates one."""
    plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
    validate_scope_plan(plan, scoring_scope)
    submission = DevelopmentHumanSubmission.model_validate(submission.model_dump(mode="json"))
    if plan.origin != "REAL_DEVELOPMENT" or submission.reviewer.id == plan.author_id:
        raise ValueError("actual_development_human_required")
    if (
        submission.receipt_sha256 != receipt_sha256
        or submission.position_id != position_id
        or plan.id != position_id
        or submission.owner_policy != owner_policy
    ):
        raise ValueError("human_receipt_or_owner_policy_mismatch")
    if (
        set(submission.claim_roles) != set(plan.judge_input.planned_claims)
        or set(submission.claim_role_reasons) != set(submission.claim_roles)
        or any(not r.strip() for r in submission.claim_role_reasons.values())
    ):
        raise ValueError("all_actual_claim_roles_and_reasons_required")
    labels = submission.grade.labels
    required = {
        "claim_correctness",
        "context_support",
        "cited_span_support",
        "faithfulness",
        "source_attribution",
        "unsupported_claims",
        "aspect_completeness",
        "refusal_correctness",
        "context_sufficiency",
    }
    if not required <= set(plan.units):
        raise ValueError("complete_development_metric_plan_required")
    if set(labels) != set(plan.units):
        raise ValueError("human_metric_membership_mismatch")
    for metric, items in plan.units.items():
        values = labels[metric]
        if (
            len(values) != len(items)
            or {v.item_id for v in values} != set(items)
            or any(not v.reference.strip() for v in values)
        ):
            raise ValueError("human_unit_identity_or_reason_missing")
    return bind_assessment(
        plan, submission.grade, method="HUMAN", reviewer_reference=artifact_ref(submission)
    )


def development_result(plan, submission=None, **bindings):
    """No submitted declaration means no quality numerator, regardless of AI or runtime."""
    scope = validate_scope_plan(plan, bindings.get("scoring_scope"))
    scope_counts = (
        dict(
            original_aspect_denominator=len(scope.original_aspect_ids),
            unscorable_required_aspects=dict(scope.excluded_aspects),
            unscorable_aspect_count=len(scope.excluded_aspects),
        )
        if scope
        else dict(
            original_aspect_denominator=len(plan.units["aspect_completeness"]),
            unscorable_required_aspects={},
            unscorable_aspect_count=0,
        )
    )
    if submission is None:
        return dict(
            **scope_counts,
            status="HUMAN_PENDING",
            task_pass=None,
            aspect_pass=None,
            aspect_denominator=len(plan.units["aspect_completeness"]),
            critical_support_pass=None,
            critical_support_denominator=None,
            severe_errors=None,
        )
    assessment = bind_development_human(plan, submission, **bindings)
    labels = {
        name: {v.item_id: v.verdict for v in metric.labels} for name, metric in assessment.metrics.items()
    }
    aspects = labels["aspect_completeness"]
    critical = [i for i, r in submission.claim_roles.items() if r == "CRITICAL"]
    unknown = any(r == "UNSURE" for r in submission.claim_roles.values())
    necessary = (
        "claim_correctness",
        "context_support",
        "cited_span_support",
        "faithfulness",
        "source_attribution",
    )
    complete = (
        plan.execution_status == "ACCEPTED"
        and submission.task_verdict == "PASS"
        and submission.gold_candidate_decision == "APPROVE"
        and submission.severe_blocking_error is False
        and not unknown
        and all(v == "PASS" for v in aspects.values())
        and all(labels[m][i] == "PASS" for m in necessary for i in critical)
        and all(
            v == "PASS"
            for m in (
                "refusal_correctness",
                "context_sufficiency",
                "followup_intent",
                "history_correction",
                "historical_contamination",
                "conversation_success",
            )
            if m in labels
            for v in labels[m].values()
        )
    )
    if plan.judge_input.candidate_output and not critical:
        complete = False
    if "conversation_success" in labels:
        complete = complete and all(v == "PASS" for v in labels["conversation_success"].values())
    if scope:
        complete = scoped_task_outcome(plan, submission, labels, critical)
    return dict(
        **scope_counts,
        status="ACTUAL_NONBLIND_HUMAN_DECLARATION_GOLD_GOVERNANCE_SEPARATE",
        submission_sha256=digest(submission),
        assessment=assessment.model_dump(mode="json"),
        task_pass=complete,
        aspect_pass=sum(v == "PASS" for v in aspects.values()),
        aspect_denominator=len(aspects),
        critical_support_pass=sum(labels["context_support"][i] == "PASS" for i in critical),
        critical_support_denominator=len(critical),
        critical_support_missing=sum(
            labels["context_support"][i] in {"PENDING", "UNCERTAIN"} for i in critical
        ),
        claim_roles_incomplete=unknown,
        severe_errors=int(submission.severe_blocking_error)
        if submission.severe_blocking_error is not None
        else None,
        independent_test_eligible=False,
        formal_gold_approval="NOT_CREATED_BY_ANSWER_REVIEW",
    )


def blank_development_submission(plan, *, receipt_sha256, position_id, owner_policy):
    return dict(
        revision="development-human-submission-v1",
        submitted_by_human=False,
        id="",
        version="1",
        receipt_sha256=receipt_sha256,
        position_id=position_id,
        reviewer=dict(id="", role="HUMAN", owner_attestation=dict(id="", version="", sha256="")),
        timestamp="",
        owner_policy=owner_policy.model_dump(mode="json"),
        independent_blind=False,
        exposure="DEVELOPMENT_WITH_AI_VISIBLE",
        grade=dict(
            revision="evaluation-structured-grade-v1",
            plan_sha256=digest(plan),
            labels={
                m: [dict(item_id=i, verdict="PENDING", reference="") for i in items]
                for m, items in plan.units.items()
            },
        ),
        task_verdict="UNSURE",
        task_reason="",
        gold_candidate_decision="UNSURE",
        gold_reason="",
        severe_blocking_error=None,
        severity_reason="",
        claim_roles={i: "UNSURE" for i in plan.judge_input.planned_claims},
        claim_role_reasons={i: "" for i in plan.judge_input.planned_claims},
    )
