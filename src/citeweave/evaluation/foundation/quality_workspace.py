"""Bounded, authenticated projections of archived quality runs; never execution authority."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Score

SafeId = str
ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"
TaskVerdict = Literal["PASS", "PARTIAL", "FAIL", "UNSURE", "NOT_ASSESSED"]
AspectVerdict = Literal["PASS", "PARTIAL", "FAIL", "UNSURE", "MISSING"]
DETAIL_LIMIT = 16_000_000


class QualityClaimSupport(Contract):
    counts: dict[str, int] = Field(default_factory=dict)
    denominator: int | None = Field(default=None, ge=0)
    scope: str = Field(min_length=1, max_length=2000)
    comparable: Literal[False] = False

    @model_validator(mode="after")
    def denominator_matches(self):
        if any(v < 0 for v in self.counts.values()):
            raise ValueError("quality_negative_claim_count")
        if self.denominator is not None and sum(self.counts.values()) != self.denominator:
            raise ValueError("quality_claim_denominator_mismatch")
        return self


class QualityTaskIndex(Contract):
    id: SafeId = Field(pattern=ID_PATTERN)
    instance: str | None = Field(default=None, max_length=128)
    case_id: str = Field(min_length=1, max_length=256)
    verdict: TaskVerdict
    runtime_status: str = Field(min_length=1, max_length=128)
    legal_terminal: bool
    detail: ArtifactRef


class QualityBatchView(Contract):
    id: SafeId = Field(pattern=ID_PATTERN)
    scope: Literal["FULL_COHORT", "PARTIAL_EXPERIMENT"]
    assessment: ArtifactRef
    source_heads: tuple[str, ...] = ()
    score_version: str | None = Field(default=None, max_length=2000)
    model_identity: str | None = Field(default=None, max_length=4000)
    configuration_identity: str | None = Field(default=None, max_length=4000)
    gold_identity: str | None = Field(default=None, max_length=2000)
    dataset_identity: str | None = Field(default=None, max_length=2000)
    planned: int = Field(ge=1, le=1000)
    task_counts: dict[str, int]
    aspect_counts: dict[str, int]
    aspect_denominator: int = Field(ge=0)
    legal_terminals: int = Field(ge=0)
    final_answers: int = Field(ge=0)
    missing_assessments: int = Field(ge=0)
    human_status: str = Field(default="HUMAN_PENDING", min_length=1, max_length=2000)
    judge_status: str = Field(default="NOT_RUN", min_length=1, max_length=2000)
    independent_test: Literal["NOT_RUN"] = "NOT_RUN"
    release: Literal["NO_GO"] = "NO_GO"
    assessment_origin: Literal["AI_PROVISIONAL"] = "AI_PROVISIONAL"
    claim_support: QualityClaimSupport
    serious_error_count: int | None = Field(default=None, ge=0)
    tasks: tuple[QualityTaskIndex, ...] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def complete_plan(self):
        if len(self.tasks) != self.planned or len({t.id for t in self.tasks}) != self.planned:
            raise ValueError("quality_batch_plan_mismatch")
        if self.scope == "FULL_COHORT" and len({t.case_id for t in self.tasks}) != self.planned:
            raise ValueError("quality_full_cohort_duplicate_case")
        if any(v < 0 for counts in (self.task_counts, self.aspect_counts) for v in counts.values()):
            raise ValueError("quality_negative_count")
        expected = Counter(t.verdict for t in self.tasks)
        if {k: v for k, v in self.task_counts.items() if v} != dict(expected):
            raise ValueError("quality_task_count_mismatch")
        if set(self.aspect_counts) - {"PASS", "PARTIAL", "FAIL", "UNSURE", "MISSING"}:
            raise ValueError("quality_aspect_status_invalid")
        if sum(self.aspect_counts.values()) != self.aspect_denominator:
            raise ValueError("quality_aspect_denominator_mismatch")
        if self.legal_terminals != sum(t.legal_terminal for t in self.tasks):
            raise ValueError("quality_legal_terminal_mismatch")
        if self.final_answers > self.legal_terminals or self.missing_assessments != expected["NOT_ASSESSED"]:
            raise ValueError("quality_batch_subset_mismatch")
        return self


class QualityTaskPair(Contract):
    baseline_task_id: SafeId = Field(pattern=ID_PATTERN)
    candidate_task_id: SafeId = Field(pattern=ID_PATTERN)


class QualityComparisonView(Contract):
    id: str = Field(min_length=1, max_length=256)
    baseline_id: SafeId = Field(pattern=ID_PATTERN)
    candidate_id: SafeId = Field(pattern=ID_PATTERN)
    comparison_kind: str = Field(min_length=1, max_length=256)
    comparable: bool
    causal_comparable: bool
    matched_tasks: tuple[QualityTaskPair, ...] = Field(default=(), max_length=1000)
    reasons: tuple[str, ...]
    new_pass: tuple[str, ...] = ()
    lost_pass: tuple[str, ...] = ()
    task_pass_delta: int | None = None
    aspect_pass_delta: int | None = None
    legal_terminal_delta: int | None = None
    decision: Literal["REJECTED", "NOT_ELIGIBLE", "REVIEW_REQUIRED"]


class QualityWorkspaceView(Contract):
    batches: tuple[QualityBatchView, ...] = Field(max_length=50)
    comparisons: tuple[QualityComparisonView, ...] = ()

    @model_validator(mode="after")
    def unique_batches_and_comparisons(self):
        batches = {b.id: b for b in self.batches}
        if len(batches) != len(self.batches) or len({c.id for c in self.comparisons}) != len(
            self.comparisons
        ):
            raise ValueError("quality_duplicate_identity")
        for comparison in self.comparisons:
            if comparison.baseline_id not in batches or comparison.candidate_id not in batches:
                raise ValueError("quality_comparison_unknown_batch")
            expected = compare_quality_batches(
                batches[comparison.baseline_id],
                batches[comparison.candidate_id],
                identity=comparison.id,
                matched_tasks=comparison.matched_tasks,
            )
            if comparison != expected:
                raise ValueError("quality_comparison_not_reproducible")
        return self


class QualityAspectView(Contract):
    id: str = Field(min_length=1, max_length=256)
    text: str = Field(max_length=32000)
    status: AspectVerdict
    reason: str = Field(max_length=32000)


class QualityEvidenceView(Contract):
    label: str = Field(max_length=256)
    evidence_id: str = Field(max_length=256)
    document_version_id: str = Field(max_length=256)
    source_version: str | None = Field(default=None, max_length=1000)
    filename: str | None = Field(default=None, max_length=1000)
    block_id: str = Field(max_length=256)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    quote: str = Field(max_length=262144)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def exact_quote_identity(self):
        if self.end <= self.start:
            raise ValueError("quality_evidence_span_invalid")
        if hashlib.sha256(self.quote.encode("utf8")).hexdigest() != self.sha256:
            raise ValueError("quality_evidence_quote_hash_mismatch")
        return self


class QualityTraceView(Contract):
    stage: str = Field(min_length=1, max_length=256)
    payload_json: str = Field(max_length=8_000_000)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def payload_identity(self):
        json.loads(self.payload_json)
        if hashlib.sha256(self.payload_json.encode("utf8")).hexdigest() != self.sha256:
            raise ValueError("quality_trace_hash_mismatch")
        return self


class QualityTaskDetail(Contract):
    id: SafeId = Field(pattern=ID_PATTERN)
    batch_id: SafeId = Field(pattern=ID_PATTERN)
    case_id: str = Field(min_length=1, max_length=256)
    question: str = Field(min_length=1, max_length=65536)
    history_json: str = Field(default="[]", max_length=1_000_000)
    actual_answer: str | None = Field(default=None, max_length=1_000_000)
    aspects: tuple[QualityAspectView, ...] = Field(max_length=1000)
    evidence: tuple[QualityEvidenceView, ...] = Field(max_length=4000)
    actual_context_json: str = Field(default="null", max_length=8_000_000)
    actual_input_json: str = Field(default="null", max_length=8_000_000)
    trace: tuple[QualityTraceView, ...] = Field(max_length=2000)
    earliest_failure: str | None = Field(default=None, max_length=2000)
    reason: str = Field(max_length=32000)
    owner_decisions_json: str | None = Field(default=None, max_length=1_000_000)
    core_score: ArtifactRef | None = None
    core_scores: tuple[Score, ...] = ()
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def structured_material(self):
        for value in (
            self.history_json,
            self.actual_context_json,
            self.actual_input_json,
            self.owner_decisions_json,
        ):
            if value is not None:
                json.loads(value)
        if len({a.id for a in self.aspects}) != len(self.aspects):
            raise ValueError("quality_duplicate_aspect")
        return self


def compare_quality_batches(baseline, candidate, *, identity=None, matched_tasks=()):
    """Descriptive frozen-cohort comparison; cannot promote or certify a challenger."""
    baseline = QualityBatchView.model_validate(baseline.model_dump(mode="json"))
    candidate = QualityBatchView.model_validate(candidate.model_dump(mode="json"))
    pairs = tuple(QualityTaskPair.model_validate(p) for p in matched_tasks)
    baseline_tasks = {t.id: t for t in baseline.tasks}
    candidate_tasks = {t.id: t for t in candidate.tasks}
    if pairs and (
        baseline.scope != "PARTIAL_EXPERIMENT"
        or candidate.scope != "PARTIAL_EXPERIMENT"
        or len(pairs) != baseline.planned
        or len(pairs) != candidate.planned
        or len({p.baseline_task_id for p in pairs}) != len(pairs)
        or len({p.candidate_task_id for p in pairs}) != len(pairs)
        or {p.baseline_task_id for p in pairs} != baseline_tasks.keys()
        or {p.candidate_task_id for p in pairs} != candidate_tasks.keys()
        or any(
            baseline_tasks[p.baseline_task_id].case_id != candidate_tasks[p.candidate_task_id].case_id
            for p in pairs
        )
    ):
        raise ValueError("quality_explicit_partial_pair_identity_mismatch")
    reasons = []
    comparable = True
    standards_match = True
    if baseline.scope != "FULL_COHORT" or candidate.scope != "FULL_COHORT":
        comparable = False
        reasons.append("partial_experiment_cannot_replace_full_cohort")
    for field in ("score_version", "model_identity", "gold_identity", "dataset_identity"):
        a, b = getattr(baseline, field), getattr(candidate, field)
        if a is None or b is None or a != b:
            comparable = False
            standards_match = False
            reasons.append(field + "_missing_or_changed")
    left, right = {t.case_id: t for t in baseline.tasks}, {t.case_id: t for t in candidate.tasks}
    if left.keys() != right.keys():
        comparable = False
        reasons.append("planned_task_membership_changed")
    causal = False
    reasons.append("descriptive_runs_no_fixed_input_causal_control")
    if (
        not baseline.configuration_identity
        or not candidate.configuration_identity
        or (baseline.configuration_identity != candidate.configuration_identity)
    ):
        reasons.append("configuration_changed_or_missing_no_isolated_code_causality")
    new_pass, lost_pass = (), ()
    task_delta = aspect_delta = legal_delta = None
    decision = "NOT_ELIGIBLE"
    matched_partial = bool(pairs) and standards_match
    if matched_partial:
        reasons.append("explicit_matched_partial_instances_observation_only")
    if comparable or matched_partial:
        paired = (
            [(baseline_tasks[p.baseline_task_id], candidate_tasks[p.candidate_task_id]) for p in pairs]
            if matched_partial
            else [(left[k], right[k]) for k in left]
        )
        new_pass = tuple(sorted(a.case_id for a, b in paired if a.verdict != "PASS" and b.verdict == "PASS"))
        lost_pass = tuple(sorted(a.case_id for a, b in paired if a.verdict == "PASS" and b.verdict != "PASS"))
        task_delta = candidate.task_counts.get("PASS", 0) - baseline.task_counts.get("PASS", 0)
        legal_delta = candidate.legal_terminals - baseline.legal_terminals
        if baseline.aspect_denominator == candidate.aspect_denominator:
            aspect_delta = candidate.aspect_counts.get("PASS", 0) - baseline.aspect_counts.get("PASS", 0)
        else:
            reasons.append("necessary_aspect_denominator_changed")
        regressions = False
        if aspect_delta is not None and aspect_delta < 0:
            reasons.append("necessary_aspect_pass_regressed")
            regressions = True
        if legal_delta < 0:
            reasons.append("legal_terminal_regressed")
            regressions = True
        if candidate.serious_error_count is not None and baseline.serious_error_count is not None:
            if candidate.serious_error_count > baseline.serious_error_count:
                reasons.append("serious_errors_increased")
                regressions = True
        else:
            reasons.append("serious_errors_not_completely_assessed")
        if lost_pass:
            reasons.append("previous_pass_tasks_lost_require_protection_review")
        if task_delta <= 0:
            reasons.append("no_complete_task_pass_net_gain")
        reasons.append("claim_support_not_comparably_assessed")
        reasons.append("human_review_and_independent_test_pending")
        decision = "REJECTED" if regressions else "REVIEW_REQUIRED" if task_delta > 0 else "NOT_ELIGIBLE"
        if matched_partial:
            decision = "NOT_ELIGIBLE"
    return QualityComparisonView(
        id=identity or baseline.id + "-vs-" + candidate.id,
        baseline_id=baseline.id,
        candidate_id=candidate.id,
        comparison_kind="DESCRIPTIVE_DEVELOPMENT_COHORT"
        if comparable
        else "DESCRIPTIVE_MATCHED_PARTIAL"
        if matched_partial
        else "INCOMPATIBLE_OR_PARTIAL",
        comparable=comparable,
        causal_comparable=causal,
        matched_tasks=pairs,
        reasons=tuple(reasons),
        new_pass=new_pass,
        lost_pass=lost_pass,
        task_pass_delta=task_delta,
        aspect_pass_delta=aspect_delta,
        legal_terminal_delta=legal_delta,
        decision=decision,
    )


def read_quality_detail(root: Path | None, workspace: UUID, batch_id: str, task_id: str):
    """Resolve an allowlisted identifier, never a caller-supplied path or raw archive."""
    from citeweave.evaluation.foundation.workspace import read_snapshot

    if root is None:
        raise ValueError("evaluation_workspace_unconfigured")
    snapshot = read_snapshot(root, workspace)
    batches = snapshot.quality.batches if snapshot.quality else ()
    batch = next((b for b in batches if b.id == batch_id), None)
    task = next((t for t in batch.tasks if t.id == task_id), None) if batch else None
    if batch is None or task is None:
        raise ValueError("evaluation_quality_not_found")
    path = Path(root).absolute() / "quality" / batch.id / (task.id + ".json")
    try:
        if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
            raise ValueError("evaluation_quality_unsafe_path")
        if not path.is_file() or path.stat().st_size > DETAIL_LIMIT:
            raise ValueError("evaluation_quality_unavailable")
        raw = path.read_bytes()
        if len(raw) > DETAIL_LIMIT or hashlib.sha256(raw).hexdigest() != task.detail.sha256:
            raise ValueError("evaluation_quality_identity_mismatch")
        detail = QualityTaskDetail.model_validate_json(raw)
        if (detail.id, detail.batch_id, detail.case_id) != (task.id, batch.id, task.case_id):
            raise ValueError("evaluation_quality_identity_mismatch")
        return detail
    except OSError:
        raise ValueError("evaluation_quality_unavailable") from None
    except ValueError as exc:
        if str(exc).startswith("evaluation_quality_"):
            raise
        raise ValueError("evaluation_quality_invalid") from None
