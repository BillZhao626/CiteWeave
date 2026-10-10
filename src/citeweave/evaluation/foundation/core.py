"""Evaluation Core v1 additions over the E0 contracts, never a second ledger."""

from collections.abc import Callable
from typing import Literal, Protocol

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Score, Task, digest
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.reporting import ArtifactStore


class MetricDefinition(Contract):
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    layer: str = Field(pattern=r"^(R[1-5]|A[1-5])$")
    unit: Literal["ratio", "count", "ms", "tokens", "CNY"]
    denominator: str = Field(min_length=1)
    applicability: Literal["RAG", "AGENT", "BOTH"]
    direction: Literal["higher", "lower", "descriptive"]
    evidence_level: Literal["RULE", "SEMANTIC", "PROVISIONAL_RANGE"]
    implementation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    missing_policy: Literal["retain_planned_not_pass"] = "retain_planned_not_pass"


class Environment(Contract):
    id: str
    version: str
    kind: Literal["RAG", "AGENT"]
    source_refs: tuple[ArtifactRef, ...] = ()
    tool_catalogue: ArtifactRef | None = None
    scope: tuple[str, ...]
    expected_state: ArtifactRef | None = None
    execution_evidence: Literal["REAL_E2", "REAL_E4BC", "CONTROLLED_PRODUCT", "SYNTHETIC_AGENT"]


class EvaluationInput(Contract):
    """Immutable identity wrapper; evaluators consume only explicitly frozen material."""

    task: Task
    execution: ArtifactRef
    execution_status: str
    environment: Environment
    gold: ArtifactRef
    gold_status: Literal["PROVISIONAL", "HUMAN_REVIEWED", "ADJUDICATED"]
    output: ArtifactRef | None
    trace: ArtifactRef | None
    materials: dict[str, ArtifactRef] = {}

    @model_validator(mode="after")
    def task_environment(self):
        if self.task.kind != self.environment.kind or self.task.split == "SealedConfirmation":
            raise ValueError("core_task_environment_or_custody_mismatch")
        if (self.environment.execution_evidence in {"REAL_E2", "REAL_E4BC"} and self.task.kind != "RAG") or (
            self.environment.execution_evidence == "SYNTHETIC_AGENT" and self.task.kind != "AGENT"
        ):
            raise ValueError("core_execution_evidence_kind_mismatch")
        if self.execution_status not in {
            "ACCEPTED",
            "FAILED",
            "UNKNOWN",
            "NOT_RUN",
            "CANCELLED",
            "INTERRUPTED",
            "STALE",
            "ADMITTED",
            "UNAVAILABLE",
            "INVALID",
        }:
            raise ValueError("core_execution_status_invalid")
        if self.execution_status == "ACCEPTED" and (self.output is None or self.trace is None):
            raise ValueError("core_accepted_material_missing")
        return self


class ScoreRevision(Contract):
    revision: Literal["evaluation-score-revision-v1"] = "evaluation-score-revision-v1"
    id: str
    version: str
    input: ArtifactRef
    task: ArtifactRef
    execution: ArtifactRef
    rubric: ArtifactRef
    gold: ArtifactRef
    metrics: tuple[ArtifactRef, ...]
    scores: tuple[Score, ...]
    previous: ArtifactRef | None = None
    change_reason: str = Field(min_length=1)
    differences: dict[str, str] = {}
    composite: Literal["NOT_DEFINED"] = "NOT_DEFINED"

    @model_validator(mode="after")
    def score_plan(self):
        plan = {(m.id, m.version) for m in self.metrics}
        keys = [(s.metric_id, s.revision) for s in self.scores]
        if len(plan) != len(self.metrics) or len(set(keys)) != len(keys) or set(keys) != plan:
            raise ValueError("score_revision_metric_membership")
        if (
            self.previous is not None
            and self.previous.id == self.id
            and self.previous.version == self.version
        ):
            raise ValueError("score_revision_requires_new_identity")
        return self


class Evaluator(Protocol):
    def __call__(self, observation: EvaluationInput) -> tuple[Score, ...]: ...


class FeedbackCase(Contract):
    id: str
    version: str
    failure_execution: ArtifactRef
    trace_refs: tuple[ArtifactRef, ...] = Field(min_length=1)
    diagnosis: str
    hypothesis: str
    falsifier: str
    regression_case: ArtifactRef
    comparison: ArtifactRef | None = None
    verification: Literal["ENGINEERING_REGRESSION_VERIFIED", "HYPOTHESIS_ONLY"]
    product_change: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"


