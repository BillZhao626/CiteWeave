"""Independent negative review: correlation and missing observations stay visible."""

import pytest
from test_evaluation_foundation_reporting import experiment, receipt

from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Dataset,
    Score,
    Source,
    Task,
    digest,
)
from citeweave.evaluation.foundation.governance import (
    OpeningApproval,
    check_leakage,
    require_use,
)
from citeweave.evaluation.foundation.reporting import ArtifactStore, ScoredExecution, aggregate, paired


def original_source(identity, *, family="shared-document-lineage"):
    return Source(
        id=identity,
        family=family,
        version="1",
        sha256="c" * 64,
        license="MIT-original",
        domain="original synthetic engineering",
        structure="prose",
        provenance="Original independent review fixture",
    )


def original_task(identity, source_id, split, *, group):
    return Task(
        id=identity,
        family_id="task-family:" + identity,
        split=split,
        question="Original synthetic review question",
        source_ids=(source_id,),
        source_groups=(group,),
        correlation_keys=("question:" + identity,),
    )


def original_dataset(identity, tasks, sources=(), *, exposure="PUBLIC"):
    return Dataset(
        id=identity,
        version="1",
        exposure=exposure,
        license="MIT-original",
        provenance="Original independent review fixture; no execution authority",
        tasks=tasks,
        sources=sources,
    )


def test_source_byte_identity_cannot_be_hidden_by_renaming_declared_groups():
    left = original_dataset(
        "visible",
        (original_task("visible-task", "left", "Development", group="renamed-left"),),
        (original_source("left"),),
    )
    right = original_dataset(
        "sealed",
        (original_task("sealed-task", "right", "SealedConfirmation", group="renamed-right"),),
        (original_source("right"),),
        exposure="OWNER_SEALED",
    )
    assert any(finding.blocks_independence for finding in check_leakage((left, right)))


def test_matching_opening_metadata_does_not_clear_internal_sealed_split_leak():
    data = original_dataset(
        "owner-candidate",
        (
            original_task("development-view", "source", "Development", group="same-source"),
            original_task("confirmation-view", "source", "SealedConfirmation", group="same-source"),
        ),
        (original_source("source"),),
        exposure="OWNER_SEALED",
    )
    approval = OpeningApproval(
        id="owner-record-identifier",
        dataset=ArtifactRef(id=data.id, version=data.version, sha256=digest(data)),
        candidate_sha256="d" * 64,
        owner_record=ArtifactRef(id="review", version="1", sha256="e" * 64),
        decision="APPROVE_OPEN",
    )
    with pytest.raises(ValueError):
        require_use(data, "SealedConfirmation", approval=approval, candidate_sha256="d" * 64)


def test_executable_use_requires_source_inventory_for_declared_task_scope():
    with pytest.raises(ValueError):
        data = original_dataset(
            "missing-source",
            (original_task("task", "absent-source", "Development", group="source-family"),),
        )
        require_use(data, "Development", executable=True)


def test_unknown_execution_cannot_launder_missing_quality_as_not_applicable():
    exp = experiment()
    unknown = receipt(exp, status="UNKNOWN")
    labels = ScoredExecution(
        execution_id=unknown.execution_id,
        receipt_sha256=digest(unknown),
        rubric_sha256=exp.rubric.sha256,
        scores=(
            Score(
                metric_id="necessary_evidence_recall",
                revision="1",
                status="N/A",
                unit="ratio",
                method="RULE",
            ),
        ),
    )
    with pytest.raises(ValueError):
        aggregate(exp, (unknown,), (labels,))


def test_paired_ratio_does_not_drop_valid_outputs_with_different_claim_counts():
    original = experiment()
    data = original.model_dump(mode="json")
    data["metric_plan"][0]["id"] = "claim_semantic_support"
    data["hypothesis"]["primary_metrics"] = ["claim_semantic_support"]
    exp = type(original).model_validate(data)
    left, right = receipt(exp), receipt(exp, 2)
    labels = tuple(
        ScoredExecution(
            execution_id=row.execution_id,
            receipt_sha256=digest(row),
            rubric_sha256=exp.rubric.sha256,
            scores=(
                Score(
                    metric_id="claim_semantic_support",
                    revision="1",
                    status="MEASURED",
                    numerator=1,
                    denominator=denominator,
                    value=1 / denominator,
                    unit="ratio",
                    method="RULE",
                ),
            ),
        )
        for row, denominator in ((left, 1), (right, 2))
    )
    result = paired(exp, (left, right), labels, "control", "candidate")
    assert result[0].status == "PAIRED"
    assert result[0].deltas["claim_semantic_support@1"] == -0.5
    assert result[0].denominators["claim_semantic_support@1"] == (1, 2)


def test_named_primary_metric_has_one_frozen_revision():
    exp = experiment()
    changed = exp.model_dump(mode="json")
    changed["metric_plan"].append(
        ArtifactRef(id="necessary_evidence_recall", version="2", sha256="f" * 64).model_dump(mode="json")
    )
    with pytest.raises(ValueError):
        type(exp).model_validate(changed)


def test_invalid_artifact_serialization_cannot_poison_exclusive_receipt_path(tmp_path):
    store = ArtifactStore(tmp_path)
    with pytest.raises(ValueError):
        store.write("receipt", "original", {"invalid": float("nan")})
    assert not (tmp_path / "receipt-original.json").exists()
    assert store.write("receipt", "original", {"valid": "original synthetic value"}).exists()
