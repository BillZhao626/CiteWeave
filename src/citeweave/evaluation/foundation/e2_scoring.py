"""Exact E2 Gold applicability and trace-bound review, without invented labels.

The historical Gold contract remains unchanged. This adapter requires the actual
review packet and receipt before promoting compatible Human inputs. Structural
validation cannot establish a person's authenticity; that remains Owner custody.
"""

from collections import Counter
from typing import Literal

from pydantic import Field

from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Contract,
    Dataset,
    Gold,
    Score,
    Task,
    digest,
)
from citeweave.evaluation.foundation.gold_workflow import (
    HumanReviewer,
    ReviewDecision,
    ReviewPacket,
    approve_gold,
)
from citeweave.evaluation.foundation.judge_preparation import SemanticAssessment

SEMANTIC_METRICS = (
    "task_success",
    "claim_correctness",
    "necessary_aspect_completeness",
    "claim_evidence_support",
    "source_attribution",
    "evidence_sufficiency",
    "unsupported_claim",
    "overanswer",
    "correct_refusal",
    "incorrect_refusal",
    "multi_turn_success",
)
ERROR_METRICS = frozenset({"unsupported_claim", "overanswer", "incorrect_refusal"})


def task_ref(task: Task) -> ArtifactRef:
    return ArtifactRef(id=task.id, version=task.revision, sha256=digest(task))


def artifact_ref(value) -> ArtifactRef:
    return ArtifactRef(id=value.id, version=value.version, sha256=digest(value))


class GoldApplicability(Contract):
    revision: Literal["e2-gold-applicability-v1"] = "e2-gold-applicability-v1"
    task: ArtifactRef
    dataset: ArtifactRef
    gold: ArtifactRef
    rubric: ArtifactRef
    packet_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    source_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    support_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    required_aspects: tuple[str, ...]
    status: Literal["PROVISIONAL", "HUMAN_REVIEWED", "ADJUDICATED"]
    approval_receipt: ArtifactRef | None = None
    human_authenticity: Literal["OWNER_CUSTODY_REQUIRED"] = "OWNER_CUSTODY_REQUIRED"


def bind_gold_applicability(task, dataset, gold, rubric, packet, *, approval_receipt=None):
    """Revalidate exact task, edition, support and rubric against actual review bytes."""
    task = Task.model_validate(task.model_dump(mode="json"))
    dataset = Dataset.model_validate(dataset.model_dump(mode="json"))
    gold = Gold.model_validate(gold.model_dump(mode="json"))
    packet = ReviewPacket.model_validate(packet.model_dump(mode="json"))
    members = {t.id: t for t in dataset.tasks}
    sources = {s.id: s for s in dataset.sources}
    if (
        members.get(task.id) != task
        or packet.task != task
        or packet.dataset != artifact_ref(dataset)
        or packet.rubric != rubric
        or {s.id: s for s in packet.source_catalogue}
        != {identity: sources.get(identity) for identity in task.source_ids}
    ):
        raise ValueError("e2_gold_applicability_mismatch")
    if gold.status == "PROVISIONAL":
        if gold != packet.proposed_gold or approval_receipt is not None:
            raise ValueError("e2_provisional_gold_binding_mismatch")
    else:
        if approval_receipt is None or gold.review_receipt.sha256 != digest(approval_receipt):
            raise ValueError("e2_actual_approval_receipt_required")
        try:
            approved, actual = approve_gold(
                packet,
                tuple(ReviewDecision.model_validate(d) for d in approval_receipt["decisions"]),
                tuple(HumanReviewer.model_validate(r) for r in approval_receipt["reviewers"]),
                independent_required=approval_receipt["independent_required"],
                adjudication=ReviewDecision.model_validate(approval_receipt["adjudication"])
                if approval_receipt["adjudication"]
                else None,
            )
        except (KeyError, TypeError, ValueError):
            raise ValueError("e2_approval_receipt_invalid") from None
        if approved != gold or actual != approval_receipt:
            raise ValueError("e2_approval_receipt_binding_mismatch")
    return GoldApplicability(
        task=task_ref(task),
        dataset=artifact_ref(dataset),
        gold=artifact_ref(gold),
        rubric=rubric,
        packet_sha256=digest(packet),
        source_sha256=digest([s.model_dump(mode="json") for s in packet.source_catalogue]),
        support_sha256=digest(
            dict(
                groups=[g.model_dump(mode="json") for g in packet.groups],
                aspects=[a.model_dump(mode="json") for a in packet.aspects],
            )
        ),
        required_aspects=gold.required_aspects,
        status=gold.status,
        approval_receipt=gold.review_receipt,
    )


