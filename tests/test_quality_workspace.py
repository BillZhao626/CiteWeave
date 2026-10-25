"""Original synthetic controls for quality archive identity, scope and truthful comparison."""

import hashlib
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from citeweave.api import create_app
from citeweave.evaluation.foundation.contracts import ArtifactRef, canonical, digest
from citeweave.evaluation.foundation.quality_workspace import (
    QualityBatchView,
    QualityClaimSupport,
    QualityEvidenceView,
    QualityTaskDetail,
    QualityTaskIndex,
    QualityTraceView,
    QualityWorkspaceView,
    compare_quality_batches,
    read_quality_detail,
)
from citeweave.evaluation.foundation.workspace import CalibrationView, WorkspaceSnapshot


def ref(identity="synthetic", sha256=None):
    return ArtifactRef(id=identity, version="1", sha256=sha256 or digest(identity))


def detail():
    quote = "Original licensed fixture quotation."
    payload = '{"synthetic":true,"stage":"generation"}'
    return QualityTaskDetail(
        id="task-one",
        batch_id="quality-fixture",
        case_id="case-one",
        question="Original synthetic question?",
        actual_answer="Original synthetic answer.",
        aspects=(),
        evidence=(
            QualityEvidenceView(
                label="E1",
                evidence_id="evidence-one",
                document_version_id="immutable-version-one",
                block_id="block-one",
                start=0,
                end=len(quote),
                quote=quote,
                sha256=hashlib.sha256(quote.encode()).hexdigest(),
            ),
        ),
        trace=(
            QualityTraceView(
                stage="generation", payload_json=payload, sha256=hashlib.sha256(payload.encode()).hexdigest()
            ),
        ),
        reason="Synthetic identity control, no model output.",
    )


def batch(**updates):
    d = detail()
    values = dict(
        id=d.batch_id,
        scope="FULL_COHORT",
        assessment=ref(),
        score_version="frozen-synthetic-v1",
        model_identity="synthetic-no-provider",
        configuration_identity="synthetic-config",
        gold_identity="synthetic-gold",
        dataset_identity="synthetic-dataset",
        planned=1,
        task_counts={"PASS": 1},
        aspect_counts={"PASS": 3},
        aspect_denominator=3,
        legal_terminals=1,
        final_answers=1,
        missing_assessments=0,
        claim_support=QualityClaimSupport(scope="NOT_MEASURED"),
        tasks=(
            QualityTaskIndex(
                id=d.id,
                case_id=d.case_id,
                verdict="PASS",
                runtime_status="ACCEPTED",
                legal_terminal=True,
                detail=ref("detail", hashlib.sha256(canonical(d)).hexdigest()),
            ),
        ),
    )
    return QualityBatchView(**{**values, **updates})


def write_projection(path, workspace, b=None):
    b = b or batch()
    snapshot = WorkspaceSnapshot(
        workspace_id=workspace,
        id="synthetic-quality-projection",
        version="1",
        dataset=ref(),
        experiment=ref(),
        real_planned=0,
        real_families=0,
        real_statuses={},
        scientific_status="PROVISIONAL_DIAGNOSTICS_ONLY",
        tasks=(),
        comparisons=(),
        calibration=CalibrationView(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            status="NOT_MEASURED",
            protocol=ref(),
            blind_queue=(),
        ),
        quality=QualityWorkspaceView(batches=(b,)),
    )
    (path / "workspace.json").write_bytes(canonical(snapshot))
    target = path / "quality" / b.id / "task-one.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(canonical(detail()))
    return target


def test_quality_detail_requires_auth_allowlist_scope_and_exact_bytes(tmp_path):
    workspace = uuid4()
    target = write_projection(tmp_path, workspace)
    app = create_app("synthetic-quality-token-not-secret", workspace, evaluation_root=tmp_path)
    client = TestClient(app)
    route = "/v1/evaluation-workspace/quality-batches/quality-fixture/tasks/task-one"
    headers = {"Authorization": "Bearer synthetic-quality-token-not-secret"}
    assert client.get(route).status_code == 401
    response = client.get(route, headers=headers)
    assert response.status_code == 200
    assert response.json()["actual_answer"] == detail().actual_answer
    assert client.get(route + "?path=../../unlisted.json", headers=headers).json() == response.json()
    assert client.get(route.replace("task-one", "unlisted"), headers=headers).status_code == 404
    with pytest.raises(ValueError, match="scope_mismatch"):
        read_quality_detail(tmp_path, uuid4(), "quality-fixture", "task-one")
    target.write_bytes(target.read_bytes() + b" ")
    invalid = client.get(route, headers=headers)
    assert invalid.status_code == 503
    assert invalid.json()["error"]["code"] == "evaluation_quality_identity_mismatch"
    assert "Original synthetic answer" not in invalid.text


