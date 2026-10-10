"""E1-B diagnostics retain provisional/unknown status and parallel branch semantics."""

import pytest
from test_evaluation_e1a_components import observed

from citeweave.evaluation.foundation.contracts import ArtifactRef
from citeweave.evaluation.foundation.e1b_reporting import diagnostic_stage_report
from citeweave.evaluation.foundation.judge_preparation import CalibrationPair, calibration_statistics
from citeweave.evaluation.foundation.metrics import ReviewLabel, ReviewMetricInput, reviewed_metric
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup


def test_three_independent_aspects_have_generic_completeness_denominator():
    payload = ReviewMetricInput(
        planned_item_ids=("essential", "service", "deployment"),
        labels=tuple(
            ReviewLabel(item_id=i, verdict=v, reference="synthetic-review")
            for i, v in zip(("essential", "service", "deployment"), ("PASS", "FAIL", "PASS"))
        ),
        method="HUMAN",
        rubric_id="test",
        rubric_revision="1",
    )
    score = reviewed_metric("answer_completeness", payload)
    assert (score.numerator, score.denominator, score.value) == (2, 3, 2 / 3)
    assert (
        reviewed_metric(
            "answer_completeness", payload.model_copy(update={"labels": payload.labels[:2]})
        ).status
        == "MISSING"
    )


def test_provisional_real_span_diagnostics_never_promote_gold():
    from citeweave.evaluation.foundation.real_evidence import RangeBinding

    f, _, resolver, _, trace = observed()
    b = resolver.bindings[0]
    s = b.spans[0]
    r = RangeBinding(
        source_id=b.source.id,
        source_version=b.source.version,
        source_sha256=b.source.sha256,
        canonical_sha256=b.canonical_sha256,
        parser_revision=b.parser_revision,
        block_id=s.block_id,
        start_offset=s.start_offset,
        end_offset=s.end_offset,
        quote_sha256=s.quote_sha256,
        page_number=1,
    )
    groups = (SupportGroup(group_id="fact", alternatives=[[r]]),)
    aspects = (Aspect(aspect_id="fact", description="test", required_groups=["fact"]),)
    report = diagnostic_stage_report(trace, resolver, groups, aspects, gold_ref="proposal")
    assert report["stages"]["union"]["covered_groups"] == ["fact"]
    assert report["stages"]["pack"]["range_char_coverage"][0]["fraction"] == 1
    assert report["semantic_generation"] == "NOT_ASSESSED"
    assert report["gold_status"] == "PROVISIONAL"
    assert report["stages"]["generation_context"]["covered_groups"] is None
    assert report["edges"][-1]["retention"] is None
    assert all(x["relationship"] != "BRANCH_MERGE" for x in report["edges"])
    partial = trace.model_copy(
        update={
            "stages": tuple(
                s.model_copy(update={"complete": False}) if s.stage == "dense" else s for s in trace.stages
            )
        }
    )
    assert (
        diagnostic_stage_report(partial, resolver, groups, aspects, gold_ref="proposal")["stages"]["union"][
            "covered_groups"
        ]
        is None
    )


def test_empty_judge_calibration_has_no_invented_statistics():
    result = calibration_statistics((), planned_categories=("unsupported", "incomplete"))
    assert result["status"] == "NOT_MEASURED"
    assert result["categories"]["unsupported"]["precision"] is None
    assert result["categories"]["incomplete"]["f1"] is None


def test_calibration_precision_recall_f1_keep_missing_and_zero_denominators():
    ref = ArtifactRef(id="synthetic", version="1", sha256="a" * 64)
    pairs = tuple(
        CalibrationPair(
            item_id=str(n),
            family_id="f" + str(n),
            source_cluster="one",
            error_category="unsupported",
            human_assessment=ref,
            judge_assessment=ref,
            human_verdict=h,
            judge_verdict=j,
        )
        for n, (h, j) in enumerate(
            (("FAIL", "FAIL"), ("FAIL", "PASS"), ("PASS", "FAIL"), ("PENDING", "PASS"))
        )
    )
    result = calibration_statistics(pairs)
    row = result["categories"]["unsupported"]
    assert (row["planned"], row["eligible"], row["missing_or_uncertain"]) == (4, 3, 1)
    assert row["precision"] == row["recall"] == row["f1"] == 0.5
    with pytest.raises(ValueError, match="duplicate"):
        calibration_statistics(pairs + pairs[:1])


