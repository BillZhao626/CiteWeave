"""Versioned E0 diagnostics; semantic labels are external, reviewed inputs.

This module performs no provider calls and cannot certify product source bindings.
Input observations must come from a resolver/trace adapter with matching identities.
"""

from collections.abc import Callable
from typing import Literal

from pydantic import Field, StrictBool, model_validator

from citeweave.evaluation.foundation.contracts import Contract, Score
from citeweave.evaluation.metrics import ranking_metrics

REVISION = "1"
GoldStatus = Literal["VERIFIED", "PENDING", "UNCERTAIN"]
REVIEW_METRICS = (
    "assertion_correctness",
    "claim_correctness",
    "answer_completeness",
    "claim_semantic_support",
    "correct_refusal",
    "incorrect_refusal",
    "overanswer",
    "history_binding",
    "rewrite_fidelity",
    "correction_supersession",
    "history_contamination",
)


def _score(metric_id, numerator, denominator, *, method="RULE", refs=(), status=None, reason=None):
    if status is None:
        status = "MEASURED" if denominator else "N/A"
    measured = status == "MEASURED"
    return Score(
        metric_id=metric_id,
        revision=REVISION,
        status=status,
        numerator=numerator if measured else None,
        denominator=denominator,
        value=numerator / denominator if measured else None,
        unit="ratio",
        method=method,
        reason=reason,
        evidence_refs=tuple(dict.fromkeys(refs)),
    )


class EvidenceKey(Contract):
    """An exact immutable source/version/span binding, not a bare chunk hit."""

    source_id: str = Field(min_length=1)
    document_version_id: str = Field(min_length=1)
    span_id: str = Field(min_length=1)
    start: int = Field(ge=0, strict=True)
    end: int = Field(gt=0, strict=True)

    @model_validator(mode="after")
    def offsets(self):
        if self.end <= self.start:
            raise ValueError("evidence_offsets_invalid")
        return self


class EvidenceObservation(Contract):
    identity: EvidenceKey
    physical_valid: StrictBool | None
    authorized: StrictBool | None


