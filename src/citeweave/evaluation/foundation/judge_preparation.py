"""Provider-free unified review input and paired error-category calibration counts."""

from collections import defaultdict

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract
from citeweave.evaluation.foundation.metrics import ReviewMetricInput, reviewed_metric


class SemanticAssessment(Contract):
    revision: str = "semantic-assessment-v1"
    task: ArtifactRef
    gold: ArtifactRef
    rubric: ArtifactRef
    output: ArtifactRef
    evidence: ArtifactRef
    segmentation: ArtifactRef
    metrics: dict[str, ReviewMetricInput]
    reviewer_reference: ArtifactRef

    @model_validator(mode="after")
    def bindings(self):
        for payload in self.metrics.values():
            if payload.rubric_id != self.rubric.id or payload.rubric_revision != self.rubric.version:
                raise ValueError("assessment_rubric_mismatch")
        return self

    def scores(self):
        return tuple(reviewed_metric(metric, value) for metric, value in self.metrics.items())


class CalibrationPair(Contract):
    item_id: str
    family_id: str
    source_cluster: str
    error_category: str
    human_assessment: ArtifactRef
    judge_assessment: ArtifactRef
    # PASS means acceptable / no error, FAIL means an error. PENDING is retained.
    human_verdict: str = Field(pattern="^(PASS|FAIL|UNCERTAIN|PENDING)$")
    judge_verdict: str = Field(pattern="^(PASS|FAIL|UNCERTAIN|PENDING)$")


def calibration_counts(pairs):
    pairs = tuple(CalibrationPair.model_validate(p.model_dump(mode="json")) for p in pairs)
    if len({(p.item_id, p.error_category) for p in pairs}) != len(pairs):
        raise ValueError("duplicate_calibration_item")
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair.error_category].append(pair)
    report = {}
    for category, rows in sorted(groups.items()):
        eligible = [
            p for p in rows if p.human_verdict in {"PASS", "FAIL"} and p.judge_verdict in {"PASS", "FAIL"}
        ]
        tp = sum(p.human_verdict == p.judge_verdict == "FAIL" for p in eligible)
        tn = sum(p.human_verdict == p.judge_verdict == "PASS" for p in eligible)
        fn = sum(p.human_verdict == "FAIL" and p.judge_verdict == "PASS" for p in eligible)
        fp = sum(p.human_verdict == "PASS" and p.judge_verdict == "FAIL" for p in eligible)
        report[category] = dict(
            planned=len(rows),
            eligible=len(eligible),
            missing_or_uncertain=len(rows) - len(eligible),
            error_tp=tp,
            correct_tn=tn,
            missed_error_fn=fn,
            false_alarm_fp=fp,
            error_false_negative_rate=fn / (tp + fn) if tp + fn else None,
            false_positive_rate=fp / (fp + tn) if fp + tn else None,
            agreement=(tp + tn) / len(eligible) if eligible else None,
            families=len({p.family_id for p in eligible}),
            source_clusters=len({p.source_cluster for p in eligible}),
        )
    return dict(
        revision="judge-calibration-counts-v1",
        status="UNVERIFIED" if not pairs else "OBSERVED_INPUT_LABELS",
        categories=report,
        interpretation="Descriptive input labels; authenticity, sampling, independence and acceptance require Human verification.",
    )


def calibration_statistics(pairs, *, planned_categories=()):
    """New revision supplements counts; undefined/absent labels never become zero accuracy."""
    base = calibration_counts(pairs)
    rows = dict(base["categories"])
    for category in planned_categories:
        rows.setdefault(
            category,
            dict(
                planned=0,
                eligible=0,
                missing_or_uncertain=0,
                error_tp=0,
                correct_tn=0,
                missed_error_fn=0,
                false_alarm_fp=0,
                error_false_negative_rate=None,
                false_positive_rate=None,
                agreement=None,
                families=0,
                source_clusters=0,
            ),
        )
    for row in rows.values():
        tp, fp, fn = row["error_tp"], row["false_alarm_fp"], row["missed_error_fn"]
        row.update(
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn) if tp + fn else None,
            f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            status="OBSERVED_INPUT_LABELS" if row["eligible"] else "NOT_MEASURED",
        )
    return dict(
        **{k: v for k, v in base.items() if k not in {"revision", "status", "categories"}},
        revision="judge-calibration-statistics-v2",
        categories=rows,
        status="OBSERVED_INPUT_LABELS" if any(r["eligible"] for r in rows.values()) else "NOT_MEASURED",
        independence="NOT_ESTABLISHED",
        human_interreviewer_agreement="NOT_MEASURED",
    )


class JudgeInput(Contract):
    """Transport-free input, identically bound for Human and a future authorized Judge."""

    revision: str = "judge-preparation-input-v1"
    id: str
    task: ArtifactRef
    gold: ArtifactRef
    rubric: ArtifactRef
    output: ArtifactRef
    evidence: ArtifactRef
    segmentation: ArtifactRef
    question: str
    candidate_output: str
    planned_claims: dict[str, str]
    planned_aspects: dict[str, str]
    authorized_excerpts: tuple[dict, ...]
    answerability_proposal: str
    prompt: ArtifactRef
    expected_labels: tuple = ()
    input_kind: str = Field(default="ANSWER", pattern="^(ANSWER|HISTORY_CONTROL|DOCUMENT_OVERLAY)$")
    context_assessment_status: str = "PROPOSAL_NOT_MODEL_OUTPUT"

    @model_validator(mode="after")
    def blind_identity(self):
        from citeweave.evaluation.foundation.contracts import digest

        if self.expected_labels:
            raise ValueError("blind_judge_expected_labels_forbidden")
        if self.output.sha256 != digest(self.candidate_output):
            raise ValueError("judge_output_identity_mismatch")
        if self.segmentation.sha256 != digest(dict(claims=self.planned_claims, aspects=self.planned_aspects)):
            raise ValueError("judge_segmentation_identity_mismatch")
        if self.evidence.sha256 != digest(self.authorized_excerpts):
            raise ValueError("judge_evidence_identity_mismatch")
        return self


def validate_assessment_pair(human, judge):
    """Reject paired labels for different outputs, evidence, segmentation or rubric."""
    for name in ("task", "gold", "rubric", "output", "evidence", "segmentation"):
        if getattr(human, name) != getattr(judge, name):
            raise ValueError("calibration_pair_identity_mismatch")
    if set(human.metrics) != set(judge.metrics):
        raise ValueError("calibration_pair_metric_mismatch")
    for name, first in human.metrics.items():
        second = judge.metrics[name]
        if (
            first.method != "HUMAN"
            or second.method != "JUDGE"
            or (
                first.planned_item_ids != second.planned_item_ids
                or first.not_applicable_item_ids != second.not_applicable_item_ids
            )
        ):
            raise ValueError("calibration_pair_membership_mismatch")
    return True