def test_quality_detail_checks_internal_identity_even_when_file_hash_matches(tmp_path):
    changed = detail().model_copy(update={"case_id": "different-case"})
    raw = canonical(changed)
    t = batch().tasks[0].model_copy(update={"detail": ref("detail", hashlib.sha256(raw).hexdigest())})
    workspace = uuid4()
    target = write_projection(tmp_path, workspace, batch(tasks=(t,)))
    target.write_bytes(raw)
    with pytest.raises(ValueError, match="identity_mismatch"):
        read_quality_detail(tmp_path, workspace, "quality-fixture", "task-one")


def test_quality_detail_rejects_symlinked_directory(tmp_path):
    workspace = uuid4()
    target = write_projection(tmp_path, workspace)
    real = tmp_path / "actual-fixture-directory"
    target.parent.rename(real)
    try:
        target.parent.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not permit an unprivileged directory symlink")
    with pytest.raises(ValueError, match="unsafe_path"):
        read_quality_detail(tmp_path, workspace, "quality-fixture", "task-one")


def test_quote_and_trace_hashes_cannot_claim_different_actual_material():
    e = detail().evidence[0].model_dump()
    with pytest.raises(ValueError, match="quote_hash_mismatch"):
        QualityEvidenceView(**{**e, "quote": "Changed quotation."})
    t = detail().trace[0].model_dump()
    with pytest.raises(ValueError, match="trace_hash_mismatch"):
        QualityTraceView(**{**t, "payload_json": "{}"})


def test_batch_keeps_missing_denominators_and_partial_instances_separate():
    missing = (
        batch()
        .tasks[0]
        .model_copy(update={"verdict": "NOT_ASSESSED", "legal_terminal": False, "runtime_status": "NOT_RUN"})
    )
    b = batch(
        tasks=(missing,),
        task_counts={"NOT_ASSESSED": 1},
        legal_terminals=0,
        final_answers=0,
        missing_assessments=1,
        aspect_counts={"MISSING": 3},
    )
    assert b.planned == 1 and b.aspect_denominator == 3
    with pytest.raises(ValueError, match="task_count_mismatch"):
        batch(task_counts={"FAIL": 1})
    with pytest.raises(ValueError, match="aspect_denominator_mismatch"):
        batch(aspect_counts={"PASS": 2})
    partial = batch(scope="PARTIAL_EXPERIMENT", id="partial-fixture")
    compared = compare_quality_batches(batch(), partial)
    assert not compared.comparable and compared.task_pass_delta is None
    assert compared.decision == "NOT_ELIGIBLE"


def test_more_task_passes_cannot_hide_aspect_and_legal_terminal_regression():
    baseline_task = batch().tasks[0].model_copy(update={"verdict": "PARTIAL"})
    baseline = batch(tasks=(baseline_task,), task_counts={"PARTIAL": 1})
    candidate = batch(id="candidate", aspect_counts={"PASS": 2, "FAIL": 1})
    result = compare_quality_batches(baseline, candidate)
    assert result.task_pass_delta == 1 and result.aspect_pass_delta == -1
    assert result.decision == "REJECTED"
    assert "necessary_aspect_pass_regressed" in result.reasons
    assert result.new_pass == ("case-one",)
    lost_terminal = candidate.tasks[0].model_copy(
        update={"legal_terminal": False, "runtime_status": "UNKNOWN"}
    )
    result = compare_quality_batches(
        baseline, batch(id="candidate", tasks=(lost_terminal,), legal_terminals=0, final_answers=0)
    )
    assert result.decision == "REJECTED" and result.legal_terminal_delta == -1


@pytest.mark.parametrize("field", ("score_version", "model_identity", "gold_identity", "dataset_identity"))
def test_missing_or_changed_standards_cannot_create_comparable_scores(field):
    comparison = compare_quality_batches(batch(), batch(id="candidate", **{field: None}))
    assert not comparison.comparable and comparison.task_pass_delta is None
    assert comparison.new_pass == ()