def test_union_joint_support_and_partial_pack_loss_are_not_branch_losses():
    from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, RangeBinding
    from citeweave.evidence import bind_span

    _, _, original, _, trace = observed()
    binding = original.bindings[0]
    block = binding.blocks[0].model_copy(
        update={"char_boxes": (binding.blocks[0].boxes[0],) * len(binding.blocks[0].text)}
    )
    mid = len(block.text) // 2
    first = bind_span(block, 0, mid, block.text[:mid])
    second = bind_span(block, mid, len(block.text), block.text[mid:])
    resolver = EvidenceResolver(
        (binding.model_copy(update={"blocks": (block,), "spans": (first, second)}),),
        workspace_id=original.workspace_id,
        kb_id=original.kb_id,
        require_ready=False,
    )
    r = RangeBinding(
        source_id=binding.source.id,
        source_version=binding.source.version,
        source_sha256=binding.source.sha256,
        canonical_sha256=binding.canonical_sha256,
        parser_revision=binding.parser_revision,
        block_id=block.block_id,
        start_offset=0,
        end_offset=len(block.text),
        quote_sha256=__import__("hashlib").sha256(block.text.encode()).hexdigest(),
        page_number=1,
    )
    groups = (SupportGroup(group_id="joint", alternatives=[[r]]),)
    aspects = (Aspect(aspect_id="joint", description="fixture", required_groups=["joint"]),)
    ids = (str(first.id), str(second.id))
    changed = trace.model_copy(
        update={
            "stages": tuple(
                s.model_copy(
                    update={
                        "evidence_ids": ids[:1]
                        if s.stage in {"dense", "pack"}
                        else ids[1:]
                        if s.stage == "bm25"
                        else ()
                        if s.stage == "generation_context"
                        else ids
                    }
                )
                for s in trace.stages
            )
        }
    )
    result = diagnostic_stage_report(changed, resolver, groups, aspects, gold_ref="synthetic")
    assert result["stages"]["dense"]["covered_groups"] == result["stages"]["bm25"]["covered_groups"] == []
    assert result["stages"]["union"]["covered_groups"] == ["joint"]
    assert result["stages"]["pack"]["range_char_coverage"][0]["fraction"] == mid / len(block.text)
    assert [f["category"] for f in result["findings"]] == ["PACK_LOSS"]


def test_positive_and_negative_range_controls_use_real_identity_not_semantic_labels():
    from citeweave.evaluation.foundation.e1b_controls import range_controls
    from citeweave.evaluation.foundation.real_evidence import RangeBinding

    _, _, resolver, _, _ = observed()
    b = resolver.bindings[0]
    s = b.spans[0]
    r = RangeBinding(
        source_id=b.source.id,
        source_version=b.source.version,
        source_sha256=b.source.sha256,
        canonical_sha256=b.canonical_sha256,
        parser_revision=b.parser_revision,
        block_id=s.block_id,
        start_offset=s.start_offset,
        end_offset=s.end_offset,
        quote_sha256=s.quote_sha256,
        page_number=1,
    )
    result = range_controls(resolver, (SupportGroup(group_id="fact", alternatives=[[r]]),))
    assert len(result["controls"]) == 3
    assert result["controls"][0]["after"] == []
    assert result["controls"][1]["overlap_union_coverage"] is True
    assert result["semantic_validity"] == "UNVERIFIED"


def test_judge_input_blinds_expectations_and_rejects_tampered_output():
    from citeweave.evaluation.foundation.contracts import digest
    from citeweave.evaluation.foundation.judge_preparation import JudgeInput

    ref = ArtifactRef(id="synthetic", version="1", sha256="a" * 64)
    values = dict(
        id="input",
        task=ref,
        gold=ref,
        rubric=ref,
        prompt=ref,
        output=ref.model_copy(update={"sha256": digest("claim")}),
        evidence=ref.model_copy(update={"sha256": digest(())}),
        segmentation=ref.model_copy(update={"sha256": digest(dict(claims={"one": "claim"}, aspects={}))}),
        question="question",
        candidate_output="claim",
        planned_claims={"one": "claim"},
        planned_aspects={},
        authorized_excerpts=(),
        answerability_proposal="UNCERTAIN",
    )
    assert JudgeInput(**values).expected_labels == ()
    with pytest.raises(ValueError, match="output_identity"):
        JudgeInput(**{**values, "candidate_output": "changed"})
    with pytest.raises(ValueError, match="expected_labels"):
        JudgeInput(**{**values, "expected_labels": ("FAIL",)})


