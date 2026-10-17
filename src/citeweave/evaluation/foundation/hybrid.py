"""Bound review imports, neutral Judge outputs and calibration; no paid transport."""

import json
from collections import defaultdict
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Rubric, Score, digest
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.gold_workflow import (
    HumanReviewer,
    ReviewDecision,
    ReviewPacket,
    approve_gold,
)
from citeweave.evaluation.foundation.judge_preparation import (
    CalibrationPair,
    JudgeInput,
    SemanticAssessment,
    calibration_statistics,
    validate_assessment_pair,
)
from citeweave.evaluation.foundation.metrics import ReviewLabel, ReviewMetricInput

SEMANTIC_LAYERS = {
    "claim_correctness": "R3",
    "context_support": "R3",
    "cited_span_support": "R3",
    "aspect_completeness": "R3",
    "faithfulness": "R3",
    "source_attribution": "R3",
    "refusal_correctness": "R3",
    "unsupported_claims": "R3",
    "followup_intent": "R4",
    "entity_provenance": "R4",
    "history_correction": "R4",
    "historical_contamination": "R4",
    "context_carryover": "R4",
    "conversation_success": "R4",
    "context_sufficiency": "R2",
}
ERROR_RATES = {"unsupported_claims", "historical_contamination"}
JUDGE_PROMPT_TEXT = "Blind rubric; all planned units PASS FAIL UNCERTAIN PENDING with evidence rationale; do not treat valid quotes as support."
SEMANTIC_CRITERIA = {
    "claim_correctness": "PASS iff the atomic fact is correct against authorized immutable source reference material. Correctness alone does not establish context or cited support.",
    "context_support": "PASS iff the ACTUAL generation evidence entails the complete atomic claim, including conditions and exceptions; reference-only facts do not pass.",
    "cited_span_support": "PASS iff the claim's actually cited spans entail it; valid offsets or a related heading alone do not pass.",
    "aspect_completeness": "PASS iff the output answers the full necessary aspect and its mandatory conditions; alternative valid phrasing is allowed.",
    "faithfulness": "PASS iff the claim preserves the meaning and qualifications of supplied evidence without contradiction or invented detail.",
    "source_attribution": "PASS iff the claim is assigned the correct immutable document/version and current/history origin; valid citation coordinates alone are insufficient.",
    "refusal_correctness": "PASS iff answering/refusing/partial refusal matches reviewed answerability within authorized scope. Unknown answerability requires UNCERTAIN.",
    "unsupported_claims": "PASS means no unsupported claim; FAIL means an unsupported atomic assertion (reported as an error rate).",
    "followup_intent": "PASS iff the interpreted current request matches the actual follow-up intent and requested change.",
    "entity_provenance": "PASS iff carried entities and constraints have valid declared origins; current facts cannot masquerade as historical facts.",
    "history_correction": "PASS iff explicit current corrections replace conflicting prior assumptions.",
    "historical_contamination": "PASS means no stale or unauthorized historical content; FAIL means contamination (reported as an error rate).",
    "context_carryover": "PASS iff necessary authorized prior intent/constraints are preserved without using history as documentary evidence.",
    "conversation_success": "PASS iff the entire declared conversation goal and mandatory aspects are verified. Fixed-prefix and closed-loop executions are separate scopes.",
    "context_sufficiency": "PASS iff actual supplied evidence is semantically sufficient for all necessary aspects; finite range coverage alone is insufficient.",
}


