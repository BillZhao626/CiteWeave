"""Nonexclusive observations and explicitly qualified causal findings for E0."""

from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import Contract
from citeweave.evaluation.foundation.metrics import StageFunnelReport

Category = Literal[
    "RETRIEVAL_MISS",
    "STAGE_LOSS",
    "GOLD_COVERAGE_GAP",
    "PHYSICAL_IDENTITY_ERROR",
    "SEMANTIC_SUPPORT_ERROR",
    "SOURCE_ATTRIBUTION_ERROR",
    "GENERATION_ERROR",
    "ANSWER_INCOMPLETE",
    "REFUSAL_ERROR",
    "HISTORY_ERROR",
    "EXECUTION_ERROR",
    "TOOL_ERROR",
    "UNKNOWN",
]


class Observation(Contract):
    observation_id: str = Field(min_length=1)
    stage: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    evidence_refs: tuple[str, ...] = Field(min_length=1)
    metric_id: str | None = None
    metric_revision: str | None = None

    @model_validator(mode="after")
    def identity(self):
        if (self.metric_id is None) != (self.metric_revision is None):
            raise ValueError("observation_metric_identity_incomplete")
        if any(not ref.strip() for ref in self.evidence_refs):
            raise ValueError("observation_reference_empty")
        return self


class AttributionFinding(Contract):
    finding_id: str = Field(min_length=1)
    stage: str = Field(min_length=1)
    category: Category
    severity: Literal["CRITICAL", "MAJOR", "MINOR", "UNKNOWN"]
    status: Literal["OBSERVED", "SUSPECTED", "CONFIRMED", "UNKNOWN"]
    causal: bool = False
    observation_ids: tuple[str, ...] = ()
    counterfactual_refs: tuple[str, ...] = ()
    manual_review_refs: tuple[str, ...] = ()
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def confidence(self):
        if any(not ref.strip() for ref in (*self.counterfactual_refs, *self.manual_review_refs)):
            raise ValueError("causal_reference_empty")
        if len(set(self.observation_ids)) != len(self.observation_ids):
            raise ValueError("duplicate_finding_observation")
        if self.status != "UNKNOWN" and not self.observation_ids:
            raise ValueError("finding_observation_required")
        if self.status == "OBSERVED" and self.causal:
            raise ValueError("direct_observation_is_not_causal_confirmation")
        if self.status == "CONFIRMED" and not (
            self.causal and self.counterfactual_refs and self.manual_review_refs and self.observation_ids
        ):
            raise ValueError("confirmed_cause_requires_counterfactual_and_manual_review")
        if self.status == "UNKNOWN" and self.causal:
            raise ValueError("unknown_finding_cannot_claim_causality")
        return self


class AttributionReport(Contract):
    revision: Literal["failure-attribution-v1"] = "failure-attribution-v1"
    observations: tuple[Observation, ...]
    findings: tuple[AttributionFinding, ...]

    @model_validator(mode="after")
    def links(self):
        ids = {observation.observation_id for observation in self.observations}
        finding_ids = {finding.finding_id for finding in self.findings}
        if len(ids) != len(self.observations) or len(finding_ids) != len(self.findings):
            raise ValueError("duplicate_attribution_identity")
        if any(not set(f.observation_ids) <= ids for f in self.findings):
            raise ValueError("finding_observation_link_missing")
        return self


def attribute_stage_funnel(funnel: StageFunnelReport) -> AttributionReport:
    """Record measured stage loss only. Do not infer semantic or generation causes."""
    observations, findings = [], []
    for index, edge in enumerate(funnel.edges):
        if edge.retained.status not in {"MEASURED", "N/A"}:
            findings.append(
                AttributionFinding(
                    finding_id=f"edge-{index}-unknown",
                    stage=edge.downstream,
                    category="UNKNOWN",
                    severity="UNKNOWN",
                    status="UNKNOWN",
                    rationale="Stage comparison is missing, uncertain or invalid.",
                )
            )
        elif edge.lost_count:
            observation_id = f"edge-{index}-loss"
            observations.append(
                Observation(
                    observation_id=observation_id,
                    stage=edge.downstream,
                    predicate="materialized_span_membership_loss",
                    evidence_refs=edge.retained.evidence_refs,
                    metric_id=edge.retained.metric_id,
                    metric_revision=edge.retained.revision,
                )
            )
            findings.append(
                AttributionFinding(
                    finding_id=observation_id,
                    stage=edge.downstream,
                    category="STAGE_LOSS",
                    severity="UNKNOWN",
                    status="OBSERVED",
                    observation_ids=(observation_id,),
                    rationale="Exact spans were present upstream and absent downstream; materiality and causal effect are not established.",
                )
            )
    return AttributionReport(observations=tuple(observations), findings=tuple(findings))
