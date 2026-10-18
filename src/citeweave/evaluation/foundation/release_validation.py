"""Full exposed Development validation under the existing persistent grant."""

from collections import Counter
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import Contract, digest
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget


class FinalCohortTask(Contract):
    task_id: str = Field(min_length=1)
    execution_class: Literal[
        "SINGLE_TURN_RETRIEVAL", "MULTI_TURN_RETRIEVAL", "AGENT_TOOL_TASK", "SOURCE_VERSION_GOVERNANCE"
    ]


class FinalValidationCohort(Contract):
    revision: Literal["fresh-development-final33-v1"] = "fresh-development-final33-v1"
    cohort_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    custody: Literal["DEVELOPMENT_EXPOSED"] = "DEVELOPMENT_EXPOSED"
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    execution_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    fresh_interpretation: Literal[True] = True
    tasks: tuple[FinalCohortTask, ...] = Field(min_length=33, max_length=33)

    @model_validator(mode="after")
    def planned_scope(self):
        if len({t.task_id for t in self.tasks}) != 33 or any(
            not t.task_id.startswith(self.cohort_id + ":") for t in self.tasks
        ):
            raise ValueError("final_cohort_task_identity")
        if Counter(t.execution_class for t in self.tasks) != dict(
            SINGLE_TURN_RETRIEVAL=24, MULTI_TURN_RETRIEVAL=4, AGENT_TOOL_TASK=4, SOURCE_VERSION_GOVERNANCE=1
        ):
            raise ValueError("final_cohort_classification")
        return self


def final_candidate_identity(frozen):
    """Same frozen product/inputs across cohorts; execution provenance stays separate."""
    fields = (
        "head",
        "dataset_bytes_sha256",
        "dataset_canonical_sha256",
        "rubric_sha256",
        "inputs_bytes_sha256",
        "models",
        "source_files",
        "defaults",
        "agent",
        "tokenizer",
        "input_accounting",
        "served_model_alias",
        "bindings",
        "quality_protocol_sha256",
        "per_logical_generation_requests",
        "conversation",
        "execution_limits",
    )
    value = {k: frozen[k] for k in fields}
    value["primary_arm_configuration"] = frozen["arm_configuration"][frozen["primary_arm"]]
    value["tasks"] = [{k: v for k, v in row.items() if k != "arm"} for row in frozen["planned"]]
    return value


def select_final_judge_rows(rows, manifest, count):
    """No historical fallback or score-based selection; retain all source statuses."""
    if manifest.get("validation_lane", {}).get("kind") != "FINAL_VALIDATION" or count != 30:
        raise ValueError("judge_current_final_protocol_required")
    classes = {p["case_id"]: p["execution_class"] for p in manifest["planned"]}
    if (
        len(classes) != 33
        or len(rows) != 33
        or len({r["case_id"] for r in rows}) != 33
        or {r["case_id"] for r in rows} != set(classes)
    ):
        raise ValueError("judge_current_final_task_identity")
    selected = [
        r
        for r in rows
        if r.get("accepted")
        and classes[r["case_id"]] != "SOURCE_VERSION_GOVERNANCE"
        and not r["case_id"].endswith("quic-reset-directions")
    ]
    if len(selected) < count:
        raise ValueError("judge_current_final_has_insufficient_actual_outputs")
    selected.sort(
        key=lambda r: (classes[r["case_id"]] not in {"MULTI_TURN_RETRIEVAL", "AGENT_TOOL_TASK"}, r["case_id"])
    )
    return selected[:count]


def register_final_cohort(budget, cohort):
    cohort = FinalValidationCohort.model_validate(cohort.model_dump(mode="json"))
    with budget._locked():
        rows = budget._rows()
        if datetime.now(timezone.utc) >= budget.grant.expires_at:
            raise BudgetBlocked("campaign_authorization_expired")
        previous = [r for r in rows if r["kind"] == "FINAL_COHORT_ADMITTED"]
        if any(r["cohort"]["cohort_id"] == cohort.cohort_id for r in previous):
            raise BudgetBlocked("final_cohort_already_admitted")
        if sum(r["cohort"]["candidate_sha256"] == cohort.candidate_sha256 for r in previous) >= 2:
            raise BudgetBlocked("final_cohort_two_runs_per_candidate")
        if any(s in {"RESERVED", "DISPATCHED", "UNKNOWN"} for s in budget._states(rows).values()):
            raise BudgetBlocked("campaign_previous_outcome_unresolved")
        if sum(r["kind"] == "TASK_ADMITTED" for r in rows) + 33 > budget.grant.logical_tasks:
            raise BudgetBlocked("release_quality_logical_limit")
        return budget._append(
            rows,
            "FINAL_COHORT_ADMITTED",
            "final-cohort:" + cohort.cohort_id,
            cohort=cohort.model_dump(mode="json"),
            cohort_sha256=digest(cohort),
        )


def reserve_final_agent(budget, *, cohort_id, **values):
    # Resolve the harness task once. The following Base reserve retains the same
    # identity even if another caller changes active_case; all ceilings still run
    # under the existing durable lock. Cohort/admission facts are append-only.
    task_id = budget.active_case or values["task_id"]
    with budget._locked():
        rows = budget._rows()
        matches = [
            r for r in rows if r["kind"] == "FINAL_COHORT_ADMITTED" and r["cohort"]["cohort_id"] == cohort_id
        ]
        if len(matches) != 1:
            raise BudgetBlocked("final_agent_cohort_not_admitted")
        cohort = FinalValidationCohort.model_validate(matches[0]["cohort"])
        if digest(cohort) != matches[0]["cohort_sha256"] or not any(
            t.task_id == task_id and t.execution_class == "AGENT_TOOL_TASK" for t in cohort.tasks
        ):
            raise BudgetBlocked("final_agent_task_scope")
        if not any(
            r["kind"] == "TASK_ADMITTED"
            and r["task_id"] == task_id
            and r["manifest_sha256"] == cohort.execution_manifest_sha256
            for r in rows
        ):
            raise BudgetBlocked("final_agent_manifest_not_admitted")
    values = dict(values, task_id=task_id, pilot=False, judge=False)
    return CampaignBudget.reserve(budget, **values)
