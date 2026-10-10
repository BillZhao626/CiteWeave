"""Strict, versioned file contracts. Labels are inputs, never inferred approvals."""

import hashlib
import json
import math
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Split = Literal["Development", "Regression", "SealedConfirmation", "Challenge", "Diagnostic"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


def canonical(value):
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class ArtifactRef(Contract):
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")


class Source(Contract):
    id: str = Field(min_length=1)
    family: str = Field(min_length=1)
    version: str = Field(min_length=1)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    license: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    structure: str = Field(min_length=1)
    provenance: str = Field(min_length=1)


class Task(Contract):
    revision: Literal["evaluation-task-v1"] = "evaluation-task-v1"
    id: str = Field(min_length=1)
    family_id: str = Field(min_length=1)
    split: Split
    kind: Literal["RAG", "AGENT"] = "RAG"
    question: str = Field(min_length=1)
    source_ids: tuple[str, ...] = Field(min_length=1)
    # Stable source lineage across versions, adjacent clauses and task variants.
    # Renaming a question or version does not remove this correlation.
    source_groups: tuple[str, ...] = Field(min_length=1)
    correlation_keys: tuple[str, ...] = Field(min_length=1)
    variant_of: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    difficulty: Literal["basic", "intermediate", "hard", "unrated"] = "unrated"
    history_turns: int = Field(default=0, ge=0, strict=True)
    necessary_evidence_count: int | None = Field(default=None, ge=0, strict=True)


class Dataset(Contract):
    revision: Literal["evaluation-dataset-v1"] = "evaluation-dataset-v1"
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    exposure: Literal["PUBLIC", "DEVELOPMENT_EXPOSED", "OWNER_SEALED"]
    license: str = Field(min_length=1)
    provenance: str = Field(min_length=1)
    sources: tuple[Source, ...] = ()
    tasks: tuple[Task, ...] = Field(min_length=1)
    gold_status: Literal["PROVISIONAL", "PARTIAL_HUMAN", "HUMAN_REVIEWED"] = "PROVISIONAL"
    legacy: ArtifactRef | None = None
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def references(self):
        tasks = {t.id: t for t in self.tasks}
        source_ids = {s.id for s in self.sources}
        if len(tasks) != len(self.tasks) or len(source_ids) != len(self.sources):
            raise ValueError("duplicate_task_or_source")
        for task in self.tasks:
            if self.sources and not set(task.source_ids) <= source_ids:
                raise ValueError("task_source_unavailable")
            for parent in task.variant_of:
                if parent not in tasks or tasks[parent].split != task.split:
                    raise ValueError("variant_split_leakage")
        return self


class Gold(Contract):
    revision: Literal["evaluation-gold-v1"] = "evaluation-gold-v1"
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    status: Literal["PROVISIONAL", "HUMAN_REVIEWED", "ADJUDICATED"]
    answerable: bool | None = None
    required_aspects: tuple[str, ...]
    # External review receipt identity, not an execution grant or a signature.
    review_receipt: ArtifactRef | None = None
    reference: str | None = None
    evidence_refs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def reviewed(self):
        if self.status != "PROVISIONAL" and self.review_receipt is None:
            raise ValueError("human_review_receipt_required")
        if len(set(self.required_aspects)) != len(self.required_aspects):
            raise ValueError("duplicate_gold_aspect")
        return self


class Rubric(Contract):
    revision: Literal["evaluation-rubric-v1"] = "evaluation-rubric-v1"
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    metric_refs: tuple[ArtifactRef, ...] = Field(min_length=1)
    critical_errors: tuple[str, ...]
    missing_policy: Literal["retain_planned_not_pass"] = "retain_planned_not_pass"
    review_policy: str = Field(min_length=1)


class Score(Contract):
    metric_id: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    status: Literal["MEASURED", "MISSING", "N/A", "UNCERTAIN", "INVALID"]
    numerator: float | None = None
    denominator: int | None = Field(default=None, ge=0, strict=True)
    value: float | None = None
    unit: str
    method: Literal["RULE", "HUMAN", "JUDGE"]
    reason: str | None = None
    evidence_refs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def measured(self):
        if self.status != "MEASURED":
            if self.value is not None or self.numerator is not None:
                raise ValueError("unmeasured_score_has_value")
            if self.status == "N/A" and self.denominator not in (0, None):
                raise ValueError("na_denominator_invalid")
        elif self.value is None or not math.isfinite(self.value) or self.denominator == 0:
            raise ValueError("measured_score_invalid")
        if self.unit == "ratio" and self.status == "MEASURED":
            if (
                self.denominator is None
                or self.numerator is None
                or not 0 <= self.numerator <= self.denominator
            ):
                raise ValueError("ratio_counts_required")
            if not math.isclose(self.value, self.numerator / self.denominator, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError("ratio_value_mismatch")
        return self


class Hypothesis(Contract):
    observation: str = Field(min_length=1)
    observation_refs: tuple[str, ...] = Field(min_length=1)
    prediction: str = Field(min_length=1)
    falsifier: str = Field(min_length=1)
    controls: tuple[str, ...] = Field(min_length=1)
    primary_metrics: tuple[str, ...] = Field(min_length=1)
    secondary_metrics: tuple[str, ...] = ()
    hard_constraints: tuple[str, ...] = Field(min_length=1)
    acceptance: str = Field(min_length=1)
    failure: str = Field(min_length=1)
    stop: str = Field(min_length=1)


class PlannedExecution(Contract):
    execution_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    family_id: str = Field(min_length=1)
    arm_id: str = Field(min_length=1)
    repeat: int = Field(ge=1, strict=True)
    mode: Literal["single_turn", "fixed_prefix", "closed_loop", "agent_task"]


class Experiment(Contract):
    revision: Literal["evaluation-experiment-v1"] = "evaluation-experiment-v1"
    id: str = Field(min_length=1)
    dataset: ArtifactRef
    gold: tuple[ArtifactRef, ...]
    rubric: ArtifactRef
    metric_plan: tuple[ArtifactRef, ...] = Field(min_length=1)
    certificate_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    hypothesis: Hypothesis
    arms: dict[str, dict[str, str]]
    planned: tuple[PlannedExecution, ...] = Field(min_length=1)
    execution_kind: Literal["CONTROLLED_PRODUCT", "REAL_MODEL", "HISTORICAL_REPLAY"]
    authorization: Literal["PROVIDER_FREE_ONLY", "NOT_AUTHORIZED"] = "PROVIDER_FREE_ONLY"
    uncertainty: str = Field(min_length=1)

    @model_validator(mode="after")
    def membership(self):
        ids = [p.execution_id for p in self.planned]
        pairs = [(p.task_id, p.arm_id, p.repeat, p.mode) for p in self.planned]
        if len(set(ids)) != len(ids) or len(set(pairs)) != len(pairs):
            raise ValueError("duplicate_execution")
        if any(p.arm_id not in self.arms for p in self.planned):
            raise ValueError("unregistered_arm")
        if len({m.id for m in self.metric_plan}) != len(self.metric_plan):
            raise ValueError("duplicate_metric_plan")
        if not set(self.hypothesis.primary_metrics + self.hypothesis.secondary_metrics) <= {
            m.id for m in self.metric_plan
        }:
            raise ValueError("unplanned_hypothesis_metric")
        if self.execution_kind != "CONTROLLED_PRODUCT" and self.authorization != "NOT_AUTHORIZED":
            raise ValueError("noncontrolled_execution_not_authorized")
        return self


class ExecutionReceipt(PlannedExecution):
    revision: Literal["evaluation-execution-v1"] = "evaluation-execution-v1"
    experiment_id: str
    manifest_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    certificate_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    status: Literal[
        "NOT_RUN",
        "ACCEPTED",
        "FAILED",
        "CANCELLED",
        "INTERRUPTED",
        "UNKNOWN",
        "STALE",
        "ADMITTED",
        "UNAVAILABLE",
        "INVALID",
    ]
    execution_kind: Literal["CONTROLLED_PRODUCT", "REAL_MODEL", "HISTORICAL_REPLAY"]
    conversation_id: str | None = None
    turn_id: str | None = None
    run_id: str | None = None
    acceptance_id: str | None = None
    result_kind: Literal["documentary_answer", "clarification", "evidence_insufficient"] | None = None
    elapsed_ms: float | None = Field(default=None, ge=0)
    timeout_censored: bool = False
    artifacts: dict[str, str] = {}
    error_code: str | None = Field(default=None, pattern="^[a-z][a-z0-9_]{0,95}$")
    provider_calls: int = Field(default=0, ge=0, strict=True)
    input_tokens: int | None = Field(default=None, ge=0, strict=True)
    output_tokens: int | None = Field(default=None, ge=0, strict=True)
    estimated_cost: Decimal | None = Field(default=None, ge=0)
    currency: Literal["CNY", "USD"] | None = None

    @model_validator(mode="after")
    def result_identity(self):
        if self.status == "ACCEPTED":
            if not all(
                (self.run_id, self.turn_id, self.conversation_id, self.acceptance_id, self.result_kind)
            ):
                raise ValueError("accepted_identity_required")
        elif self.acceptance_id is not None or self.result_kind is not None:
            raise ValueError("unaccepted_result_forbidden")
        if self.execution_kind == "CONTROLLED_PRODUCT" and (
            self.provider_calls
            or self.estimated_cost is not None
            or self.input_tokens is not None
            or self.output_tokens is not None
        ):
            raise ValueError("controlled_data_not_real_usage")
        if (self.estimated_cost is None) != (self.currency is None):
            raise ValueError("cost_currency_required")
        if any(len(v) != 64 or any(c not in "0123456789abcdef" for c in v) for v in self.artifacts.values()):
            raise ValueError("artifact_digest_invalid")
        return self
