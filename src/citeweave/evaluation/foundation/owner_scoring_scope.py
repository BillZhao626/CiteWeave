"""Versioned Owner scoring exclusions; original Gold and actual context stay immutable."""

from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, digest


class OwnerScoringScope(Contract):
    revision: Literal["owner-scoring-scope-v1"] = "owner-scoring-scope-v1"
    decision_id: str = Field(min_length=1)
    authority: ArtifactRef
    question_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    gold_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    original_aspect_ids: tuple[str, ...] = Field(min_length=1)
    excluded_aspects: dict[str, str] = Field(min_length=1)
    status: Literal["GOLD_QUESTION_MISMATCH"] = "GOLD_QUESTION_MISMATCH"

    @model_validator(mode="after")
    def members(self):
        if (
            len(set(self.original_aspect_ids)) != len(self.original_aspect_ids)
            or not set(self.excluded_aspects) < set(self.original_aspect_ids)
            or any(not x.strip() for x in self.excluded_aspects.values())
        ):
            raise ValueError("explicit_owner_scope_membership")
        return self


def scoped_aspects(record):
    original = {a["aspect_id"]: a["description"] for a in record["required_aspects"]}
    value = record.get("owner_scoring_scope")
    if value is None:
        return original, None
    scope = OwnerScoringScope.model_validate(value)
    if (
        scope.authority.model_dump(mode="json") != record["owner_decisions_ref"]
        or scope.question_sha256 != digest(record["task"]["question"])
        or scope.gold_sha256 != digest(record["gold"])
        or set(scope.original_aspect_ids) != set(original)
    ):
        raise ValueError("owner_scope_actual_record_identity")
    return {k: v for k, v in original.items() if k not in scope.excluded_aspects}, scope


def scoped_segmentation(claims, aspects, scope):
    # Keep the existing Core segmentation invariant. The complete Owner scope is
    # bound by the versioned plan identity, never inserted into actual context.
    return digest(dict(claims=claims, aspects=aspects))


def scope_plan_version(scope):
    return "development-line-review-owner-scope-v2:" + digest(scope)


def validate_scope_plan(plan, scope):
    if not plan.version.startswith("development-line-review-owner-scope-v2:"):
        if scope is not None:
            raise ValueError("unexpected_scope_for_original_plan")
        return None
    if scope is None:
        raise ValueError("explicit_owner_scope_required")
    scope = OwnerScoringScope.model_validate(scope)
    aspects = plan.judge_input.planned_aspects
    if (
        plan.version != scope_plan_version(scope)
        or scope.question_sha256 != digest(plan.judge_input.question)
        or scope.gold_sha256 != plan.judge_input.gold.sha256
        or set(scope.original_aspect_ids) != set(aspects) | set(scope.excluded_aspects)
        or set(aspects) & set(scope.excluded_aspects)
        or plan.judge_input.segmentation.sha256
        != scoped_segmentation(plan.judge_input.planned_claims, aspects, scope)
    ):
        raise ValueError("owner_scope_plan_identity")
    return scope


def scoped_task_outcome(plan, submission, labels, critical):
    if plan.execution_status != "ACCEPTED":
        return False
    if submission.task_verdict == "FAIL":
        return False
    if submission.severe_blocking_error is True:
        return False
    if any(v == "FAIL" for v in labels["aspect_completeness"].values()):
        return False
    if any(
        labels[m][i] == "FAIL"
        for m in (
            "claim_correctness",
            "context_support",
            "cited_span_support",
            "faithfulness",
            "source_attribution",
        )
        for i in critical
    ):
        return False
    if any(
        v == "FAIL"
        for m in (
            "refusal_correctness",
            "context_sufficiency",
            "followup_intent",
            "history_correction",
            "historical_contamination",
            "conversation_success",
        )
        for v in labels.get(m, {}).values()
    ):
        return False
    return None