class RequiredAspect(Contract):
    """Every alternative is an AND group; alternatives are OR choices."""

    aspect_id: str = Field(min_length=1)
    alternatives: tuple[tuple[EvidenceKey, ...], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def groups(self):
        if any(not group or len(set(group)) != len(group) for group in self.alternatives):
            raise ValueError("complete_nonempty_alternatives_required")
        return self


class EvidenceMetricInput(Contract):
    required_aspects: tuple[RequiredAspect, ...]
    materialized: tuple[EvidenceObservation, ...]
    gold_status: GoldStatus
    gold_ref: str = Field(min_length=1)
    trace_ref: str = Field(min_length=1)
    materialization_complete: StrictBool = True

    @model_validator(mode="after")
    def identities(self):
        aspect_ids = [a.aspect_id for a in self.required_aspects]
        keys = [a.identity for a in self.materialized]
        if len(set(aspect_ids)) != len(aspect_ids) or len(set(keys)) != len(keys):
            raise ValueError("duplicate_evidence_or_aspect")
        return self


def _evidence_status(payload):
    if any(i.authorized is False or i.physical_valid is False for i in payload.materialized):
        return "INVALID", "unauthorized_or_physically_invalid_evidence"
    if not payload.materialization_complete or any(
        i.authorized is None or i.physical_valid is None for i in payload.materialized
    ):
        return "MISSING", "materialization_or_validation_incomplete"
    if payload.gold_status == "PENDING":
        return "MISSING", "gold_review_pending"
    if payload.gold_status == "UNCERTAIN":
        return "UNCERTAIN", "gold_review_uncertain"
    return None, None


def covered_aspects(required, materialized):
    found = {i.identity for i in materialized}
    return {a.aspect_id for a in required if any(set(group) <= found for group in a.alternatives)}


def necessary_evidence_recall(payload: EvidenceMetricInput) -> Score:
    """Fraction of reviewed necessary aspects with a fully materialized support group."""
    status, reason = _evidence_status(payload)
    return _score(
        "necessary_evidence_recall",
        len(covered_aspects(payload.required_aspects, payload.materialized)),
        len(payload.required_aspects),
        refs=(payload.gold_ref, payload.trace_ref),
        status=status,
        reason=reason,
    )


def evidence_pack_sufficiency(payload: EvidenceMetricInput) -> Score:
    """Task-level coverage of all approved aspects; not independent semantic entailment."""
    status, reason = _evidence_status(payload)
    covered = covered_aspects(payload.required_aspects, payload.materialized)
    return _score(
        "evidence_pack_sufficiency",
        int(len(covered) == len(payload.required_aspects)),
        int(bool(payload.required_aspects)),
        refs=(payload.gold_ref, payload.trace_ref),
        status=status,
        reason=reason or "finite_reviewed_gold_coverage_not_open_world_sufficiency",
    )


class StageEvidence(Contract):
    stage: str = Field(min_length=1)
    materialized: tuple[EvidenceObservation, ...]
    complete: StrictBool = True


class StageEdge(Contract):
    upstream: str
    downstream: str
    relationship: Literal["BRANCH_MERGE", "FILTER", "EXPANSION"]


class StageFunnelInput(Contract):
    required_aspects: tuple[RequiredAspect, ...]
    stages: tuple[StageEvidence, ...] = Field(min_length=1)
    edges: tuple[StageEdge, ...]
    gold_status: GoldStatus
    gold_ref: str = Field(min_length=1)
    trace_ref: str = Field(min_length=1)

    @model_validator(mode="after")
    def topology(self):
        names = [stage.stage for stage in self.stages]
        if len(set(names)) != len(names):
            raise ValueError("duplicate_stage")
        pairs = [(e.upstream, e.downstream) for e in self.edges]
        if len(set(pairs)) != len(pairs):
            raise ValueError("duplicate_edge")
        for edge in self.edges:
            if edge.upstream not in names or edge.downstream not in names:
                raise ValueError("unknown_stage_edge")
            if names.index(edge.upstream) >= names.index(edge.downstream):
                raise ValueError("stage_edge_not_topologically_ordered")
        # Validate complete identities consistently with individual stage metrics.
        for stage in self.stages:
            EvidenceMetricInput(
                required_aspects=self.required_aspects,
                materialized=stage.materialized,
                gold_status=self.gold_status,
                gold_ref=self.gold_ref,
                trace_ref=self.trace_ref,
            )
        return self


class StageEdgeResult(StageEdge):
    retained: Score
    required_retained: Score
    added_count: int | None = Field(default=None, ge=0, strict=True)
    lost_count: int | None = Field(default=None, ge=0, strict=True)


class StageFunnelReport(Contract):
    revision: Literal["stage-funnel-v1"] = "stage-funnel-v1"
    stages: dict[str, Score]
    edges: tuple[StageEdgeResult, ...]


class StageComparisonInput(Contract):
    funnel: StageFunnelInput
    upstream: str
    downstream: str


def _stage_comparison(payload: StageComparisonInput, metric_id: str) -> Score:
    report = stage_funnel(payload.funnel)
    for edge in report.edges:
        if (edge.upstream, edge.downstream) == (payload.upstream, payload.downstream):
            return edge.retained if metric_id == "stage_atom_retention" else edge.required_retained
    raise ValueError("stage_comparison_edge_missing")


def stage_funnel(payload: StageFunnelInput) -> StageFunnelReport:
    """Edges compare span membership, not ranks; expansion additions remain separate."""
    inputs = {
        stage.stage: EvidenceMetricInput(
            required_aspects=payload.required_aspects,
            materialized=stage.materialized,
            materialization_complete=stage.complete,
            gold_status=payload.gold_status,
            gold_ref=payload.gold_ref,
            trace_ref=payload.trace_ref,
        )
        for stage in payload.stages
    }
    stages = {name: necessary_evidence_recall(stage) for name, stage in inputs.items()}
    edges = []
    for edge in payload.edges:
        before, after = inputs[edge.upstream], inputs[edge.downstream]
        status, reason = _evidence_status(before)
        after_status, after_reason = _evidence_status(after)
        if after_status == "INVALID" or status is None:
            status, reason = after_status, after_reason
        left = {a.identity for a in before.materialized}
        right = {a.identity for a in after.materialized}
        required_left = covered_aspects(payload.required_aspects, before.materialized)
        required_right = covered_aspects(payload.required_aspects, after.materialized)
        known = status is None
        added, lost = (len(right - left), len(left - right)) if known else (None, None)
        if known and edge.relationship == "FILTER" and added:
            status, reason = "INVALID", "filter_stage_has_undeclared_additions"
        refs = (payload.trace_ref, payload.gold_ref)
        edges.append(
            StageEdgeResult(
                **edge.model_dump(),
                retained=_score(
                    "stage_atom_retention",
                    len(left & right),
                    len(left),
                    refs=refs,
                    status=status,
                    reason=reason,
                ),
                required_retained=_score(
                    "stage_required_aspect_retention",
                    len(required_left & required_right),
                    len(required_left),
                    refs=refs,
                    status=status,
                    reason=reason,
                ),
                added_count=added,
                lost_count=lost,
            )
        )
    return StageFunnelReport(stages=stages, edges=tuple(edges))


class ReviewLabel(Contract):
    item_id: str = Field(min_length=1)
    verdict: Literal["PASS", "FAIL", "PENDING", "UNCERTAIN"]
    reference: str = Field(min_length=1)


class ReviewMetricInput(Contract):
    """Applicability is an input frozen before reviewing, never inferred from labels."""

    planned_item_ids: tuple[str, ...]
    not_applicable_item_ids: tuple[str, ...] = ()
    labels: tuple[ReviewLabel, ...]
    method: Literal["HUMAN", "JUDGE"]
    rubric_id: str = Field(min_length=1)
    rubric_revision: str = Field(min_length=1)
    calibration_ref: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def membership(self):
        planned = set(self.planned_item_ids)
        excluded = set(self.not_applicable_item_ids)
        reviewed = [label.item_id for label in self.labels]
        if any(not identity.strip() for identity in (*self.planned_item_ids, *self.not_applicable_item_ids)):
            raise ValueError("review_item_identity_empty")
        if len(planned) != len(self.planned_item_ids) or len(excluded) != len(self.not_applicable_item_ids):
            raise ValueError("duplicate_planned_or_na_item")
        if (
            not excluded <= planned
            or len(set(reviewed)) != len(reviewed)
            or not set(reviewed) <= planned - excluded
        ):
            raise ValueError("review_membership_invalid")
        return self


def reviewed_metric(metric_id: str, payload: ReviewMetricInput) -> Score:
    if metric_id not in REVIEW_METRICS:
        raise ValueError("unknown_review_metric")
    eligible = set(payload.planned_item_ids) - set(payload.not_applicable_item_ids)
    labels = {label.item_id: label for label in payload.labels}
    refs = (f"{payload.rubric_id}@{payload.rubric_revision}", *(label.reference for label in payload.labels))
    status, reason = None, None
    if eligible:
        if set(labels) != eligible or any(label.verdict == "PENDING" for label in payload.labels):
            status, reason = "MISSING", "required_review_labels_missing_or_pending"
        elif any(label.verdict == "UNCERTAIN" for label in payload.labels):
            status, reason = "UNCERTAIN", "review_disagreement_or_uncertainty"
        elif payload.method == "JUDGE" and payload.calibration_ref is None:
            status, reason = "UNCERTAIN", "judge_calibration_not_supplied"
    if payload.calibration_ref:
        refs += (payload.calibration_ref,)
    # Error rates use the FAIL count; desirable quality rates use the PASS count.
    positive = "FAIL" if metric_id in {"incorrect_refusal", "overanswer", "history_contamination"} else "PASS"
    return _score(
        metric_id,
        sum(label.verdict == positive for label in payload.labels),
        len(eligible),
        method=payload.method,
        refs=refs,
        status=status,
        reason=reason,
    )


class CitationCheck(Contract):
    citation_id: str = Field(min_length=1)
    physical_valid: StrictBool | None
    authorized: StrictBool | None
    reference: str = Field(min_length=1)


class PhysicalCitationInput(Contract):
    citations: tuple[CitationCheck, ...]

    @model_validator(mode="after")
    def unique(self):
        ids = [citation.citation_id for citation in self.citations]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate_citation")
        return self


def physical_citation_validity(payload: PhysicalCitationInput) -> Score:
    incomplete = any(c.physical_valid is None or c.authorized is None for c in payload.citations)
    return _score(
        "physical_citation_validity",
        sum(c.physical_valid is True and c.authorized is True for c in payload.citations),
        len(payload.citations),
        refs=tuple(c.reference for c in payload.citations),
        status="MISSING" if incomplete else None,
        reason="citation_resolver_observation_missing" if incomplete else None,
    )


class SourceBinding(Contract):
    source_id: str = Field(min_length=1)
    document_version_id: str = Field(min_length=1)


class SourceAttributionClaim(Contract):
    claim_id: str = Field(min_length=1)
    expected_sources: tuple[SourceBinding, ...] = Field(min_length=1)
    attributed_source: SourceBinding | None
    reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def alternatives(self):
        if len(set(self.expected_sources)) != len(self.expected_sources):
            raise ValueError("duplicate_source_alternative")
        return self


class SourceAttributionInput(Contract):
    planned_claim_ids: tuple[str, ...]
    claims: tuple[SourceAttributionClaim, ...]
    gold_ref: str = Field(min_length=1)
    gold_status: GoldStatus

    @model_validator(mode="after")
    def membership(self):
        planned = set(self.planned_claim_ids)
        claims = [claim.claim_id for claim in self.claims]
        if any(not identity.strip() for identity in self.planned_claim_ids):
            raise ValueError("source_claim_identity_empty")
        if (
            len(planned) != len(self.planned_claim_ids)
            or len(claims) != len(set(claims))
            or not set(claims) <= planned
        ):
            raise ValueError("source_attribution_membership_invalid")
        return self


def source_attribution_error(payload: SourceAttributionInput) -> Score:
    known = {claim.claim_id for claim in payload.claims if claim.attributed_source is not None}
    status, reason = None, None
    if payload.gold_status != "VERIFIED":
        status = "MISSING" if payload.gold_status == "PENDING" else "UNCERTAIN"
        reason = "source_gold_not_verified"
    elif known != set(payload.planned_claim_ids):
        status, reason = "MISSING", "claim_attribution_observation_missing"
    return _score(
        "source_attribution_error",
        sum(claim.attributed_source not in claim.expected_sources for claim in payload.claims),
        len(payload.planned_claim_ids),
        refs=(payload.gold_ref, *(claim.reference for claim in payload.claims)),
        status=status,
        reason=reason,
    )


class MetricRegistry:
    """The key includes a revision; replacement and result-identity drift are errors."""

    def __init__(self):
        self._evaluators: dict[tuple[str, str], Callable[[object], Score]] = {}

    def register(self, metric_id: str, revision: str, evaluator: Callable[[object], Score]):
        if not metric_id or not revision or not callable(evaluator):
            raise ValueError("metric_registration_invalid")
        key = metric_id, revision
        if key in self._evaluators:
            raise ValueError("metric_already_registered")
        self._evaluators[key] = evaluator

    def evaluate(self, metric_id: str, revision: str, payload: object) -> Score:
        result = self.lookup(metric_id, revision)(payload)
        if not isinstance(result, Score) or (result.metric_id, result.revision) != (metric_id, revision):
            raise ValueError("evaluator_score_identity_mismatch")
        return result

    def lookup(self, metric_id: str, revision: str) -> Callable[[object], Score]:
        return self._evaluators[(metric_id, revision)]

    @property
    def identities(self) -> tuple[tuple[str, str], ...]:
        return tuple(sorted(self._evaluators))


def default_registry() -> MetricRegistry:
    from citeweave.evaluation.foundation.range_metrics import RANGE_METRICS, range_evaluator

    registry = MetricRegistry()
    for name, evaluator in (
        ("necessary_evidence_recall", necessary_evidence_recall),
        ("evidence_pack_sufficiency", evidence_pack_sufficiency),
        ("physical_citation_validity", physical_citation_validity),
        ("source_attribution_error", source_attribution_error),
    ):
        registry.register(name, REVISION, evaluator)
    for name in REVIEW_METRICS:
        registry.register(name, REVISION, lambda payload, metric_id=name: reviewed_metric(metric_id, payload))
    for name in ("stage_atom_retention", "stage_required_aspect_retention"):
        registry.register(
            name, REVISION, lambda payload, metric_id=name: _stage_comparison(payload, metric_id)
        )
    for name in RANGE_METRICS:
        registry.register(name, REVISION, range_evaluator(name))
    return registry


def ranking_compatibility(ranking: list[str], relevant: set[str], k: int) -> dict:
    """Delegate unchanged historical hit/recall/MRR/nDCG and empty-Gold semantics."""
    return ranking_metrics(ranking, relevant, k)
