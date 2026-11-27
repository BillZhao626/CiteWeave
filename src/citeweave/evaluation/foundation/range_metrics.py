"""Versioned union-of-spans metrics over exact immutable SourceRange groups."""

from typing import Literal

from citeweave.evaluation.foundation.contracts import Contract, Score
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.support import covered_groups, support_coverage
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup

RANGE_METRICS = (
    "source_range_group_recall",
    "source_range_aspect_completeness",
    "evidence_pack_range_sufficiency",
)


def _partial_groups(groups, material):
    ranges = {}
    for atom in material:
        key = (atom["source_id"], atom["block_id"])
        ranges.setdefault(key, set()).add((atom["start_offset"], atom["end_offset"]))
    return {
        group["group_id"]
        for group in groups
        if any(
            start < target["end_offset"] and stop > target["start_offset"]
            for alternative in group["alternatives"]
            for target in alternative
            for start, stop in ranges.get((target["source_id"], target["block_id"]), ())
        )
    }


def layered_range_coverage(groups, stages):
    """Track complete alternative groups through observed, ordered range sets.

    Stages use ``None`` for missing material and an empty sequence for an
    observed empty stage. Reports can narrow a loss to an interval when an
    intermediate stage was unavailable. A recovery requires a measured absence.
    """
    group_ids = [g["group_id"] for g in groups]
    if len(set(group_ids)) != len(group_ids) or any(
        not g["alternatives"] or any(not alternative for alternative in g["alternatives"]) for g in groups
    ):
        raise ValueError("layered_range_support_group_mismatch")
    coverage = {
        stage: None if material is None else covered_groups(material, groups)
        for stage, material in stages.items()
    }
    partial = {
        stage: set() if material is None else _partial_groups(groups, material) - (coverage[stage] or set())
        for stage, material in stages.items()
    }
    stage_positions = {stage: index for index, stage in enumerate(stages)}
    histories = {}
    for identity in group_ids:
        last = None
        losses, recoveries = [], []
        for stage, complete in coverage.items():
            if complete is None:
                continue
            present = identity in complete
            if last is None and not present:
                losses.append(dict(last_present=None, first_observed_absent=stage, interval=True))
            elif last is not None and last[1] != present:
                previous, _, previous_index = last
                separated = stage_positions[stage] - previous_index > 1
                if present:
                    recoveries.append(
                        dict(last_absent=previous, first_observed_present=stage, interval=separated)
                    )
                else:
                    losses.append(
                        dict(last_present=previous, first_observed_absent=stage, interval=separated)
                    )
            last = stage, present, stage_positions[stage]
        histories[identity] = dict(
            by_stage={stage: None if ids is None else identity in ids for stage, ids in coverage.items()},
            partially_visible_stages=[stage for stage, ids in partial.items() if identity in ids],
            losses=losses,
            recoveries=recoveries,
        )
    return dict(
        stages={
            stage: dict(
                covered=None if ids is None else len(ids),
                partial=None if ids is None else len(partial[stage]),
                planned=len(group_ids),
            )
            for stage, ids in coverage.items()
        },
        groups=histories,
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