class ReviewPlan(Contract):
    id: str
    version: str
    judge_input: JudgeInput
    execution: ArtifactRef
    execution_status: str
    gold_status: Literal["PROVISIONAL", "HUMAN_REVIEWED", "ADJUDICATED"]
    units: dict[str, tuple[str, ...]]
    author_id: str
    origin: Literal["REAL_E2", "REAL_E4BC", "REAL_DEVELOPMENT", "GOLD_ONLY", "SYNTHETIC_CONTROL"]
    gold_packet: ReviewPacket | None = None
    gold_approval: dict | None = None

    @model_validator(mode="after")
    def membership(self):
        if self.gold_status != "PROVISIONAL":
            if self.gold_packet is None or self.gold_approval is None:
                raise ValueError("actual_gold_approval_required")
            receipt = self.gold_approval
            approved, actual = approve_gold(
                self.gold_packet,
                tuple(ReviewDecision.model_validate(v) for v in receipt["decisions"]),
                tuple(HumanReviewer.model_validate(v) for v in receipt["reviewers"]),
                independent_required=receipt["independent_required"],
                adjudication=ReviewDecision.model_validate(receipt["adjudication"])
                if receipt["adjudication"]
                else None,
            )
            if (
                actual != receipt
                or artifact_ref(approved) != self.judge_input.gold
                or approved.status != self.gold_status
                or self.gold_packet.rubric != self.judge_input.rubric
                or digest(self.gold_packet.task) != self.judge_input.task.sha256
            ):
                raise ValueError("gold_approval_identity_mismatch")
        if not self.units or not set(self.units) <= SEMANTIC_LAYERS.keys():
            raise ValueError("review_metric_plan_invalid")
        allowed = (
            set(self.judge_input.planned_claims)
            | set(self.judge_input.planned_aspects)
            | {self.judge_input.task.id}
        )
        if any(len(set(items)) != len(items) or not set(items) <= allowed for items in self.units.values()):
            raise ValueError("review_unit_plan_invalid")
        if "aspect_completeness" in self.units and set(self.units["aspect_completeness"]) != set(
            self.judge_input.planned_aspects
        ):
            raise ValueError("review_aspect_denominator_mismatch")
        for name in (
            "claim_correctness",
            "context_support",
            "cited_span_support",
            "faithfulness",
            "source_attribution",
            "unsupported_claims",
        ):
            if name in self.units and set(self.units[name]) != set(self.judge_input.planned_claims):
                raise ValueError("review_claim_denominator_mismatch")
        if self.origin == "GOLD_ONLY" and self.execution_status == "ACCEPTED":
            raise ValueError("gold_only_cannot_have_real_output")
        return self


class StructuredGrade(Contract):
    revision: Literal["evaluation-structured-grade-v1"] = "evaluation-structured-grade-v1"
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    labels: dict[str, tuple[ReviewLabel, ...]]


def blind_judge_request(plan, rubric, prompt_text=JUDGE_PROMPT_TEXT):
    plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
    rubric = Rubric.model_validate(rubric.model_dump(mode="json"))
    if (
        artifact_ref(rubric) != plan.judge_input.rubric
        or digest(prompt_text) != plan.judge_input.prompt.sha256
    ):
        raise ValueError("judge_request_rubric_or_prompt_mismatch")
    packet = plan.gold_packet
    if (
        packet is None
        or digest(packet.task) != plan.judge_input.task.sha256
        or packet.rubric != plan.judge_input.rubric
    ):
        raise ValueError("judge_source_reference_packet_required")
    return dict(
        plan_sha256=digest(plan),
        input=plan.judge_input.model_dump(mode="json"),
        rubric=rubric.model_dump(mode="json"),
        prompt=prompt_text,
        source_reference=packet.full_source_text,
        source_catalogue=[s.model_dump(mode="json") for s in packet.source_catalogue],
        output_schema=StructuredGrade.model_json_schema(),
        units=plan.units,
        evidence_roles="Source reference establishes correctness; only input.authorized_excerpts establish actual context/cited support. No Human decisions or target labels are included.",
    )


class JudgeAbstention(Contract):
    status: Literal["REFUSED", "UNAVAILABLE"]
    plan_sha256: str


class ReviewImport(Contract):
    id: str
    version: str
    grade: StructuredGrade
    reviewer: HumanReviewer
    timestamp: str = Field(min_length=1)
    independent_blind: bool
    adjudicates: tuple[ArtifactRef, ...] = ()


def bind_assessment(plan, grade, *, method, reviewer_reference):
    plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
    grade = StructuredGrade.model_validate(grade.model_dump(mode="json"))
    if grade.plan_sha256 != digest(plan) or set(grade.labels) != set(plan.units):
        raise ValueError("grade_plan_identity_mismatch")
    metrics = {}
    for name, items in plan.units.items():
        metrics[name] = ReviewMetricInput(
            planned_item_ids=items,
            labels=grade.labels[name],
            method=method,
            rubric_id=plan.judge_input.rubric.id,
            rubric_revision=plan.judge_input.rubric.version,
        )
    return SemanticAssessment(
        **{
            k: getattr(plan.judge_input, k)
            for k in ("task", "gold", "rubric", "output", "evidence", "segmentation")
        },
        metrics=metrics,
        reviewer_reference=reviewer_reference,
    )


def import_human(plan, review):
    review = ReviewImport.model_validate(review.model_dump(mode="json"))
    if review.reviewer.id == plan.author_id:
        raise ValueError("independent_human_required")
    if not review.independent_blind:
        raise ValueError("independent_blind_human_required")
    return bind_assessment(plan, review.grade, method="HUMAN", reviewer_reference=artifact_ref(review))


