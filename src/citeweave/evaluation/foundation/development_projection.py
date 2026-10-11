"""Draft additive read projection. Activate only after paid candidate execution."""

import json
from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, digest
from citeweave.evaluation.foundation.development_format import json_format_probe
from citeweave.evaluation.foundation.hybrid import JudgeResult


class DevelopmentLabelView(Contract):
    metric: str
    item_id: str
    verdict: Literal["PASS", "FAIL", "UNCERTAIN", "PENDING"]
    rationale: str = Field(min_length=1, max_length=8000)
    evidence_ids: tuple[str, ...] = ()


class DevelopmentAIView(Contract):
    origin: Literal["AI_PROVISIONAL_REVIEW"] = "AI_PROVISIONAL_REVIEW"
    formal: Literal[False] = False
    plan: ArtifactRef
    labels: tuple[DevelopmentLabelView, ...]
    limitations: tuple[str, ...]

    @model_validator(mode="after")
    def unique_units(self):
        keys = [(r.metric, r.item_id) for r in self.labels]
        if len(keys) != len(set(keys)):
            raise ValueError("development_ai_duplicate_unit")
        return self


class DevelopmentJudgeView(Contract):
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"
    human_labels: Literal[0] = 0
    plan: ArtifactRef
    result: JudgeResult
    transport: Literal["COMPLETED", "FAILED", "UNKNOWN", "KNOWN_NOT_SENT"]
    call_id: str
    raw_output: str = Field(max_length=65536)
    actual_models: tuple[str, ...]
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    estimated_cny: float | None = Field(default=None, ge=0)
    reserved_cny: float = Field(ge=0, le=4)
    blank_human_form_json: str = Field(max_length=262144)
    limitations: tuple[str, ...]
    format_probe_json: str | None = Field(default=None, max_length=262144)

    @model_validator(mode="after")
    def binding(self):
        if self.format_probe_json is not None and json.loads(self.format_probe_json) != json_format_probe(
            self.raw_output
        ):
            raise ValueError("development_judge_format_probe_mismatch")
        form = json.loads(self.blank_human_form_json)
        if (
            self.result.plan != self.plan
            or digest(self.raw_output) != self.result.raw_sha256
            or form["grade"]["plan_sha256"] != self.plan.sha256
        ):
            raise ValueError("development_judge_view_identity_mismatch")
        if any(
            row["verdict"] != "PENDING" or row["reference"]
            for rows in form["grade"]["labels"].values()
            for row in rows
        ):
            raise ValueError("development_judge_human_form_must_be_blank")
        if (
            form.get("id")
            or form.get("timestamp")
            or form.get("independent_blind")
            or form.get("adjudicates")
            or form.get("reviewer", {}).get("id")
        ):
            raise ValueError("development_judge_human_form_must_be_blank")
        return self


class DevelopmentDiagnosticView(Contract):
    source_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    configuration: ArtifactRef
    result_kind: str | None = None
    scoped_abstention: bool = False
    context_budget: tuple[dict[str, str | int | bool], ...] = ()
    root_causes: tuple[str, ...] = ()
    repair_candidate: str
    regressions: tuple[ArtifactRef, ...] = ()
    ai_review: DevelopmentAIView | None = None
    judge: DevelopmentJudgeView | None = None
    blank_human_form_json: str | None = Field(default=None, max_length=262144)
    notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def abstention_state(self):
        if self.scoped_abstention and self.result_kind != "evidence_insufficient":
            raise ValueError("development_scoped_abstention_requires_product_state")
        return self