def test_calibration_pair_cannot_mix_output_or_membership():
    from citeweave.evaluation.foundation.judge_preparation import SemanticAssessment, validate_assessment_pair

    ref = ArtifactRef(id="synthetic", version="1", sha256="a" * 64)
    metric = ReviewMetricInput(
        planned_item_ids=("unit",), labels=(), method="HUMAN", rubric_id=ref.id, rubric_revision=ref.version
    )
    human = SemanticAssessment(
        task=ref,
        gold=ref,
        rubric=ref,
        output=ref,
        evidence=ref,
        segmentation=ref,
        reviewer_reference=ref,
        metrics={"claim_correctness": metric},
    )
    judge = human.model_copy(
        update={"metrics": {"claim_correctness": metric.model_copy(update={"method": "JUDGE"})}}
    )
    assert validate_assessment_pair(human, judge)
    with pytest.raises(ValueError, match="identity_mismatch"):
        validate_assessment_pair(
            human, judge.model_copy(update={"output": ref.model_copy(update={"sha256": "b" * 64})})
        )


def test_e1b_adapter_profile_is_separate_and_task_reference_uses_revision():
    from citeweave.evaluation.foundation.contracts import Task
    from citeweave.evaluation.foundation.e1b_preparation import TASK_PLAN
    from citeweave.evaluation.foundation.identity import CertificationBinding
    from scripts.evaluation_e1b import ref

    task = Task(
        id="t",
        family_id="f",
        split="Development",
        question="q",
        source_ids=("s",),
        source_groups=("s",),
        correlation_keys=("c",),
    )
    assert ref(task).version == task.revision
    assert len(TASK_PLAN) == 14
    with pytest.raises(ValueError, match="profile_adapter"):
        CertificationBinding(
            release_commit="a" * 40,
            profile="E1B_PROVIDER_FREE",
            adapter="source-range-review-v1",
            fixture_sha256="b" * 64,
            dataset_sha256="c" * 64,
            rubric_sha256="d" * 64,
            configuration_sha256="e" * 64,
        )


def test_local_model_observation_delegates_once_and_preserves_failure(monkeypatch):
    from citeweave.evaluation.foundation.live_observation import RecordingGateway
    from citeweave.model_client import ModelGateway

    calls = []
    response = {"vectors": [[1.0]]}

    def underlying(self, route, body):
        calls.append((route, body))
        return response

    monkeypatch.setattr(ModelGateway, "call", underlying)
    model = RecordingGateway()
    assert model.call("/embed", {"texts": ["original"]}) is response
    assert len(calls) == 1 and model.observations[0]["status"] == "COMPLETED"

    def failed(self, route, body):
        raise TimeoutError("synthetic")

    monkeypatch.setattr(ModelGateway, "call", failed)
    with pytest.raises(TimeoutError):
        model.call("/embed", {"texts": ["original"]})
    assert model.observations[-1]["status"] == "FAILED"
    with pytest.raises(ValueError, match="not_allowed"):
        model.call("/paid-provider", {})


def test_branch_observation_returns_identical_results_once(monkeypatch):
    from types import SimpleNamespace

    from citeweave.evaluation.foundation import live_observation

    calls = []
    result = [SimpleNamespace(id="synthetic", score=0.5, payload={"scope": "test"})]

    def underlying(*args):
        calls.append(args)
        return result

    monkeypatch.setattr(live_observation, "qdrant_branch", underlying)
    branch = live_observation.RecordingBranches()
    assert branch(SimpleNamespace(index_name="test"), None, "dense", None, None) is result
    assert len(calls) == 1 and branch.observations[0]["hits"][0]["rank"] == 1
