"""Append-only file receipts and descriptive reports with frozen planned membership."""

import re
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

from pydantic import Field

from citeweave.evaluation.foundation.contracts import (
    Contract,
    ExecutionReceipt,
    Experiment,
    Score,
    canonical,
    digest,
)


class ScoredExecution(Contract):
    revision: str = "evaluation-scored-execution-v1"
    execution_id: str
    receipt_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    rubric_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    scores: tuple[Score, ...]


class MetricAggregate(Contract):
    planned: int
    measured: int
    missing: int
    uncertain: int
    invalid: int
    not_applicable: int
    numerator: float | None = None
    denominator: int | None = None
    known_unit_denominator: int
    denominator_missing_executions: int
    observed_micro_value: float | None = None
    observed_execution_mean: float | None = None
    observed_family_mean: float | None = None
    measured_families: int
    planned_families: int
    # Complete-case descriptive value never represents all planned executions.
    complete: bool


class ArmReport(Contract):
    planned: int
    attempted: int
    accepted: int
    not_run: int
    status_counts: dict[str, int]
    acceptance_rate: Score
    metrics: dict[str, MetricAggregate]
    accepted_latency_n: int
    accepted_latency_median_ms: float | None
    all_attempt_latency_n: int
    all_attempt_latency_median_ms: float | None
    latency_missing: int
    timeout_censored: int
    known_estimated_cost: Decimal | None
    cost_missing: int
    currency: str | None
    cost_per_successful_task: Decimal | None = None


class Report(Contract):
    revision: str = "evaluation-report-v1"
    experiment_id: str
    manifest_sha256: str
    certificate_sha256: str
    execution_kind: str
    arms: dict[str, ArmReport]
    interpretation: str = "Descriptive; Acceptance is durable completion, not semantic task success."


class Pair(Contract):
    task_id: str
    family_id: str
    repeat: int
    mode: str
    left_execution_id: str | None
    right_execution_id: str | None
    status: str
    deltas: dict[str, float] = {}
    denominators: dict[str, tuple[int | None, int | None]] = {}


def validate_records(experiment, receipts, scored):
    exp = Experiment.model_validate(experiment.model_dump(mode="json"))
    rows = [ExecutionReceipt.model_validate(r.model_dump(mode="json")) for r in receipts]
    labels = [ScoredExecution.model_validate(s.model_dump(mode="json")) for s in scored]
    plan = {p.execution_id: p for p in exp.planned}
    by_id, scores = {}, {}
    metrics = {(m.id, m.version) for m in exp.metric_plan}
    for row in rows:
        if row.execution_id in by_id:
            raise ValueError("duplicate_receipt")
        expected = plan.get(row.execution_id)
        if expected is None or any(getattr(row, k) != v for k, v in expected.model_dump().items()):
            raise ValueError("receipt_membership_mismatch")
        if (
            row.experiment_id != exp.id
            or row.manifest_sha256 != digest(exp)
            or row.certificate_sha256 != exp.certificate_sha256
            or row.execution_kind != exp.execution_kind
        ):
            raise ValueError("receipt_identity_mismatch")
        by_id[row.execution_id] = row
    for label in labels:
        row = by_id.get(label.execution_id)
        if row is None or label.receipt_sha256 != digest(row) or label.rubric_sha256 != exp.rubric.sha256:
            raise ValueError("score_receipt_or_rubric_mismatch")
        if label.execution_id in scores:
            raise ValueError("duplicate_scored_execution")
        items = {}
        for score in label.scores:
            key = (score.metric_id, score.revision)
            if key not in metrics or key in items:
                raise ValueError("score_unplanned_or_duplicate")
            if row.status != "ACCEPTED" and score.status in {"MEASURED", "N/A"}:
                raise ValueError("unaccepted_quality")
            items[key] = score
        scores[label.execution_id] = items
    return exp, by_id, scores