def regrade(
    observation,
    *,
    rubric,
    definitions,
    evaluator: Callable,
    identity,
    version,
    reason,
    previous=None,
    review_plan=None,
    human_review=None,
):
    """No model dispatch; copy/revalidate at boundaries to contain nested mutable inputs."""
    value = EvaluationInput.model_validate(observation.model_dump(mode="json"))
    before = digest(value)
    definitions = tuple(MetricDefinition.model_validate(m.model_dump(mode="json")) for m in definitions)
    if len({m.id for m in definitions}) != len(definitions):
        raise ValueError("duplicate_metric_definition")
    if any(m.applicability not in {value.task.kind, "BOTH"} for m in definitions):
        raise ValueError("metric_task_not_applicable")
    scores = tuple(Score.model_validate(s.model_dump(mode="json")) for s in evaluator(value))
    if digest(value) != before:
        raise ValueError("evaluator_mutated_input")
    # Runtime/failure observations can be measured on failed executions; quality cannot.
    layers = {m.id: m.layer for m in definitions}
    units = {m.id: m.unit for m in definitions}
    levels = {m.id: m.evidence_level for m in definitions}
    for s in scores:
        if s.metric_id in units and s.unit != units[s.metric_id]:
            raise ValueError("metric_unit_mismatch")
        if levels.get(s.metric_id) == "SEMANTIC" and s.status == "MEASURED":
            plan, review = value.materials.get("review_plan"), value.materials.get("human_review")
            if (
                value.gold_status == "PROVISIONAL"
                or s.method != "HUMAN"
                or plan is None
                or review is None
                or not {plan.sha256, review.sha256} <= set(s.evidence_refs)
            ):
                raise ValueError("formal_semantic_requires_bound_reviewed_gold_and_human")
            from citeweave.evaluation.foundation.hybrid import (
                ReviewImport,
                ReviewPlan,
                import_human,
                semantic_vector,
            )

            if review_plan is None or human_review is None:
                raise ValueError("formal_semantic_requires_replayable_review_material")
            bound_plan = ReviewPlan.model_validate(review_plan.model_dump(mode="json"))
            bound_review = ReviewImport.model_validate(human_review.model_dump(mode="json"))
            if (
                artifact_ref(bound_plan) != plan
                or artifact_ref(bound_review) != review
                or bound_plan.execution != value.execution
                or bound_plan.judge_input.task != task_ref(value.task)
                or bound_plan.judge_input.gold != value.gold
                or bound_plan.gold_status != value.gold_status
                or bound_plan.judge_input.rubric != rubric
                or any(
                    value.materials.get("review_" + name) != getattr(bound_plan.judge_input, name)
                    for name in ("output", "evidence", "segmentation")
                )
            ):
                raise ValueError("formal_semantic_review_binding_mismatch")
            expected = {
                x.metric_id: x
                for x in semantic_vector(
                    bound_plan, import_human(bound_plan, bound_review), human_import=bound_review
                )
            }
            if s.metric_id not in expected or s != expected[s.metric_id].model_copy(
                update={"revision": s.revision}
            ):
                raise ValueError("formal_semantic_score_not_reproducible")
        if levels.get(s.metric_id) in {"RULE", "PROVISIONAL_RANGE"} and s.method != "RULE":
            raise ValueError("rule_metric_method_mismatch")
        if value.execution_status != "ACCEPTED" and layers.get(s.metric_id) not in {"R5", "A5"}:
            if s.status in {"MEASURED", "N/A"}:
                raise ValueError("unaccepted_quality_forbidden")
    if previous is not None:
        previous = ScoreRevision.model_validate(previous.model_dump(mode="json"))
        if previous.execution != value.execution or previous.task != task_ref(value.task):
            raise ValueError("regrade_execution_identity_mismatch")
        prior_refs = {(m.id, m.version): m for m in (*previous.metrics, previous.rubric, previous.gold)}
        for ref in (*tuple(artifact_ref(m) for m in definitions), rubric, value.gold):
            prior = prior_refs.get((ref.id, ref.version))
            if prior is not None and prior.sha256 != ref.sha256:
                raise ValueError("artifact_bytes_changed_requires_new_version")
    old = {s.metric_id: s for s in previous.scores} if previous else {}
    differences = {}
    for s in scores:
        prior = old.get(s.metric_id)
        if prior != s:
            differences[s.metric_id] = "ADDED" if prior is None else "VERSION_OR_ASSESSMENT_CHANGED"
    return ScoreRevision(
        id=identity,
        version=version,
        input=ArtifactRef(id=value.execution.id + "-input", version="1", sha256=before),
        task=task_ref(value.task),
        execution=value.execution,
        rubric=rubric,
        gold=value.gold,
        metrics=tuple(artifact_ref(m) for m in definitions),
        scores=scores,
        previous=artifact_ref(previous) if previous else None,
        change_reason=reason,
        differences=differences,
    )


def save_revision(store: ArtifactStore, revision: ScoreRevision):
    revision = ScoreRevision.model_validate(revision.model_dump(mode="json"))
    return store.write("score", revision.id + "-" + revision.version, revision)


def rule_score(metric, numerator, denominator, *, revision="1", status=None, reason=None, refs=()):
    status = status or ("MEASURED" if denominator else "N/A")
    return Score(
        metric_id=metric,
        revision=revision,
        status=status,
        numerator=numerator if status == "MEASURED" else None,
        denominator=denominator,
        value=numerator / denominator if status == "MEASURED" else None,
        unit="ratio",
        method="RULE",
        reason=reason,
        evidence_refs=refs,
    )
