"""Conservative campaign admission around the unchanged durable product ledger.

The append-only local journal is an additional campaign ceiling, never business
authority. Any unresolved reservation blocks recovery; no UNKNOWN is redispatched.
Every reservation remains charged against the finite authorization, even if a
later request is known not to have reached the provider.
"""

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from citeweave.costs import RATE_CARD, maximum_cost
from citeweave.evaluation.foundation.contracts import digest


class CampaignGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(min_length=1)
    manifest_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    journal_directory: Path
    owned_database: str = Field(pattern=r"^cw_conversation_test_[0-9a-f]{32}$")
    expires_at: AwareDatetime
    rag_calls: int = Field(gt=0, le=180, strict=True)
    judge_calls: int = Field(ge=0, le=30, strict=True)
    input_tokens: int = Field(gt=0, le=40_000_000, strict=True)
    output_tokens: int = Field(gt=0, le=4_000_000, strict=True)
    max_yuan: Decimal = Field(gt=0, le=200, allow_inf_nan=False)
    judge_yuan: Decimal = Field(ge=0, le=20, allow_inf_nan=False)
    pilot_calls: int = Field(gt=0, le=48, strict=True)
    pilot_yuan: Decimal = Field(gt=0, le=40, allow_inf_nan=False)
    price_revision: Literal["deepseek-flash-CNY-2026-09-13"] = RATE_CARD

    @model_validator(mode="after")
    def owner_expiry(self):
        if self.expires_at > datetime(2026, 10, 17, 15, 59, tzinfo=timezone.utc):
            raise ValueError("campaign_owner_expiry_exceeded")
        return self


class BudgetBlocked(ValueError):
    """Safe reason only; request content/credentials never belong in errors."""


class RecoveryCampaignGrant(CampaignGrant):
    """New explicit Owner authority; old grant validators and journals stay frozen."""

    authority_revision: Literal["human-grounded-recovery-20261016"] = "human-grounded-recovery-20261016"
    owner_request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    issued_at: AwareDatetime
    rag_calls: int = Field(gt=0, le=300, strict=True)
    judge_calls: int = Field(ge=0, le=60, strict=True)

    @model_validator(mode="after")
    def owner_expiry(self):
        from datetime import timedelta

        if not self.issued_at < self.expires_at <= self.issued_at + timedelta(hours=24):
            raise ValueError("recovery_authorization_window_exceeded")
        if self.max_yuan > 50:
            raise ValueError("recovery_owner_budget_exceeded")
        return self


