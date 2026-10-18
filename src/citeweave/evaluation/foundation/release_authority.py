"""New Owner authority; never widens or resumes historical campaign grants.

One grant and hash-chained journal cover every candidate and reconnection.
Logical admissions and request reservations share the same exclusive lock.
"""

from datetime import timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget, CampaignGrant


class ReleaseQualityGrant(CampaignGrant):
    authority_revision: Literal["evidence-release-quality-20261017"] = "evidence-release-quality-20261017"
    owner_request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    issued_at: AwareDatetime
    rag_calls: int = Field(gt=0, le=1200, strict=True)
    judge_calls: int = Field(ge=0, le=200, strict=True)
    logical_tasks: int = Field(gt=0, le=500, strict=True)
    # Preserve the existing harness's narrower eight-request task ceiling.
    requests_per_task: int = Field(gt=0, le=8, strict=True)

    @model_validator(mode="after")
    def owner_expiry(self):
        if not self.issued_at < self.expires_at <= self.issued_at + timedelta(days=7):
            raise ValueError("release_quality_authorization_window_exceeded")
        return self


class ReleaseQualityBudget(CampaignBudget):
    active_case = None

    @staticmethod
    def _states(rows):
        return CampaignBudget._states(
            [r for r in rows if r["kind"] not in {"TASK_ADMITTED", "FINAL_COHORT_ADMITTED"}]
        )

    def register_final_cohort(self, cohort):
        from citeweave.evaluation.foundation.release_validation import register_final_cohort

        return register_final_cohort(self, cohort)

    def reserve_final_agent(self, *, cohort_id, **values):
        from citeweave.evaluation.foundation.release_validation import reserve_final_agent

        return reserve_final_agent(self, cohort_id=cohort_id, **values)

    def reserve(self, **values):
        if not values.get("judge") and self.active_case is not None:
            values = dict(values, task_id=self.active_case)
        return super().reserve(**values)

    def admit_task(self, task_id, *, manifest_sha256):
        if not task_id or len(manifest_sha256) != 64:
            raise BudgetBlocked("release_quality_task_identity_required")
        with self._locked():
            rows = self._rows()
            admitted = [r for r in rows if r["kind"] == "TASK_ADMITTED"]
            if any(r["task_id"] == task_id for r in admitted):
                raise BudgetBlocked("release_quality_task_already_admitted")
            if len(admitted) >= self.grant.logical_tasks:
                raise BudgetBlocked("release_quality_logical_limit")
            return self._append(
                rows,
                "TASK_ADMITTED",
                "task:" + task_id,
                task_id=task_id,
                manifest_sha256=manifest_sha256,
            )

    def check_reservation(self, rows, *, task_id, judge):
        if judge:
            return
        if not any(r["kind"] == "TASK_ADMITTED" and r["task_id"] == task_id for r in rows):
            raise BudgetBlocked("release_quality_task_not_admitted")
        if (
            sum(r["kind"] == "RESERVED" and not r["judge"] and r["task_id"] == task_id for r in rows)
            >= self.grant.requests_per_task
        ):
            raise BudgetBlocked("release_quality_per_task_limit")