def aggregate(experiment, receipts, scored, *, task_ids=None):
    exp, by_id, labels = validate_records(experiment, receipts, scored)
    # Validate original receipt identities before slicing. Never rewrite the
    # experiment/receipt hashes to manufacture a smaller denominator.
    if task_ids is not None:
        task_ids = set(task_ids)
        if not task_ids or not task_ids <= {p.task_id for p in exp.planned}:
            raise ValueError("report_slice_unknown_or_empty_tasks")
    arms = {}
    for arm in exp.arms:
        plan = [p for p in exp.planned if p.arm_id == arm and (task_ids is None or p.task_id in task_ids)]
        if not plan and task_ids is not None:
            continue
        if not plan:
            raise ValueError("arm_has_no_planned_execution")
        rows = [by_id[p.execution_id] for p in plan if p.execution_id in by_id]
        states = Counter(by_id[p.execution_id].status if p.execution_id in by_id else "NOT_RUN" for p in plan)
        attempted = [r for r in rows if r.status != "NOT_RUN"]
        accepted = [r for r in rows if r.status == "ACCEPTED"]
        metrics = {}
        for metric in exp.metric_plan:
            key = metric.id, metric.version
            values = [labels.get(p.execution_id, {}).get(key) for p in plan]
            count = Counter(v.status if v else "MISSING" for v in values)
            measured = [v for v in values if v and v.status == "MEASURED"]
            ratios = [v for v in measured if v.unit == "ratio"]
            if measured and len({v.unit for v in measured}) != 1:
                raise ValueError("score_unit_mismatch")
            numerator = sum(v.numerator for v in ratios) if ratios else None
            denominator = sum(v.denominator for v in ratios) if ratios else None
            family_values = {}
            for execution, score in zip(plan, values, strict=True):
                if score and score.status == "MEASURED":
                    family_values.setdefault(execution.family_id, []).append(score.value)
            metrics["@".join(key)] = MetricAggregate(
                planned=len(plan),
                measured=count["MEASURED"],
                missing=count["MISSING"],
                uncertain=count["UNCERTAIN"],
                invalid=count["INVALID"],
                not_applicable=count["N/A"],
                numerator=numerator,
                denominator=denominator,
                known_unit_denominator=sum(v.denominator for v in values if v and v.denominator is not None),
                denominator_missing_executions=sum(v is None or v.denominator is None for v in values),
                observed_micro_value=numerator / denominator if denominator else None,
                observed_execution_mean=mean(v.value for v in measured) if measured else None,
                observed_family_mean=mean(mean(v) for v in family_values.values()) if family_values else None,
                measured_families=len(family_values),
                planned_families=len({p.family_id for p in plan}),
                complete=count["MEASURED"] + count["N/A"] == len(plan),
            )
        currencies = {r.currency for r in attempted if r.estimated_cost is not None}
        if len(currencies) > 1:
            raise ValueError("cost_currency_mismatch")
        costs = [r.estimated_cost for r in attempted if r.estimated_cost is not None]
        all_times = [r.elapsed_ms for r in attempted if r.elapsed_ms is not None]
        accepted_times = [r.elapsed_ms for r in accepted if r.elapsed_ms is not None]
        arms[arm] = ArmReport(
            planned=len(plan),
            attempted=len(attempted),
            accepted=len(accepted),
            not_run=states["NOT_RUN"],
            status_counts=dict(states),
            acceptance_rate=Score(
                metric_id="durable_acceptance_rate",
                revision="1",
                status="MEASURED",
                numerator=len(accepted),
                denominator=len(plan),
                value=len(accepted) / len(plan),
                unit="ratio",
                method="RULE",
            ),
            metrics=metrics,
            accepted_latency_n=len(accepted_times),
            accepted_latency_median_ms=median(accepted_times) if accepted_times else None,
            all_attempt_latency_n=len(all_times),
            all_attempt_latency_median_ms=median(all_times) if all_times else None,
            latency_missing=len(attempted) - len(all_times),
            timeout_censored=sum(r.timeout_censored for r in attempted),
            known_estimated_cost=sum(costs, Decimal(0)) if costs else None,
            cost_missing=len(attempted) - len(costs),
            currency=next(iter(currencies), None),
        )
    return Report(
        experiment_id=exp.id,
        manifest_sha256=digest(exp),
        certificate_sha256=exp.certificate_sha256,
        execution_kind=exp.execution_kind,
        arms=arms,
    )


def paired(experiment, receipts, scored, left_arm, right_arm):
    exp, rows, labels = validate_records(experiment, receipts, scored)
    if left_arm == right_arm or not {left_arm, right_arm} <= set(exp.arms):
        raise ValueError("invalid_pair_arms")
    groups = {}
    for p in exp.planned:
        if p.arm_id in (left_arm, right_arm):
            groups.setdefault((p.task_id, p.family_id, p.repeat, p.mode), {})[p.arm_id] = p
    output = []
    for key, plans in sorted(groups.items()):
        a, b = plans.get(left_arm), plans.get(right_arm)
        ar, br = rows.get(a.execution_id) if a else None, rows.get(b.execution_id) if b else None
        deltas = {}
        denominators = {}
        if ar and br and ar.status == br.status == "ACCEPTED":
            for metric in exp.metric_plan:
                mk = metric.id, metric.version
                av, bv = labels.get(a.execution_id, {}).get(mk), labels.get(b.execution_id, {}).get(mk)
                if av and bv and av.status == bv.status == "MEASURED" and av.unit == bv.unit:
                    deltas["@".join(mk)] = bv.value - av.value
                    denominators["@".join(mk)] = (av.denominator, bv.denominator)
        output.append(
            Pair(
                task_id=key[0],
                family_id=key[1],
                repeat=key[2],
                mode=key[3],
                left_execution_id=a.execution_id if a else None,
                right_execution_id=b.execution_id if b else None,
                status="PAIRED" if len(deltas) == len(exp.metric_plan) else "MISSING",
                deltas=deltas,
                denominators=denominators,
            )
        )
    return tuple(output)


class ArtifactStore:
    """An explicit local directory; exclusive create never modifies existing history."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, kind, identity, value):
        if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", x) for x in (kind, identity)):
            raise ValueError("unsafe_artifact_name")
        path = self.root / f"{kind}-{identity}.json"
        if path.is_symlink() or path.resolve().parent != self.root:
            raise ValueError("unsafe_artifact_path")
        payload = canonical(value)
        with path.open("xb") as file:
            file.write(payload)
        return path
