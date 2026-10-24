"""New Owner authority; never widens or resumes historical campaign grants.

One grant and hash-chained journal cover every candidate and reconnection.
Logical admissions and request reservations share the same exclusive lock.
"""

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from citeweave.evaluation.foundation.contracts import digest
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


class UnknownIsolationAuthorization(BaseModel):
    """Explicit amendment bound to the unchanged original grant, not new funds."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["independent-unknown-v1"]
    grant_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    owner_request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved_at: AwareDatetime


class ReleaseQualityBudget(CampaignBudget):
    active_case = None

    @property
    def independent_unknown_enabled(self):
        path = self.root / "unknown-isolation-authorization.json"
        if path.is_symlink() or path.is_junction():
            raise BudgetBlocked("release_quality_unknown_authorization_unsafe")
        if not path.exists():
            return False
        try:
            amendment = UnknownIsolationAuthorization.model_validate_json(path.read_text("utf8"))
            request = self.root / "unknown-isolation-owner-request.txt"
            if request.is_symlink() or request.is_junction():
                raise ValueError("authorization_source_unsafe")
            if (
                amendment.grant_sha256 != digest(self.grant)
                or amendment.owner_request_sha256 != hashlib.sha256(request.read_bytes()).hexdigest()
                or amendment.owner_request_sha256 == self.grant.owner_request_sha256
                or not self.grant.issued_at <= amendment.approved_at <= self.grant.expires_at
                or amendment.approved_at > datetime.now(timezone.utc)
            ):
                raise ValueError("authorization_binding")
        except (OSError, ValueError):
            raise BudgetBlocked("release_quality_unknown_authorization_invalid") from None
        return True

    def check_unresolved(self, rows, *, task_id=None, request_sha256=None):
        if not self.independent_unknown_enabled:
            return super().check_unresolved(rows, task_id=task_id, request_sha256=request_sha256)
        states = self._states(rows)
        if any(state in {"RESERVED", "DISPATCHED"} for state in states.values()):
            raise BudgetBlocked("campaign_previous_outcome_unresolved")
        unknown = {identity for identity, state in states.items() if state == "UNKNOWN"}
        if task_id is None and request_sha256 is None:
            return
        # A new call ID alone cannot turn an uncertain request into independent
        # work. Preserve the original logical task and complete body identities.
        if any(
            row["kind"] == "RESERVED"
            and row["call_id"] in unknown
            and (row["task_id"] == task_id or row["request_sha256"] == request_sha256)
            for row in rows
        ):
            raise BudgetBlocked("release_quality_unknown_request_replay")

    @staticmethod
    def _states(rows):
        return CampaignBudget._states(
            [
                r
                for r in rows
                if r["kind"] not in {"TASK_ADMITTED", "FINAL_COHORT_ADMITTED", "SUPPLEMENT_PHASE_B_ACTIVATED"}
            ]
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
