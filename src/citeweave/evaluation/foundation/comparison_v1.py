"""Descriptive cross-experiment comparison. Full plans and incompatible standards remain."""

from collections import Counter, defaultdict
from statistics import mean
from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Dataset, PlannedExecution
from citeweave.evaluation.foundation.core import ScoreRevision
from citeweave.evaluation.foundation.e2_scoring import task_ref


class ExecutionView(Contract):
    planned: PlannedExecution
    receipt: ArtifactRef | None = None
    status: Literal[
        "NOT_RUN",
        "ACCEPTED",
        "FAILED",
        "UNKNOWN",
        "CANCELLED",
        "INTERRUPTED",
        "STALE",
        "ADMITTED",
        "UNAVAILABLE",
        "INVALID",
    ] = "NOT_RUN"
    score: ScoreRevision | None = None
    elapsed_ms: float | None = Field(default=None, ge=0)
    estimated_cny: float | None = Field(default=None, ge=0)
    failure_categories: tuple[str, ...] = ()

    @model_validator(mode="after")
    def binding(self):
        if self.status == "NOT_RUN" and self.receipt is not None:
            raise ValueError("not_run_view_has_receipt")
        if self.status != "NOT_RUN" and self.receipt is None:
            raise ValueError("attempted_view_needs_receipt")
        if self.score and self.score.execution != self.receipt:
            raise ValueError("comparison_score_execution_mismatch")
        if (
            self.score
            and self.status != "ACCEPTED"
            and any(
                s.status in {"MEASURED", "N/A"}
                for s in self.score.scores
                if s.metric_id not in {"runtime_accepted"}
            )
        ):
            raise ValueError("comparison_unaccepted_quality")
        return self


class ExperimentView(Contract):
    """Read projection of a frozen manifest; cannot authorize or run an experiment."""

    id: str
    manifest: ArtifactRef
    dataset: Dataset
    rows: tuple[ExecutionView, ...]
    execution_kind: str

    @model_validator(mode="after")
    def plan(self):
        tasks = {t.id: t for t in self.dataset.tasks}
        keys = [(r.planned.task_id, r.planned.repeat, r.planned.mode) for r in self.rows]
        receipts = [r.receipt.sha256 for r in self.rows if r.receipt is not None]
        if len(receipts) != len(set(receipts)):
            raise ValueError("comparison_reused_execution_receipt")
        if set(tasks) != {r.planned.task_id for r in self.rows}:
            raise ValueError("comparison_incomplete_dataset_plan")
        if len(set(keys)) != len(keys) or len({r.planned.execution_id for r in self.rows}) != len(self.rows):
            raise ValueError("comparison_duplicate_plan")
        for r in self.rows:
            t = tasks.get(r.planned.task_id)
            if t is None or t.family_id != r.planned.family_id or (r.score and r.score.task != task_ref(t)):
                raise ValueError("comparison_task_binding_mismatch")
        return self


def summary(view):
    view = ExperimentView.model_validate(view.model_dump(mode="json"))
    states = Counter(r.status for r in view.rows)
    strata: dict[str, Counter[str]] = defaultdict(Counter)
    failures: Counter[str] = Counter()
    tasks = {t.id: t for t in view.dataset.tasks}
    for r in view.rows:
        for tag in tasks[r.planned.task_id].dimensions:
            strata[tag][r.status] += 1
        failures.update(r.failure_categories)
    return dict(
        planned=len(view.rows),
        families=len({r.planned.family_id for r in view.rows}),
        statuses=dict(states),
        capability_strata={k: dict(v) for k, v in strata.items()},
        failures=dict(failures),
        latency_observed=sum(r.elapsed_ms is not None for r in view.rows),
        known_estimated_cny=sum(r.estimated_cny or 0 for r in view.rows),
        cost_missing_attempts=sum(r.status != "NOT_RUN" and r.estimated_cny is None for r in view.rows),
    )