def semantic_scores(
    binding: GoldApplicability,
    *,
    planned_items: dict[str, tuple[str, ...]],
    output: ArtifactRef,
    evidence: ArtifactRef,
    segmentation: ArtifactRef,
    assessment: SemanticAssessment | None = None,
    execution_status="ACCEPTED",
    human_assessment_attested=False,
):
    """Retain every planned unit; provisional labels remain separately identified.

    Plans are experiment inputs. Claim segmentation must be frozen against the
    actual output before labels are collected. Human attestation is supplied only
    from actual Owner declarations, never inferred from a method string.
    """
    binding = GoldApplicability.model_validate(binding.model_dump(mode="json"))
    if not planned_items or not set(planned_items) <= set(SEMANTIC_METRICS):
        raise ValueError("e2_unknown_or_empty_metric_plan")
    for name, items in planned_items.items():
        if len(items) != len(set(items)) or any(not i.strip() for i in items):
            raise ValueError("e2_metric_plan_item_invalid")
        if name in {"task_success", "multi_turn_success", "evidence_sufficiency"} and items != (
            binding.task.id,
        ):
            raise ValueError("e2_task_metric_denominator_mismatch")
        if name == "necessary_aspect_completeness" and set(items) != set(binding.required_aspects):
            raise ValueError("e2_aspect_metric_denominator_mismatch")
    if assessment is not None:
        assessment = SemanticAssessment.model_validate(assessment.model_dump(mode="json"))
        expected = dict(
            task=binding.task,
            gold=binding.gold,
            rubric=binding.rubric,
            output=output,
            evidence=evidence,
            segmentation=segmentation,
        )
        if any(getattr(assessment, key) != value for key, value in expected.items()):
            raise ValueError("e2_assessment_identity_mismatch")
        if not set(assessment.metrics) <= set(planned_items):
            raise ValueError("e2_assessment_unplanned_metric")
    scores, diagnostic = [], {}
    for name, items in planned_items.items():
        payload = assessment.metrics.get(name) if assessment else None
        labels = () if payload is None else payload.labels
        if payload and (payload.planned_item_ids != items or payload.not_applicable_item_ids):
            raise ValueError("e2_assessment_planned_denominator_mismatch")
        counts = Counter(label.verdict for label in labels)
        diagnostic[name] = dict(
            planned=len(items),
            labels=dict(counts),
            missing=len(items) - len(labels),
            gold_status=binding.status,
        )
        status, reason = "MISSING", "actual_semantic_labels_missing"
        if execution_status != "ACCEPTED":
            reason = "execution_not_accepted"
        elif not items:
            status, reason = "N/A", "frozen_empty_unit_plan"
        elif payload is not None:
            if len(labels) != len(items) or counts["PENDING"]:
                reason = "planned_semantic_labels_missing_or_pending"
            elif binding.status == "PROVISIONAL":
                status, reason = "UNCERTAIN", "provisional_gold_diagnostics_only"
            elif counts["UNCERTAIN"]:
                status, reason = "UNCERTAIN", "human_disagreement_or_uncertainty"
            elif payload.method != "HUMAN" or not human_assessment_attested:
                status, reason = "UNCERTAIN", "actual_attested_human_assessment_required"
            else:
                status, reason = "MEASURED", "compatible_owner_attested_human_inputs"
        positive = "FAIL" if name in ERROR_METRICS else "PASS"
        numerator = counts[positive]
        scores.append(
            Score(
                metric_id=name,
                revision="e2-1",
                status=status,
                numerator=numerator if status == "MEASURED" else None,
                denominator=len(items),
                value=numerator / len(items) if status == "MEASURED" else None,
                unit="ratio",
                method=payload.method if payload else "HUMAN",
                reason=reason,
                evidence_refs=(
                    binding.task.sha256,
                    binding.gold.sha256,
                    binding.packet_sha256,
                    output.sha256,
                    evidence.sha256,
                    segmentation.sha256,
                ),
            )
        )
    return dict(
        revision="e2-semantic-scores-v1",
        scores=tuple(scores),
        provisional_diagnostics=diagnostic,
        physical_citation_semantics="SEPARATE_RULE_SCORE_NOT_SEMANTIC_SUPPORT",
    )


class AttributionFinding(Contract):
    category: Literal[
        "PARSING",
        "INDEX_VERSION",
        "RETRIEVAL_MISS",
        "RRF_CUTOFF",
        "RERANKER_LOSS",
        "PACK_LOSS",
        "HISTORY_INTERPRETATION",
        "GENERATION_OMISSION",
        "UNSUPPORTED_CLAIM",
        "SOURCE_ATTRIBUTION",
        "CITATION",
        "RUNTIME",
        "UNKNOWN",
    ]
    trace_refs: tuple[ArtifactRef, ...] = Field(min_length=1)
    rationale: str = Field(min_length=1)
    gold: ArtifactRef | None = None
    status: Literal["OBSERVED", "PROVISIONAL", "UNKNOWN"]
    isolating_control: ArtifactRef | None = None


def attribution_summary(findings):
    rows = tuple(AttributionFinding.model_validate(f.model_dump(mode="json")) for f in findings)
    observed = sorted({f.category for f in rows if f.status != "UNKNOWN" and f.category != "UNKNOWN"})
    isolated = [f for f in rows if f.status == "OBSERVED" and f.isolating_control is not None]
    return dict(
        revision="e2-attribution-summary-v1",
        findings=rows,
        observed_candidate_categories=observed,
        causal_status="MULTI_CAUSE"
        if len(observed) > 1
        else "ISOLATED_CONTROL_EVIDENCE"
        if isolated
        else "UNKNOWN",
        interpretation="Nonexclusive observations; a loss alone does not establish the unique cause of an incorrect answer.",
    )