def semantic_vector(plan, assessment=None, *, human_import=None):
    """Rules, human labels and provisional/Judge observations remain distinct."""
    plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
    if human_import is not None:
        actual = import_human(plan, human_import)
        if assessment != actual:
            raise ValueError("human_assessment_import_mismatch")
    if assessment is not None:
        assessment = SemanticAssessment.model_validate(assessment.model_dump(mode="json"))
        expected = bind_assessment(
            plan,
            StructuredGrade(
                plan_sha256=digest(plan), labels={k: v.labels for k, v in assessment.metrics.items()}
            ),
            method=next(iter(assessment.metrics.values())).method,
            reviewer_reference=assessment.reviewer_reference,
        )
        if assessment != expected:
            raise ValueError("semantic_assessment_identity_mismatch")
    rows = []
    for name, items in plan.units.items():
        labels = assessment.metrics[name].labels if assessment else ()
        status, reason = "MISSING", "actual_semantic_labels_missing"
        if plan.execution_status != "ACCEPTED":
            reason = "execution_not_accepted"
        elif not items:
            status, reason = "N/A", "frozen_empty_unit_plan"
        elif set(label.item_id for label in labels) != set(items) or any(
            label.verdict == "PENDING" for label in labels
        ):
            reason = "planned_labels_missing"
        elif plan.gold_status == "PROVISIONAL" or plan.origin == "SYNTHETIC_CONTROL":
            status, reason = "UNCERTAIN", "provisional_or_synthetic_semantics"
        elif any(label.verdict == "UNCERTAIN" for label in labels):
            status, reason = "UNCERTAIN", "review_disagreement"
        elif human_import is None:
            status, reason = "UNCERTAIN", "judge_uncalibrated_or_human_import_missing"
        else:
            status, reason = "MEASURED", "bound_human_declaration_owner_custody_required"
        positive = "FAIL" if name in ERROR_RATES else "PASS"
        numerator = sum(label.verdict == positive for label in labels)
        rows.append(
            Score(
                metric_id=name,
                revision="1",
                status=status,
                numerator=numerator if status == "MEASURED" else None,
                denominator=len(items),
                value=numerator / len(items) if status == "MEASURED" else None,
                unit="ratio",
                method=next(iter(assessment.metrics.values())).method if assessment else "HUMAN",
                reason=reason,
                evidence_refs=(digest(plan), digest(human_import)) if human_import else (digest(plan),),
            )
        )
    return tuple(rows)


class JudgeIdentity(Contract):
    id: str
    version: str
    provider: str
    model: str
    prompt: ArtifactRef
    rubric: ArtifactRef
    origin: Literal["IMPORTED_AUTHORIZED_RESULT", "SYNTHETIC_PROVIDER_FREE"]


class JudgeResult(Contract):
    id: str
    version: str
    judge: JudgeIdentity
    plan: ArtifactRef
    status: Literal["SCORED", "INVALID", "REFUSED", "UNAVAILABLE"]
    assessment: SemanticAssessment | None = None
    raw_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str | None = None
    # Accounting binds the existing external execution receipt, never another ledger.
    accounting: ArtifactRef | None = None

    @model_validator(mode="after")
    def result_binding(self):
        if (self.status == "SCORED") != (self.assessment is not None):
            raise ValueError("judge_status_assessment_mismatch")
        if self.judge.origin == "IMPORTED_AUTHORIZED_RESULT" and self.accounting is None:
            raise ValueError("judge_execution_accounting_required")
        return self


class JudgeProviderAdapter:
    """Concrete offline import boundary. Authorized E4 transport supplies raw output.

    The core makes zero HTTP calls. Mock providers and real receipts use the same
    parser; a real result requires its existing accounting receipt identity.
    """

    def __init__(self, identity: JudgeIdentity):
        self.identity = JudgeIdentity.model_validate(identity.model_dump(mode="json"))

    def grade(self, plan, raw: str, *, accounting=None):
        plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
        if self.identity.rubric != plan.judge_input.rubric or self.identity.prompt != plan.judge_input.prompt:
            raise ValueError("judge_identity_mismatch")
        if self.identity.origin == "IMPORTED_AUTHORIZED_RESULT" and accounting is None:
            raise ValueError("judge_execution_accounting_required")
        assessment = None
        status = "INVALID"
        reason: str | None = "invalid_structured_judge_output"
        if len(raw.encode()) > 65536:
            reason = "judge_output_limit"
        else:
            try:
                grade = StructuredGrade.model_validate_json(strict_review_json(raw))
                assessment = bind_assessment(
                    plan, grade, method="JUDGE", reviewer_reference=artifact_ref(self.identity)
                )
                status, reason = "SCORED", None
            except (ValidationError, ValueError):
                try:
                    abstention = JudgeAbstention.model_validate_json(strict_review_json(raw))
                    if abstention.plan_sha256 == digest(plan):
                        status, reason = abstention.status, "judge_abstained_no_quality_score"
                except (ValidationError, ValueError):
                    pass
        return JudgeResult(
            id=plan.id + "-judge",
            version=self.identity.version,
            judge=self.identity,
            plan=artifact_ref(plan),
            status=status,
            assessment=assessment,
            raw_sha256=digest(raw),
            reason=reason,
            accounting=accounting,
        )