class CampaignBudget:
    independent_unknown_enabled = False

    @property
    def dispatch_limits(self):
        """Dispatch ceilings; durable journal identity always remains self.grant."""
        return self.grant

    def __init__(self, root: Path, grant: CampaignGrant):
        self.root, self.grant = root.resolve(), grant
        if self.root != grant.journal_directory.resolve():
            raise BudgetBlocked("campaign_journal_directory_conflict")
        for current in (root, *root.parents):
            if current.is_symlink() or current.is_junction():
                raise BudgetBlocked("campaign_journal_unsafe_path")
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "campaign-journal.jsonl"
        self.lock = self.root / "campaign-journal.lock"

    @contextmanager
    def _locked(self):
        if any(p.is_symlink() or p.is_junction() for p in (self.path, self.lock)):
            raise BudgetBlocked("campaign_journal_unsafe_path")
        try:
            descriptor = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise BudgetBlocked("campaign_lock_unresolved") from None
        try:
            os.write(descriptor, str(os.getpid()).encode("ascii"))
            os.fsync(descriptor)
            yield
        finally:
            os.close(descriptor)
            self.lock.unlink()

    def _rows(self):
        if self.path.is_symlink() or self.path.is_junction():
            raise BudgetBlocked("campaign_journal_unsafe_path")
        if not self.path.exists():
            return []
        data = self.path.read_bytes()
        if not data.endswith(b"\n"):
            raise BudgetBlocked("campaign_journal_incomplete")
        rows, previous = [], "0" * 64
        try:
            for line in data.splitlines():
                row = json.loads(line)
                actual = row.pop("sha256")
                if (
                    row["previous"] != previous
                    or row["grant_sha256"] != digest(self.grant)
                    or digest(row) != actual
                ):
                    raise BudgetBlocked("campaign_journal_identity_conflict")
                row["sha256"] = actual
                rows.append(row)
                previous = actual
        except (ValueError, KeyError, TypeError):
            raise BudgetBlocked("campaign_journal_invalid") from None
        return rows

    def _append(self, rows, kind, call_id, **values):
        row = dict(
            previous=rows[-1]["sha256"] if rows else "0" * 64,
            grant_sha256=digest(self.grant),
            at=datetime.now(timezone.utc).isoformat(),
            kind=kind,
            call_id=call_id,
            **values,
        )
        row["sha256"] = digest(row)
        data = (json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf8")
        with self.path.open("ab") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return row

    @staticmethod
    def _states(rows):
        states = {}
        for row in rows:
            states[row["call_id"]] = row["kind"]
        return states

    def reserve(
        self,
        *,
        call_id,
        task_id,
        request_sha256,
        input_tokens,
        output_tokens,
        pilot,
        judge=False,
        authorization_lane=None,
    ):
        if any(type(v) is not int or v <= 0 for v in (input_tokens, output_tokens)):
            raise BudgetBlocked("campaign_tokens_invalid")
        if input_tokens > 300_000 or output_tokens > 16_000:
            raise BudgetBlocked("campaign_per_call_limit")
        if type(pilot) is not bool or type(judge) is not bool:
            raise BudgetBlocked("campaign_stage_invalid")
        if not call_id or not task_id or len(request_sha256) != 64:
            raise BudgetBlocked("campaign_request_identity_required")
        with self._locked():
            rows = self._rows()
            states = self._states(rows)
            self.check_reservation(rows, task_id=task_id, judge=judge)
            if call_id in states:
                raise BudgetBlocked("campaign_duplicate_call")
            self.check_unresolved(rows, task_id=task_id, request_sha256=request_sha256)
            limits = self.dispatch_limits
            if datetime.now(timezone.utc) >= limits.expires_at:
                raise BudgetBlocked("campaign_authorization_expired")
            reservations = [r for r in rows if r["kind"] == "RESERVED"]
            price = maximum_cost(input_tokens, output_tokens, self.grant.price_revision)
            metadata = self.check_dispatch(
                rows,
                task_id=task_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                pilot=pilot,
                judge=judge,
                price=price,
                authorization_lane=authorization_lane,
            )
            rag = [r for r in reservations if not r["judge"]]
            judges = [r for r in reservations if r["judge"]]
            pilots = [r for r in rag if r["pilot"]]
            if (
                len(judges if judge else rag) + 1 > (limits.judge_calls if judge else limits.rag_calls)
                or self.financial_exposure(rows, reservations) + price > limits.max_yuan
                or (judge and sum(Decimal(r["reserved_yuan"]) for r in judges) + price > limits.judge_yuan)
                or (not judge and sum(r["input_tokens"] for r in rag) + input_tokens > limits.input_tokens)
                or (not judge and sum(r["output_tokens"] for r in rag) + output_tokens > limits.output_tokens)
                or (
                    pilot
                    and not judge
                    and (
                        len(pilots) + 1 > limits.pilot_calls
                        or sum(Decimal(r["reserved_yuan"]) for r in pilots) + price > limits.pilot_yuan
                    )
                )
            ):
                raise BudgetBlocked("campaign_budget_exhausted")
            return self._append(
                rows,
                "RESERVED",
                call_id,
                task_id=task_id,
                request_sha256=request_sha256,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                pilot=pilot,
                judge=judge,
                reserved_yuan=str(price),
                **metadata,
            )

    def check_dispatch(self, rows, **values):
        """Optional narrower reservation metadata, checked under the journal lock."""
        if values["authorization_lane"] is not None:
            raise BudgetBlocked("campaign_authorization_lane_unsupported")
        return {}

    def financial_exposure(self, rows, reservations):
        """Historical grants retain their original nonrefundable reservation basis."""
        return sum((Decimal(r["reserved_yuan"]) for r in reservations), Decimal(0))

    def check_reservation(self, rows, *, task_id, judge):
        """Optional narrower admission checks, inside the same durable lock."""

    def check_unresolved(self, rows, *, task_id=None, request_sha256=None):
        """Historical campaigns keep their original global unresolved gate."""
        if any(v in {"RESERVED", "DISPATCHED", "UNKNOWN"} for v in self._states(rows).values()):
            raise BudgetBlocked("campaign_previous_outcome_unresolved")

    def require_dispatchable(self):
        """Check current expiry and unresolved work without reserving a request."""
        with self._locked():
            rows = self._rows()
            if datetime.now(timezone.utc) >= self.dispatch_limits.expires_at:
                raise BudgetBlocked("campaign_authorization_expired")
            self.check_unresolved(rows)

    def transition(self, call_id, state, *, response_sha256=None, usage=None, error_code=None):
        allowed = {
            "RESERVED": {"DISPATCHED", "KNOWN_NOT_SENT"},
            "DISPATCHED": {"COMPLETED", "FAILED", "UNKNOWN", "KNOWN_NOT_SENT"},
        }
        with self._locked():
            rows = self._rows()
            old = self._states(rows).get(call_id)
            if state not in allowed.get(old, set()):
                raise BudgetBlocked("campaign_state_conflict")
            return self._append(
                rows, state, call_id, response_sha256=response_sha256, usage=usage, error_code=error_code
            )

    def summary(self):
        with self._locked():
            rows = self._rows()
            reservations = [r for r in rows if r["kind"] == "RESERVED"]
            return dict(
                grant_sha256=digest(self.grant),
                states=self._states(rows),
                reserved_calls=len(reservations),
                rag_calls=sum(not r["judge"] for r in reservations),
                judge_calls=sum(r["judge"] for r in reservations),
                reserved_input_tokens=sum(r["input_tokens"] for r in reservations),
                reserved_output_tokens=sum(r["output_tokens"] for r in reservations),
                reserved_yuan=str(sum((Decimal(r["reserved_yuan"]) for r in reservations), Decimal(0))),
                actual_charge="UNAVAILABLE; reservations are conservative risk, not bills",
            )

    def evidence(self):
        """Validated journal readback; never dispatches or changes any reservation."""
        with self._locked():
            return tuple(self._rows())
