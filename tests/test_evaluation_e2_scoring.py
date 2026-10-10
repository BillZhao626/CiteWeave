"""Synthetic contracts exercise E2 binding; they are never actual Human Gold."""

import pytest
from test_evaluation_e1a_gold import decision, packet, roster

from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.e2_scoring import (
    AttributionFinding,
    artifact_ref,
    attribution_summary,
    bind_gold_applicability,
    semantic_scores,
)
from citeweave.evaluation.foundation.gold_workflow import approve_gold
from citeweave.evaluation.foundation.judge_preparation import SemanticAssessment
from citeweave.evaluation.foundation.metrics import ReviewLabel, ReviewMetricInput


def applicable(*, reviewed=False):
    p = packet()
    data = Dataset(
        id="e2-contract",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license="MIT",
        provenance="original synthetic",
        sources=p.source_catalogue,
        tasks=(p.task,),
    )
    p = p.model_copy(update={"dataset": artifact_ref(data)})
    gold, receipt = p.proposed_gold, None
    if reviewed:
        gold, receipt = approve_gold(p, (decision(p, "test-human"),), roster("test-human"))
    binding = bind_gold_applicability(p.task, data, gold, p.rubric, p, approval_receipt=receipt)
    return p, data, gold, receipt, binding


def assessment(binding, *, method="HUMAN", labels=("PASS",), metric="necessary_aspect_completeness"):
    ref = ArtifactRef(id="synthetic-output", version="1", sha256="a" * 64)
    items = binding.required_aspects if metric == "necessary_aspect_completeness" else (binding.task.id,)
    a = SemanticAssessment(
        task=binding.task,
        gold=binding.gold,
        rubric=binding.rubric,
        output=ref,
        evidence=ref,
        segmentation=ref,
        reviewer_reference=ref,
        metrics={
            metric: ReviewMetricInput(
                planned_item_ids=items,
                labels=tuple(
                    ReviewLabel(item_id=i, verdict=v, reference="synthetic-not-real-review")
                    for i, v in zip(items, labels)
                ),
                method=method,
                rubric_id=binding.rubric.id,
                rubric_revision=binding.rubric.version,
            )
        },
    )
    return ref, items, a


@pytest.mark.parametrize("change", ["question", "history", "edition", "rubric"])
def test_gold_review_cannot_follow_same_id_task_or_source_changes(change):
    p, data, gold, receipt, _ = applicable(reviewed=True)
    task, rubric = p.task, p.rubric
    if change == "question":
        task = task.model_copy(update={"question": "Different question using the old task ID?"})
        data = data.model_copy(update={"tasks": (task,)})
    elif change == "history":
        task = task.model_copy(update={"history_turns": 1})
        data = data.model_copy(update={"tasks": (task,)})
    elif change == "edition":
        data = data.model_copy(
            update={"sources": (data.sources[0].model_copy(update={"version": "other-edition"}),)}
        )
    else:
        rubric = rubric.model_copy(update={"version": "2"})
    with pytest.raises(ValueError, match="applicability_mismatch"):
        bind_gold_applicability(task, data, gold, rubric, p, approval_receipt=receipt)


def test_review_status_requires_actual_receipt_and_exact_packet():
    p, data, gold, receipt, _ = applicable(reviewed=True)
    with pytest.raises(ValueError, match="actual_approval"):
        bind_gold_applicability(p.task, data, gold, p.rubric, p)
    changed = p.model_copy(update={"instructions": "Changed review instructions"})
    with pytest.raises(ValueError, match="approval_receipt"):
        bind_gold_applicability(p.task, data, gold, p.rubric, changed, approval_receipt=receipt)


def test_provisional_labels_never_become_formal_quality_scores():
    _, _, _, _, binding = applicable()
    ref, items, a = assessment(binding)
    report = semantic_scores(
        binding,
        planned_items={"necessary_aspect_completeness": items},
        output=ref,
        evidence=ref,
        segmentation=ref,
        assessment=a,
        human_assessment_attested=True,
    )
    score = report["scores"][0]
    assert score.status == "UNCERTAIN" and score.value is None
    assert score.denominator == 1
    assert report["provisional_diagnostics"][score.metric_id]["labels"] == {"PASS": 1}


@pytest.mark.parametrize("status", ["NOT_RUN", "FAILED", "UNKNOWN"])
def test_unaccepted_or_missing_labels_preserve_units(status):
    _, _, _, _, binding = applicable(reviewed=True)
    ref, items, a = assessment(binding)
    report = semantic_scores(
        binding,
        planned_items={"necessary_aspect_completeness": items},
        output=ref,
        evidence=ref,
        segmentation=ref,
        assessment=a,
        execution_status=status,
        human_assessment_attested=True,
    )
    assert report["scores"][0].status == "MISSING"
    assert report["scores"][0].denominator == len(items)
    assert report["scores"][0].value is None


def test_attested_review_is_bound_to_actual_output_and_aspect_denominator():
    _, _, _, _, binding = applicable(reviewed=True)
    ref, items, a = assessment(binding)
    values = dict(
        planned_items={"necessary_aspect_completeness": items},
        output=ref,
        evidence=ref,
        segmentation=ref,
        assessment=a,
    )
    assert semantic_scores(binding, **values)["scores"][0].status == "UNCERTAIN"
    assert semantic_scores(binding, **values, human_assessment_attested=True)["scores"][0].value == 1
    with pytest.raises(ValueError, match="assessment_identity"):
        semantic_scores(
            binding,
            **{**values, "output": ref.model_copy(update={"sha256": "b" * 64})},
            human_assessment_attested=True,
        )
    with pytest.raises(ValueError, match="aspect_metric_denominator"):
        semantic_scores(binding, **{**values, "planned_items": {"necessary_aspect_completeness": ()}})


def test_missing_labels_cannot_be_inferred_from_physical_citation_validity():
    _, _, _, _, binding = applicable(reviewed=True)
    ref, items, _ = assessment(binding)
    report = semantic_scores(
        binding,
        planned_items={"necessary_aspect_completeness": items},
        output=ref,
        evidence=ref,
        segmentation=ref,
    )
    assert report["scores"][0].status == "MISSING"
    assert report["physical_citation_semantics"] == "SEPARATE_RULE_SCORE_NOT_SEMANTIC_SUPPORT"


def test_multiple_trace_observations_do_not_imply_a_unique_retrieval_root_cause():
    ref = ArtifactRef(id="synthetic-trace", version="1", sha256=digest("original-test-trace"))
    rows = tuple(
        AttributionFinding(
            category=c,
            trace_refs=(ref,),
            rationale="Synthetic counterexample, no real execution claim",
            status="PROVISIONAL",
        )
        for c in ("PACK_LOSS", "GENERATION_OMISSION")
    )
    result = attribution_summary(rows)
    assert result["causal_status"] == "MULTI_CAUSE"
    assert attribution_summary(rows[:1])["causal_status"] == "UNKNOWN"
