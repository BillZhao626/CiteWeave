"""Incomplete experiments and immutable receipts must not become success claims."""

import pytest

from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    ExecutionReceipt,
    Experiment,
    Hypothesis,
    PlannedExecution,
    Score,
    digest,
)
from citeweave.evaluation.foundation.reporting import ArtifactStore, ScoredExecution, aggregate, paired


def experiment():
    ref = ArtifactRef(id="original", version="1", sha256="a" * 64)
    return Experiment(
        id="e0-test",
        dataset=ref,
        gold=(ref,),
        rubric=ref,
        certificate_sha256="b" * 64,
        metric_plan=(ArtifactRef(id="necessary_evidence_recall", version="1", sha256="e" * 64),),
        hypothesis=Hypothesis(
            observation="Incomplete executions were omitted",
            observation_refs=("original-test",),
            prediction="The report retains both planned tasks",
            falsifier="Planned count is one",
            controls=("same public fixture",),
            primary_metrics=("necessary_evidence_recall",),
            hard_constraints=("no provider",),
            acceptance="both planned",
            failure="one missing",
            stop="no real calls",
        ),
        arms={"control": {"fixture": "original"}, "candidate": {"fixture": "original"}},
        planned=tuple(
            PlannedExecution(
                execution_id=f"{arm}-{i}",
                task_id=f"t{i}",
                family_id=f"f{i}",
                arm_id=arm,
                repeat=1,
                mode="single_turn",
            )
            for arm in ("control", "candidate")
            for i in (1, 2)
        ),
        execution_kind="CONTROLLED_PRODUCT",
        uncertainty="descriptive only",
    )


def receipt(exp, index=0, status="ACCEPTED"):
    values = exp.planned[index].model_dump()
    if status == "ACCEPTED":
        values.update(
            conversation_id="c", turn_id="t", run_id="r", acceptance_id="a", result_kind="documentary_answer"
        )
    return ExecutionReceipt(
        **values,
        experiment_id=exp.id,
        manifest_sha256=digest(exp),
        certificate_sha256=exp.certificate_sha256,
        status=status,
        execution_kind=exp.execution_kind,
        elapsed_ms=10,
    )


def scores(exp, row, value=1):
    return ScoredExecution(
        execution_id=row.execution_id,
        receipt_sha256=digest(row),
        rubric_sha256=exp.rubric.sha256,
        scores=(
            Score(
                metric_id="necessary_evidence_recall",
                revision="1",
                status="MEASURED",
                numerator=value,
                denominator=1,
                value=value,
                unit="ratio",
                method="RULE",
            ),
        ),
    )


def test_unfinished_execution_keeps_planned_denominator_and_unknown_is_not_success():
    exp = experiment()
    accepted, unknown = receipt(exp), receipt(exp, 1, "UNKNOWN")
    report = aggregate(exp, (accepted, unknown), (scores(exp, accepted),))
    arm = report.arms["control"]
    assert (arm.planned, arm.attempted, arm.accepted, arm.not_run) == (2, 2, 1, 0)
    metric = arm.metrics["necessary_evidence_recall@1"]
    assert (metric.planned, metric.measured, metric.missing) == (2, 1, 1)
    assert metric.known_unit_denominator == 1
    assert metric.denominator_missing_executions == 1
    assert arm.acceptance_rate.value == 0.5
    assert report.arms["candidate"].not_run == 2
    assert arm.cost_per_successful_task is None


@pytest.mark.parametrize("mutation", ["family_id", "manifest_sha256", "certificate_sha256", "arm_id"])
def test_receipt_identity_drift_cannot_enter_report(mutation):
    exp = experiment()
    row = receipt(exp).model_copy(update={mutation: "c" * 64})
    with pytest.raises(ValueError):
        aggregate(exp, (row,), ())


def test_score_receipt_drift_and_unknown_quality_rejected():
    exp = experiment()
    unknown = receipt(exp, status="UNKNOWN")
    with pytest.raises(ValueError, match="unaccepted_quality"):
        aggregate(exp, (unknown,), (scores(exp, unknown),))
    good = receipt(exp)
    with pytest.raises(ValueError, match="score_receipt"):
        aggregate(exp, (good,), (scores(exp, good).model_copy(update={"receipt_sha256": "d" * 64}),))


def test_pairing_retains_missing_arm_without_inventing_delta():
    exp = experiment()
    a, b = receipt(exp), receipt(exp, 2)
    pairs = paired(exp, (a, b), (scores(exp, a), scores(exp, b, 0)), "control", "candidate")
    assert len(pairs) == 2
    assert pairs[0].deltas["necessary_evidence_recall@1"] == -1
    assert pairs[1].status == "MISSING"
    assert not pairs[1].deltas


def test_append_only_store_rejects_duplicate_and_traversal(tmp_path):
    store = ArtifactStore(tmp_path)
    exp = experiment()
    path = store.write("experiment", exp.id, exp)
    assert path.read_bytes()
    with pytest.raises(FileExistsError):
        store.write("experiment", exp.id, exp)
    with pytest.raises(ValueError, match="unsafe_artifact"):
        store.write("experiment", "../escape", exp)


def test_family_macro_does_not_overweight_family_with_more_views():
    exp = experiment()
    first = exp.planned[0]
    second = exp.planned[1].model_copy(update={"family_id": first.family_id})
    third = first.model_copy(update={"execution_id": "control-3", "task_id": "t3", "family_id": "f3"})
    exp = exp.model_copy(update={"planned": (first, second, third), "arms": {"control": exp.arms["control"]}})
    rows = tuple(receipt(exp, i) for i in range(3))
    report = aggregate(exp, rows, tuple(scores(exp, row, int(i < 2)) for i, row in enumerate(rows)))
    metric = report.arms["control"].metrics["necessary_evidence_recall@1"]
    assert metric.observed_execution_mean == pytest.approx(2 / 3)
    assert metric.observed_family_mean == 0.5
    assert metric.measured_families == metric.planned_families == 2


def test_known_missing_score_denominator_is_preserved_separately_from_observed_rate():
    exp = experiment()
    accepted, unknown = receipt(exp), receipt(exp, 1, "UNKNOWN")
    missing = ScoredExecution(
        execution_id=unknown.execution_id,
        receipt_sha256=digest(unknown),
        rubric_sha256=exp.rubric.sha256,
        scores=(
            Score(
                metric_id="necessary_evidence_recall",
                revision="1",
                status="MISSING",
                denominator=2,
                unit="ratio",
                method="RULE",
                reason="no accepted evidence",
            ),
        ),
    )
    metric = (
        aggregate(exp, (accepted, unknown), (scores(exp, accepted), missing))
        .arms["control"]
        .metrics["necessary_evidence_recall@1"]
    )
    assert metric.known_unit_denominator == 3
    assert metric.denominator == 1
    assert metric.denominator_missing_executions == 0
    assert metric.observed_micro_value == 1
    assert not metric.complete