def strict_review_json(raw):
    """Reject duplicate object keys and nonfinite values before Schema binding."""

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_review_json_key")
            result[key] = value
        return result

    return json.dumps(json.loads(raw, object_pairs_hook=unique), allow_nan=False)


class CalibrationProtocol(Contract):
    id: str = "e4-calibration"
    version: str = "1"
    min_paired_units_per_category: int = Field(default=20, ge=1)
    min_source_clusters: int = Field(default=3, ge=1)
    precision_floor: float = Field(default=0.9, ge=0, le=1)
    recall_floor: float = Field(default=0.95, ge=0, le=1)
    critical_miss_ceiling: float = Field(default=0.05, ge=0, le=1)
    independent_humans: int = Field(default=2, ge=2)
    source_split: Literal["disjoint_connected_components"] = "disjoint_connected_components"
    bias_tests: tuple[str, ...] = (
        "position_swap",
        "length_matched",
        "same_model",
        "source_version",
        "partial_answer",
        "unsupported_evidence",
    )
    missing: Literal["retain_planned_not_pass"] = "retain_planned_not_pass"


def paired_calibration(plan, human_review, judge_result, *, family, cluster, critical_categories=()):
    judge_result = JudgeResult.model_validate(judge_result.model_dump(mode="json"))
    human = import_human(plan, human_review)
    if plan.gold_packet is not None:
        task = plan.gold_packet.task
        if family != task.family_id or cluster not in set(task.source_groups + task.correlation_keys):
            raise ValueError("calibration_family_or_source_membership_mismatch")
    if (
        judge_result.plan != artifact_ref(plan)
        or judge_result.judge.rubric != plan.judge_input.rubric
        or judge_result.judge.prompt != plan.judge_input.prompt
    ):
        raise ValueError("calibration_judge_wrong_plan")
    judge = judge_result.assessment
    if judge_result.status == "SCORED":
        if judge is None:
            raise ValueError("scored_judge_assessment_missing")
        validate_assessment_pair(human, judge)
    pairs = []
    for name, payload in human.metrics.items():
        a, b = (
            {label.item_id: label for label in payload.labels},
            {label.item_id: label for label in judge.metrics[name].labels} if judge else {},
        )
        for item in payload.planned_item_ids:
            pairs.append(
                CalibrationPair(
                    item_id=item,
                    family_id=family,
                    source_cluster=cluster,
                    error_category=name,
                    human_assessment=artifact_ref(human_review),
                    judge_assessment=artifact_ref(judge_result),
                    human_verdict=a[item].verdict if item in a else "PENDING",
                    judge_verdict=b[item].verdict if item in b else "PENDING",
                )
            )
    report = calibration_statistics(pairs, planned_categories=tuple(plan.units))
    report["critical_error_miss"] = {
        k: report["categories"][k]["error_false_negative_rate"]
        for k in critical_categories
        if k in report["categories"]
    }
    report["certification"] = "NOT_CERTIFIED"
    report["judge_status"] = judge_result.status
    report["pairs"] = [pair.model_dump(mode="json") for pair in pairs]
    return report


class CalibrationEntry(Contract):
    plan: ReviewPlan
    human: ReviewImport
    judge: JudgeResult
    family: str = Field(min_length=1)
    source_cluster: str = Field(min_length=1)


class CalibrationBatch(Contract):
    id: str
    version: str
    protocol: CalibrationProtocol
    entries: tuple[CalibrationEntry, ...]
    critical_categories: tuple[str, ...] = ("context_support", "source_attribution")


