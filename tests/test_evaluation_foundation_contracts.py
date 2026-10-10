"""Negative contracts: missing facts, leakage and changed plans never become success."""

import pytest
from pydantic import ValidationError

from citeweave.evaluation.foundation.contracts import Dataset, ExecutionReceipt, Gold, Score, Task
from citeweave.evaluation.foundation.governance import check_leakage, require_use


def task(identity="t1", **changes):
    return Task(
        id=identity,
        family_id="f1",
        split="Development",
        question="Original synthetic question",
        source_ids=("s1",),
        source_groups=("document-family:s1",),
        correlation_keys=("adjacent-clause:s1:1",),
        **changes,
    )


def dataset(**changes):
    values = dict(
        id="original-e0",
        version="1",
        exposure="PUBLIC",
        license="MIT-original",
        provenance="Original synthetic candidate; no human Gold",
        tasks=(task(),),
    )
    return Dataset(**(values | changes))


def test_uncertain_or_missing_score_cannot_carry_a_numeric_pass():
    for status in ("MISSING", "UNCERTAIN", "INVALID", "N/A"):
        with pytest.raises(ValidationError):
            Score(metric_id="support", revision="1", status=status, value=1, unit="ratio", method="JUDGE")
    assert (
        Score(metric_id="support", revision="1", status="MISSING", unit="ratio", method="JUDGE").value is None
    )


def test_zero_denominator_is_not_one_and_nonfinite_values_rejected():
    for value in (1, float("nan"), float("inf")):
        with pytest.raises(ValidationError):
            Score(
                metric_id="recall",
                revision="1",
                status="MEASURED",
                value=value,
                numerator=0,
                denominator=0,
                unit="ratio",
                method="RULE",
            )


def test_public_dataset_cannot_be_promoted_to_unseen_by_changing_split():
    data = dataset().model_copy(
        update={"tasks": (task().model_copy(update={"split": "SealedConfirmation"}),)}
    )
    with pytest.raises(ValueError, match="exposed_confirmation"):
        require_use(data, "SealedConfirmation")


def test_shared_source_and_adjacent_variants_leak_across_confirmation():
    left = dataset()
    right = dataset().model_copy(
        update={
            "id": "sealed",
            "exposure": "OWNER_SEALED",
            "tasks": (task("t2").model_copy(update={"split": "SealedConfirmation", "family_id": "f2"}),),
        }
    )
    leaks = check_leakage((left, right))
    assert {x.kind for x in leaks} >= {"source_group", "correlation_key"}
    assert all(x.blocks_independence for x in leaks)


def test_variant_family_and_duplicate_task_ids_are_validated():
    with pytest.raises(ValidationError):
        dataset(tasks=(task(), task()))


def test_provisional_gold_cannot_claim_human_review_without_receipt():
    with pytest.raises(ValidationError):
        Gold(id="g1", version="1", task_id="t1", status="HUMAN_REVIEWED", required_aspects=("a1",))
    gold = Gold(id="g1", version="1", task_id="t1", status="PROVISIONAL", required_aspects=("a1",))
    assert gold.review_receipt is None


def test_failed_execution_cannot_attach_acceptance_or_quality_success():
    with pytest.raises(ValidationError):
        ExecutionReceipt(
            execution_id="x",
            experiment_id="e",
            task_id="t",
            family_id="f",
            arm_id="a",
            repeat=1,
            mode="fixed_prefix",
            manifest_sha256="0" * 64,
            certificate_sha256="1" * 64,
            status="UNKNOWN",
            execution_kind="CONTROLLED_PRODUCT",
            acceptance_id="invented",
        )


def test_agent_task_cannot_be_disguised_as_existing_rag_task():
    with pytest.raises(ValueError, match="agent_runtime_unavailable"):
        require_use(
            dataset().model_copy(update={"tasks": (task(kind="AGENT"),)}), "Development", executable=True
        )
