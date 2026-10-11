"""Safe supplemental expert conclusions; no raw replies, identities or approvals."""

from typing import Literal

from pydantic import AliasChoices, Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract


class ExpertReviewView(Contract):
    status: Literal["EXPERT_CONSENSUS_PROVISIONAL"] = "EXPERT_CONSENSUS_PROVISIONAL"
    provenance: Literal["EXPERT_RESPONSES_RECEIVED_OWNER_MEDIATED"] = (
        "EXPERT_RESPONSES_RECEIVED_OWNER_MEDIATED"
    )
    human_status: Literal["HUMAN_ATTESTATION_PENDING"] = "HUMAN_ATTESTATION_PENDING"
    source_status: Literal["SOURCE_VERIFIED"] = "SOURCE_VERIFIED"
    scope_register: ArtifactRef = Field(validation_alias=AliasChoices("scope_register", "register"))
    necessary: tuple[str, ...]
    optional: tuple[str, ...]
    forbidden: tuple[str, ...]
    corrections: tuple[str, ...]
    source_sections: tuple[str, ...]
    arbitration: tuple[str, ...] = ()
    reference_answer: str | None = Field(default=None, max_length=65536)


class CampaignView(Contract):
    """Projection of a distinct execution manifest, never a second execution authority."""

    id: str
    manifest: ArtifactRef
    status: str
    planned: int = Field(ge=0, le=12)
    accepted: int = Field(ge=0)
    unknown: int = Field(ge=0)
    failed: int = Field(ge=0)
    not_run: int = Field(ge=0)
    skipped_by_dependency: int = Field(default=0, ge=0)
    scoped_abstention: int = Field(default=0, ge=0)
    judge_calls: int = Field(default=0, ge=0, le=6)
    budget_scope: str | None = None
    provider_calls: int = Field(ge=0, le=30)
    estimated_cny: float | None = Field(default=None, ge=0, le=20)
    reserved_cny: float = Field(ge=0, le=20)
    ceiling_cny: Literal[5, 20] = 20
    billing: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    blocks: tuple[str, ...] = ()

    @model_validator(mode="after")
    def denominator(self):
        if (
            self.accepted + self.unknown + self.failed + self.not_run + self.skipped_by_dependency
            != self.planned
        ):
            raise ValueError("campaign_projection_denominator_mismatch")
        if self.scoped_abstention > self.accepted or self.judge_calls > self.provider_calls:
            raise ValueError("campaign_projection_subset_mismatch")
        if self.ceiling_cny == 20 and (self.provider_calls > 24 or self.judge_calls > 2):
            raise ValueError("historical_campaign_projection_call_limit")
        if self.reserved_cny > self.ceiling_cny or (
            self.estimated_cny is not None and self.estimated_cny > self.ceiling_cny
        ):
            raise ValueError("campaign_projection_ceiling_mismatch")
        return self


class AnswerEvidenceView(Contract):
    evidence_id: str
    document_version_id: str
    block_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(max_length=65536)
    cited: bool

    @model_validator(mode="after")
    def span(self):
        if self.start >= self.end:
            raise ValueError("answer_excerpt_offsets_invalid")
        return self


class AnswerReviewView(Contract):
    plan: ArtifactRef
    segmentation_status: Literal["AI_PROPOSAL_AWAITING_HUMAN"] = "AI_PROPOSAL_AWAITING_HUMAN"
    claims: dict[str, str]
    necessary_aspects: dict[str, str] = Field(default_factory=dict)
    dependence_groups: dict[str, tuple[str, ...]]
    human_labels: Literal["PENDING"] = "PENDING"
    judge_labels: Literal["NOT_RUN", "UNCALIBRATED"] = "NOT_RUN"
    candidate_output: str | None = Field(default=None, max_length=65536)
    actual_context: tuple[AnswerEvidenceView, ...] = ()