def calibration_batch(batch):
    batch = CalibrationBatch.model_validate(batch.model_dump(mode="json"))
    if len({digest(entry.plan) for entry in batch.entries}) != len(batch.entries):
        raise ValueError("duplicate_calibration_plan")
    if len({(entry.plan.judge_input.rubric, artifact_ref(entry.judge.judge)) for entry in batch.entries}) > 1:
        raise ValueError("calibration_rubric_or_judge_version_mixed")
    pairs = []
    for entry in batch.entries:
        report = paired_calibration(
            entry.plan, entry.human, entry.judge, family=entry.family, cluster=entry.source_cluster
        )
        for value in report["pairs"]:
            value["item_id"] = entry.plan.id + ":" + value["item_id"]
            pairs.append(CalibrationPair.model_validate(value))
    categories = tuple(sorted({name for entry in batch.entries for name in entry.plan.units}))
    report = calibration_statistics(pairs, planned_categories=categories or tuple(SEMANTIC_LAYERS))
    report["protocol"] = artifact_ref(batch.protocol).model_dump(mode="json")
    report["critical_error_miss"] = {
        name: report["categories"][name]["error_false_negative_rate"]
        for name in batch.critical_categories
        if name in report["categories"]
    }
    report["threshold_checks"] = {
        name: dict(
            sample_sufficient=row["eligible"] >= batch.protocol.min_paired_units_per_category,
            precision_pass=row["precision"] >= batch.protocol.precision_floor
            if row["precision"] is not None
            else None,
            recall_pass=row["recall"] >= batch.protocol.recall_floor if row["recall"] is not None else None,
            complete=row["missing_or_uncertain"] == 0,
            declared_cluster_sufficient=len({p.source_cluster for p in pairs if p.error_category == name})
            >= batch.protocol.min_source_clusters,
            critical_miss_pass=row["error_false_negative_rate"] <= batch.protocol.critical_miss_ceiling
            if name in batch.critical_categories and row["error_false_negative_rate"] is not None
            else None,
        )
        for name, row in report["categories"].items()
    }
    report["certification"] = "NOT_CERTIFIED_OWNER_INDEPENDENCE_AND_E4_REVIEW_REQUIRED"
    return report


def human_agreement(plan, first, second, *, adjudication=None):
    a, b = import_human(plan, first), import_human(plan, second)
    if first.reviewer.id == second.reviewer.id or not first.independent_blind or not second.independent_blind:
        raise ValueError("two_independent_blind_humans_required")
    mismatches, eligible, agree = [], 0, 0
    for metric, units in plan.units.items():
        x, y = (
            {label.item_id: label.verdict for label in a.metrics[metric].labels},
            {label.item_id: label.verdict for label in b.metrics[metric].labels},
        )
        for unit in units:
            if x.get(unit) in {"PASS", "FAIL"} and y.get(unit) in {"PASS", "FAIL"}:
                eligible += 1
                agree += x[unit] == y[unit]
            if x.get(unit) != y.get(unit) or x.get(unit) not in {"PASS", "FAIL"}:
                mismatches.append((metric, unit))
    status = "DISAGREEMENT_PENDING" if mismatches else "AGREED" if eligible else "NOT_MEASURED"
    if adjudication:
        resolved = import_human(plan, adjudication)
        if adjudication.reviewer.id in {first.reviewer.id, second.reviewer.id} or set(
            adjudication.adjudicates
        ) != {artifact_ref(first), artifact_ref(second)}:
            raise ValueError("independent_exact_adjudication_required")
        if any(
            set(label.item_id for label in resolved.metrics[metric].labels) != set(units)
            or any(label.verdict not in {"PASS", "FAIL"} for label in resolved.metrics[metric].labels)
            for metric, units in plan.units.items()
        ):
            raise ValueError("adjudication_labels_incomplete")
        status = "ADJUDICATED"
    return dict(
        status=status,
        planned=sum(map(len, plan.units.values())),
        eligible=eligible,
        agreement=agree / eligible if eligible else None,
        disagreements=mismatches,
    )


def bias_report(observations):
    """Caller supplies paired experiment labels; absent pairs are NOT_MEASURED."""
    groups = defaultdict(list)
    for row in observations:
        if set(row) != {"test", "pair_id", "first", "second"}:
            raise ValueError("bias_observation_invalid")
        groups[row["test"]].append(row)
    output = {}
    for test in CalibrationProtocol().bias_tests:
        rows = groups[test]
        if len({r["pair_id"] for r in rows}) != len(rows):
            raise ValueError("duplicate_bias_pair")
        eligible = [r for r in rows if r["first"] in {"PASS", "FAIL"} and r["second"] in {"PASS", "FAIL"}]
        output[test] = dict(
            status="OBSERVED_INPUT_LABELS" if eligible else "NOT_MEASURED",
            planned=len(rows),
            eligible=len(eligible),
            changed=sum(r["first"] != r["second"] for r in eligible),
        )
    return output
