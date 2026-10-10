"""Versioned union-of-spans metrics over exact immutable SourceRange groups."""

from typing import Literal

from citeweave.evaluation.foundation.contracts import Contract, Score
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.support import support_coverage
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup

RANGE_METRICS = (
    "source_range_group_recall",
    "source_range_aspect_completeness",
    "evidence_pack_range_sufficiency",
)


def range_evaluator(metric_id):
    return lambda payload: range_metric(metric_id, payload)


class RangeMetricInput(Contract):
    bindings: tuple[ProductEvidenceBinding, ...]
    workspace_id: str
    kb_id: str
    groups: tuple[SupportGroup, ...]
    aspects: tuple[Aspect, ...]
    materialized_span_ids: tuple[str, ...]
    materialization_complete: bool
    gold_status: Literal["VERIFIED", "PENDING", "UNCERTAIN"]
    gold_ref: str
    trace_ref: str
    require_ready: bool = True


def range_metric(metric_id, payload: RangeMetricInput):
    payload = RangeMetricInput.model_validate(payload.model_dump(mode="json"))
    if metric_id not in RANGE_METRICS:
        raise ValueError("unknown_range_metric")
    ids = {g.group_id for g in payload.groups}
    if (
        len(ids) != len(payload.groups)
        or len({a.aspect_id for a in payload.aspects}) != len(payload.aspects)
        or any(not set(a.required_groups) <= ids for a in payload.aspects)
    ):
        raise ValueError("range_support_group_mismatch")
    resolver = EvidenceResolver(
        payload.bindings,
        workspace_id=payload.workspace_id,
        kb_id=payload.kb_id,
        require_ready=payload.require_ready,
    )
    for group in payload.groups:
        for alternative in group.alternatives:
            for original in alternative:
                resolver.resolve(original)
    coverage = support_coverage(
        resolver.project(payload.materialized_span_ids),
        [g.model_dump() for g in payload.groups],
        [a.model_dump() for a in payload.aspects],
        [],
    )
    covered = set(coverage["groups"])
    numerator, denominator = {
        "source_range_group_recall": (len(covered), len(payload.groups)),
        "source_range_aspect_completeness": (
            sum(set(a.required_groups) <= covered for a in payload.aspects),
            len(payload.aspects),
        ),
        "evidence_pack_range_sufficiency": (int(covered == ids), int(bool(ids))),
    }[metric_id]
    # A bare empty support catalogue is insufficient evidence for refusal Gold.
    status = (
        "MISSING"
        if not payload.materialization_complete or payload.gold_status == "PENDING"
        else "UNCERTAIN"
        if payload.gold_status == "UNCERTAIN"
        else "MEASURED"
        if denominator
        else "N/A"
    )
    return Score(
        metric_id=metric_id,
        revision="1",
        status=status,
        numerator=numerator if status == "MEASURED" else None,
        denominator=denominator,
        value=numerator / denominator if status == "MEASURED" else None,
        unit="ratio",
        method="RULE",
        evidence_refs=(payload.gold_ref, payload.trace_ref),
        reason="finite_gold_range_coverage_not_semantic_entailment",
    )