def compare_experiments(baseline, candidate):
    baseline = ExperimentView.model_validate(baseline.model_dump(mode="json"))
    candidate = ExperimentView.model_validate(candidate.model_dump(mode="json"))

    def index(view):
        return {(r.planned.task_id, r.planned.repeat, r.planned.mode): r for r in view.rows}

    a, b = index(baseline), index(candidate)
    ta, tb = {t.id: t for t in baseline.dataset.tasks}, {t.id: t for t in candidate.dataset.tasks}
    rows, families, clusters, strata = [], defaultdict(list), defaultdict(list), defaultdict(list)
    sources_a = {s.id: s for s in baseline.dataset.sources}
    sources_b = {s.id: s for s in candidate.dataset.sources}
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key), b.get(key)
        reason, deltas = "missing_execution_or_score", {}
        compatible = False
        task = ta.get(key[0]) or tb[key[0]]
        if x and y and ta[key[0]] != tb[key[0]]:
            reason = "task_bytes_changed"
        elif x and y and any(sources_a.get(i) != sources_b.get(i) for i in task.source_ids):
            reason = "source_version_changed"
        elif baseline.execution_kind != candidate.execution_kind:
            reason = "execution_kind_changed"
        elif x and y and x.score and y.score:
            sx, sy = x.score, y.score
            if sx.gold != sy.gold or sx.rubric != sy.rubric or sx.metrics != sy.metrics:
                reason = "gold_rubric_or_metric_changed_regrade_both_to_same_version"
            elif x.status != "ACCEPTED" or y.status != "ACCEPTED":
                reason = "unaccepted_execution"
            else:
                compatible = True
                reason = "compatible_descriptive_pairs"
                left = {s.metric_id: s for s in sx.scores}
                for s in sy.scores:
                    p = left.get(s.metric_id)
                    if p and p.status == s.status == "MEASURED" and p.unit == s.unit:
                        deltas[s.metric_id] = s.value - p.value
        item = dict(
            task_id=key[0],
            family_id=task.family_id,
            repeat=key[1],
            mode=key[2],
            baseline_status=x.status if x else "NOT_PLANNED",
            candidate_status=y.status if y else "NOT_PLANNED",
            compatible=compatible,
            reason=reason,
            deltas=deltas,
            pair_kind="SAME_EXECUTION_REGRADING"
            if x
            and y
            and x.receipt is not None
            and y.receipt is not None
            and x.receipt.sha256 == y.receipt.sha256
            else "INDEPENDENT_EXECUTIONS"
            if x and y and x.receipt is not None and y.receipt is not None
            else "UNEXECUTED_OR_UNPAIRED",
            latency_delta_ms=y.elapsed_ms - x.elapsed_ms
            if x and y and x.elapsed_ms is not None and y.elapsed_ms is not None
            else None,
            estimated_cny_delta=y.estimated_cny - x.estimated_cny
            if x and y and x.estimated_cny is not None and y.estimated_cny is not None
            else None,
        )
        rows.append(item)
        families[task.family_id].append(item)
        # Conservative graph clusters: all intersecting source/correlation memberships connect.
        for cluster in (*task.source_groups, *task.correlation_keys):
            clusters[cluster].append(item)
        for tag in task.dimensions:
            strata[tag].append(item)

    def grouped(groups):
        return {
            k: dict(
                planned=len(v),
                compatible=sum(r["compatible"] for r in v),
                metric_mean_delta={
                    m: mean(r["deltas"][m] for r in v if m in r["deltas"])
                    for m in sorted({m for r in v for m in r["deltas"]})
                },
            )
            for k, v in sorted(groups.items())
        }

    # Connected components are counts, no population CI from correlated tiny samples.
    components: list[set[str]] = []
    for task in {r["task_id"]: ta.get(r["task_id"]) or tb[r["task_id"]] for r in rows}.values():
        membership = set(task.source_groups + task.correlation_keys)
        overlap = [c for c in components if c & membership]
        for c in overlap:
            membership |= c
            components.remove(c)
        components.append(membership)
    return dict(
        revision="evaluation-comparison-v1",
        baseline=baseline.manifest.model_dump(mode="json"),
        candidate=candidate.manifest.model_dump(mode="json"),
        baseline_plan=summary(baseline),
        candidate_plan=summary(candidate),
        common_tasks=len(a.keys() & b.keys()),
        independent_execution_pairs=sum(
            r["compatible"] and r["pair_kind"] == "INDEPENDENT_EXECUTIONS" for r in rows
        ),
        same_execution_regrading_pairs=sum(r["pair_kind"] == "SAME_EXECUTION_REGRADING" for r in rows),
        union_planned=len(rows),
        rows=rows,
        family_level=grouped(families),
        cluster_memberships=grouped(clusters),
        capability_strata=grouped(strata),
        connected_components=len(components),
        confidence_interval=None,
        inference="DESCRIPTIVE_ONLY_SMALL_CORRELATED_SAMPLE; no winner or population accuracy",
        certification="NOT_CERTIFIED",
    )