def test_changed_configuration_is_descriptive_and_comparison_must_be_reproducible():
    baseline, candidate = batch(), batch(id="candidate", configuration_identity="other-config")
    result = compare_quality_batches(baseline, candidate)
    assert result.comparable and not result.causal_comparable
    QualityWorkspaceView(batches=(baseline, candidate), comparisons=(result,))
    with pytest.raises(ValueError, match="not_reproducible"):
        QualityWorkspaceView(
            batches=(baseline, candidate),
            comparisons=(result.model_copy(update={"decision": "REVIEW_REQUIRED"}),),
        )


def test_explicit_partial_pairs_count_repeated_case_instances_without_promoting():
    first = batch().tasks[0]
    old = (
        first.model_copy(update={"id": "old-a"}),
        first.model_copy(update={"id": "old-b", "verdict": "FAIL"}),
    )
    new = (
        first.model_copy(update={"id": "new-a", "verdict": "FAIL"}),
        first.model_copy(update={"id": "new-b"}),
    )
    baseline = batch(
        id="before",
        scope="PARTIAL_EXPERIMENT",
        planned=2,
        tasks=old,
        task_counts={"PASS": 1, "FAIL": 1},
        legal_terminals=2,
        final_answers=2,
    )
    candidate = batch(
        id="after",
        scope="PARTIAL_EXPERIMENT",
        planned=2,
        tasks=new,
        task_counts={"PASS": 1, "FAIL": 1},
        legal_terminals=2,
        final_answers=2,
    )
    pairs = [
        dict(baseline_task_id="old-a", candidate_task_id="new-a"),
        dict(baseline_task_id="old-b", candidate_task_id="new-b"),
    ]
    result = compare_quality_batches(baseline, candidate, matched_tasks=pairs)
    assert result.comparison_kind == "DESCRIPTIVE_MATCHED_PARTIAL"
    assert not result.comparable and not result.causal_comparable
    assert result.task_pass_delta == 0 and result.new_pass == result.lost_pass == ("case-one",)
    assert result.decision == "NOT_ELIGIBLE" and len(result.matched_tasks) == 2
    QualityWorkspaceView(batches=(baseline, candidate), comparisons=(result,))
    for invalid in (
        pairs[:1],
        [pairs[0], pairs[0]],
        [pairs[0], dict(baseline_task_id="old-b", candidate_task_id="unknown")],
    ):
        with pytest.raises(ValueError, match="partial_pair_identity_mismatch"):
            compare_quality_batches(baseline, candidate, matched_tasks=invalid)
    with pytest.raises(ValueError, match="not_reproducible"):
        QualityWorkspaceView(
            batches=(baseline, candidate),
            comparisons=(result.model_copy(update={"decision": "REVIEW_REQUIRED"}),),
        )


@pytest.mark.parametrize("field", ("score_version", "model_identity", "gold_identity", "dataset_identity"))
def test_explicit_partial_pairs_still_require_identical_assessment_identities(field):
    baseline = batch(scope="PARTIAL_EXPERIMENT")
    candidate = batch(id="candidate", scope="PARTIAL_EXPERIMENT", **{field: "different"})
    result = compare_quality_batches(
        baseline, candidate, matched_tasks=[dict(baseline_task_id="task-one", candidate_task_id="task-one")]
    )
    assert result.task_pass_delta is None and not result.new_pass
    assert not result.comparable and result.decision == "NOT_ELIGIBLE"


def test_explicit_partial_pairs_cannot_match_different_questions_or_full_cohorts():
    baseline = batch(scope="PARTIAL_EXPERIMENT")
    candidate = batch(
        id="candidate",
        scope="PARTIAL_EXPERIMENT",
        tasks=(batch().tasks[0].model_copy(update={"case_id": "different-question"}),),
    )
    pair = [dict(baseline_task_id="task-one", candidate_task_id="task-one")]
    with pytest.raises(ValueError, match="partial_pair_identity_mismatch"):
        compare_quality_batches(baseline, candidate, matched_tasks=pair)
    with pytest.raises(ValueError, match="partial_pair_identity_mismatch"):
        compare_quality_batches(batch(), batch(id="candidate"), matched_tasks=pair)
