"""Finite post-expiry Owner amendment; original grant and journal identity stay fixed."""

import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
from citeweave.evaluation.foundation.release_authority import ReleaseQualityBudget
from citeweave.evaluation.foundation.release_validation import FinalValidationCohort

EXECUTION_CLASS = Literal[
    "SINGLE_TURN_RETRIEVAL", "MULTI_TURN_RETRIEVAL", "AGENT_TOOL_TASK", "SOURCE_VERSION_GOVERNANCE"
]
A_CASES = {
    "cw-primary-quic-pto-calculation": ("SINGLE_TURN_RETRIEVAL", 2),
    "cw-primary-h3-connect-half-close": ("AGENT_TOOL_TASK", 2),
    "cw-primary-h3-goaway-retry": ("SINGLE_TURN_RETRIEVAL", 1),
    "cw-primary-quic-post-handshake-auth": ("SINGLE_TURN_RETRIEVAL", 1),
    "cw-primary-tcp-effective-mss": ("SINGLE_TURN_RETRIEVAL", 1),
    "cw-primary-quic-persistent-congestion": ("AGENT_TOOL_TASK", 1),
}


class AuthorizedCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    case_id: str = Field(min_length=1)
    execution_class: EXECUTION_CLASS


class FiniteReleaseAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["focused-quality54-finite-v1"] = "focused-quality54-finite-v1"
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    original_grant_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    owner_request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    checkpoint_rows: int = Field(ge=0, strict=True)
    checkpoint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved_at: AwareDatetime
    expires_at: AwareDatetime
    cumulative_generation_limit: Literal[1270] = 1270
    cumulative_input_limit: Literal[42901736] = 42901736
    combined_calls: Literal[112] = 112
    combined_input: Literal[9296000] = 9296000
    combined_output: Literal[229376] = 229376
    combined_yuan: Literal["22.00"] = "22.00"
    original_cases: tuple[AuthorizedCase, ...] = Field(min_length=33, max_length=33)

    @model_validator(mode="after")
    def finite_scope(self):
        if not self.approved_at < self.expires_at <= self.approved_at + timedelta(hours=48):
            raise ValueError("finite_authorization_window")
        if len({c.case_id for c in self.original_cases}) != 33 or Counter(
            c.execution_class for c in self.original_cases
        ) != dict(
            SINGLE_TURN_RETRIEVAL=24, MULTI_TURN_RETRIEVAL=4, AGENT_TOOL_TASK=4, SOURCE_VERSION_GOVERNANCE=1
        ):
            raise ValueError("finite_original_case_scope")
        available = {c.case_id: c.execution_class for c in self.original_cases}
        if any(available.get(k) != v[0] for k, v in A_CASES.items()):
            raise ValueError("finite_phase_a_case_scope")
        return self


class DevelopmentAcceptance(BaseModel):
    """Reviewed development evidence; never a Human or independent-Test signature."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["focused-quality54-development-gate-v1"] = "focused-quality54-development-gate-v1"
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    actual_completed_call_ids: tuple[str, ...] = Field(min_length=1, max_length=22)
    net_task_pass_gain: int = Field(ge=1, strict=True)
    protected_regressions: Literal[0] = 0
    severe_errors: Literal[0] = 0
    source_prerequisites_complete: Literal[True]
    assessment_authority: Literal["AI_PROVISIONAL"] = "AI_PROVISIONAL"
    human: Literal["HUMAN_PENDING"] = "HUMAN_PENDING"
    independent_test: Literal["NOT_RUN"] = "NOT_RUN"


class PhaseAReallocation(BaseModel):
    """One replacement CONNECT validation within the already approved A totals."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["focused-quality54-phase-a-reallocation-v1"] = (
        "focused-quality54-phase-a-reallocation-v1"
    )
    finite_authorization_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    owner_request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    checkpoint_rows: int = Field(ge=0, strict=True)
    checkpoint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved_at: AwareDatetime
    agent_provider_calls: Literal[16] = 16
    connect_executions: Literal[3] = 3
    new_pto_admissions: Literal[False] = False


class SupplementalReleaseBudget(ReleaseQualityBudget):
    """One original hash chain, finite additive scope, separately counted Agent lane."""

    requires_scoped_admissions = True

    def __init__(self, root, grant, *, phase="A", authorization_path=None):
        super().__init__(root, grant)
        if phase not in {"A", "B"}:
            raise BudgetBlocked("finite_phase_invalid")
        self.phase = phase
        self.authorization_path = Path(
            authorization_path or self.root / "finite-authorization-v1.json"
        ).resolve()
        if self.authorization_path.parent != self.root:
            raise BudgetBlocked("finite_authorization_path")
        self.owner_request_path = self.root / "finite-owner-request.txt"
        try:
            self.authorization = self._read_authorization()
        except (OSError, ValueError, KeyError, TypeError):
            raise BudgetBlocked("finite_authorization_invalid") from None
        self.authorization_sha256 = digest(self.authorization)
        self.reallocation_path = self.root / "phase-a-reallocation-v1.json"
        self.reallocation_owner_path = self.root / "phase-a-reallocation-owner-request.json"
        with self._locked():
            rows = self._rows()
            self.reallocation = self._read_reallocation(rows)
            self._validate_authority(rows)

    def _read_reallocation(self, rows):
        try:
            paths = (self.reallocation_path, self.reallocation_owner_path)
            if any(p.is_symlink() or p.is_junction() for p in paths):
                raise ValueError("reallocation_unsafe")
            if not any(p.exists() for p in paths):
                if any(r.get("reallocation_sha256") for r in rows):
                    raise ValueError("reallocation_record_missing")
                return None
            value = PhaseAReallocation.model_validate_json(self.reallocation_path.read_text("utf8"))
            raw = self.reallocation_owner_path.read_bytes()
            receipt = json.loads(raw)
            if not isinstance(receipt, dict) or (
                value.finite_authorization_sha256 != self.authorization_sha256
                or value.owner_request_sha256 != hashlib.sha256(raw).hexdigest()
                or receipt.get("origin") != "DIRECT_OWNER_REPLY_TO_ASYNC_QUESTION"
                or receipt.get("answer") != "批准一次新 CONNECT 验证（建议）"
                or datetime.fromisoformat(receipt["first_clock_observed_after_reply_utc"])
                != value.approved_at
                or not self.authorization.approved_at <= value.approved_at <= datetime.now(timezone.utc)
                or value.approved_at >= self.authorization.expires_at
            ):
                raise ValueError("reallocation_owner_binding")
            count = value.checkpoint_rows
            if (
                not self.authorization.checkpoint_rows <= count <= len(rows)
                or (rows[count - 1]["sha256"] if count else "0" * 64) != value.checkpoint_sha256
                or (count and datetime.fromisoformat(rows[count - 1]["at"]) > value.approved_at)
                or any(r.get("reallocation_sha256") for r in rows[:count])
            ):
                raise ValueError("reallocation_checkpoint")
            before = rows[:count]
            calls = self._phase_rows(before, "RESERVED", "A")
            admitted = self._phase_rows(before, "TASK_ADMITTED", "A")
            states = self._states(before)
            if (
                len(calls) != 18
                or len(admitted) != 6
                or sum(r["execution_class"] == "AGENT_TOOL_TASK" for r in calls) != 12
                or sum(r["case_id"] == "cw-primary-h3-connect-half-close" for r in admitted) != 2
                or any(r["case_id"] == "cw-primary-quic-pto-calculation" for r in admitted)
                or any(states[r["call_id"]] != "COMPLETED" for r in calls)
                or any(r["kind"] == "SUPPLEMENT_PHASE_B_ACTIVATED" for r in before)
            ):
                raise ValueError("reallocation_requires_actual_complete_checkpoint")
            stamp = digest(value)
            work = [
                r
                for r in rows[count:]
                if r["kind"] in {"TASK_ADMITTED", "RESERVED"}
                and r.get("supplement_sha256") == self.authorization_sha256
                and r.get("supplement_phase") == "A"
            ]
            if (
                any(
                    r.get("reallocation_sha256") != stamp
                    or r.get("case_id") != "cw-primary-h3-connect-half-close"
                    or r.get("execution_class") != "AGENT_TOOL_TASK"
                    for r in work
                )
                or sum(r["kind"] == "TASK_ADMITTED" for r in work) > 1
                or sum(r["kind"] == "RESERVED" for r in work) > 4
            ):
                raise ValueError("reallocation_post_checkpoint_scope")
            return value
        except (OSError, ValueError, KeyError, TypeError):
            raise BudgetBlocked("finite_reallocation_invalid") from None

    def _validate_reallocation(self, rows):
        current = self._read_reallocation(rows)
        if current != self.reallocation:
            raise BudgetBlocked("finite_reallocation_changed")
        return current

    @property
    def phase_a_limits(self):
        """Validated read-only preflight view; it does not admit or reserve work."""
        with self._locked():
            rows = self._rows()
            self._validate_authority(rows)
            value = self.reallocation
            return dict(
                calls=22,
                logical_tasks=8,
                input_tokens=1384000,
                output_tokens=45056,
                max_yuan="3.20",
                agent_calls=16 if value else 12,
                connect_executions=3 if value else 2,
                new_pto_admissions=value is None,
                reallocation_sha256=digest(value) if value else None,
                supplement_sha256=self.authorization_sha256,
                expires_at=self.authorization.expires_at.isoformat(),
            )

    def _read_authorization(self):
        for path in (self.authorization_path, self.owner_request_path):
            if path.is_symlink() or path.is_junction():
                raise ValueError("finite_authority_unsafe")
        authorization = FiniteReleaseAuthorization.model_validate_json(
            self.authorization_path.read_text("utf8")
        )
        request_bytes = self.owner_request_path.read_bytes()
        receipt = json.loads(request_bytes)
        if not isinstance(receipt, dict):
            raise ValueError("finite_owner_receipt_invalid")
        if (
            authorization.original_grant_sha256 != digest(self.grant)
            or authorization.owner_request_sha256 != hashlib.sha256(request_bytes).hexdigest()
            or authorization.owner_request_sha256 == self.grant.owner_request_sha256
            or not self.grant.expires_at <= authorization.approved_at <= datetime.now(timezone.utc)
            or receipt.get("origin") != "DIRECT_OWNER_REPLY_TO_ASYNC_QUESTION"
            or receipt.get("answer") != "批准分阶段 A+B（建议）"
            or receipt.get("human_quality_acceptance") is not False
            or receipt.get("independent_test_or_publication_authorized") is not False
            or datetime.fromisoformat(receipt["first_clock_observed_after_reply_utc"])
            != authorization.approved_at
            or datetime.fromisoformat(receipt["conservative_new_window_end_utc"]) != authorization.expires_at
        ):
            raise ValueError("finite_authority_binding")
        return authorization

    def _validate_authority(self, rows):
        try:
            current = self._read_authorization()
            if current != self.authorization:
                raise ValueError("finite_authority_changed")
            count = current.checkpoint_rows
            if (
                count > len(rows)
                or (rows[count - 1]["sha256"] if count else "0" * 64) != current.checkpoint_sha256
            ):
                raise ValueError("finite_checkpoint_identity")
            historical = [r for r in rows[:count] if r["kind"] == "FINAL_COHORT_ADMITTED"]
            if historical:
                cohort = FinalValidationCohort.model_validate(historical[-1]["cohort"])
                if digest(cohort) != historical[-1]["cohort_sha256"] or {
                    t.task_id[len(cohort.cohort_id) + 1 :]: t.execution_class for t in cohort.tasks
                } != {c.case_id: c.execution_class for c in current.original_cases}:
                    raise ValueError("finite_historical_case_scope")
            if any(
                r["kind"]
                in {"TASK_ADMITTED", "RESERVED", "FINAL_COHORT_ADMITTED", "SUPPLEMENT_PHASE_B_ACTIVATED"}
                and r.get("supplement_sha256") != self.authorization_sha256
                for r in rows[count:]
            ):
                raise ValueError("finite_unattributed_new_work")
        except (OSError, ValueError, KeyError, TypeError):
            raise BudgetBlocked("finite_authorization_invalid") from None
        if datetime.now(timezone.utc) >= self.authorization.expires_at:
            raise BudgetBlocked("finite_authorization_expired")
        self._validate_reallocation(rows)

    @property
    def dispatch_limits(self):
        values = self.grant.model_dump()
        values.update(expires_at=self.authorization.expires_at, rag_calls=1270, input_tokens=42901736)
        return SimpleNamespace(**values)

    @staticmethod
    def _states(rows):
        return ReleaseQualityBudget._states([r for r in rows if r["kind"] != "SUPPLEMENT_PHASE_B_ACTIVATED"])

    def require_dispatchable(self):
        with self._locked():
            rows = self._rows()
            self._validate_authority(rows)
            self.check_unresolved(rows)
            if self.phase == "B":
                self._phase_b_gate(rows)

    def _phase_rows(self, rows, kind, phase=None):
        return [
            r
            for r in rows
            if r["kind"] == kind
            and r.get("supplement_sha256") == self.authorization_sha256
            and (phase is None or r.get("supplement_phase") == phase)
        ]

    def admit_task(self, task_id, *, manifest_sha256, case_id=None, execution_class=None):
        if not task_id or len(manifest_sha256) != 64:
            raise BudgetBlocked("release_quality_task_identity_required")
        with self._locked():
            rows = self._rows()
            self._validate_authority(rows)
            if any(r["kind"] == "TASK_ADMITTED" and r["task_id"] == task_id for r in rows):
                raise BudgetBlocked("release_quality_task_already_admitted")
            if sum(r["kind"] == "TASK_ADMITTED" for r in rows) >= self.grant.logical_tasks:
                raise BudgetBlocked("release_quality_logical_limit")
            admitted = self._phase_rows(rows, "TASK_ADMITTED", self.phase)
            reallocation = self._validate_reallocation(rows)
            if self.phase == "A":
                scope = A_CASES.get(case_id)
                if reallocation is not None:
                    if case_id != "cw-primary-h3-connect-half-close":
                        raise BudgetBlocked("finite_reallocation_connect_only")
                    scope = ("AGENT_TOOL_TASK", reallocation.connect_executions)
                if scope is None or execution_class != scope[0]:
                    raise BudgetBlocked("finite_task_scope")
                if len(admitted) >= 8 or sum(r["case_id"] == case_id for r in admitted) >= scope[1]:
                    raise BudgetBlocked("finite_task_repeat_limit")
            else:
                self._phase_b_gate(rows)
                matches = [
                    r
                    for r in self._phase_rows(rows, "FINAL_COHORT_ADMITTED", "B")
                    if r["cohort"]["execution_manifest_sha256"] == manifest_sha256
                    and any(
                        t["task_id"] == task_id and t["execution_class"] == execution_class
                        for t in r["cohort"]["tasks"]
                    )
                ]
                if len(matches) != 1 or task_id != matches[0]["cohort"]["cohort_id"] + ":" + str(case_id):
                    raise BudgetBlocked("finite_final_task_scope")
            return self._append(
                rows,
                "TASK_ADMITTED",
                "task:" + task_id,
                task_id=task_id,
                manifest_sha256=manifest_sha256,
                case_id=case_id,
                execution_class=execution_class,
                supplement_sha256=self.authorization_sha256,
                supplement_phase=self.phase,
                **(
                    {"reallocation_sha256": digest(reallocation)}
                    if self.phase == "A" and reallocation is not None
                    else {}
                ),
            )

    def check_dispatch(
        self, rows, *, task_id, input_tokens, output_tokens, pilot, judge, price, authorization_lane
    ):
        self._validate_authority(rows)
        matches = [r for r in self._phase_rows(rows, "TASK_ADMITTED", self.phase) if r["task_id"] == task_id]
        if len(matches) != 1 or judge or pilot:
            raise BudgetBlocked("finite_reservation_scope")
        task = matches[0]
        reallocation = self._validate_reallocation(rows)
        if (
            self.phase == "A"
            and reallocation is not None
            and (
                task.get("reallocation_sha256") != digest(reallocation)
                or task["case_id"] != "cw-primary-h3-connect-half-close"
            )
        ):
            raise BudgetBlocked("finite_reallocation_connect_only")
        agent = task["execution_class"] == "AGENT_TOOL_TASK"
        if self.phase == "A" and agent and authorization_lane != "FINITE_TARGETED_AGENT_A":
            raise BudgetBlocked("finite_targeted_agent_lane_required")
        if (not agent and authorization_lane is not None) or (
            self.phase == "B" and authorization_lane is not None
        ):
            raise BudgetBlocked("finite_authorization_lane_invalid")
        if self.phase == "B":
            self._phase_b_gate(rows)
        calls = self._phase_rows(rows, "RESERVED", self.phase)
        combined = self._phase_rows(rows, "RESERVED")
        total = [r for r in rows if r["kind"] == "RESERVED"]
        max_calls, max_input, max_output = (
            (22, 1384000, 45056) if self.phase == "A" else (90, 7912000, 184320)
        )
        per_task = 4 if agent or task["execution_class"] == "MULTI_TURN_RETRIEVAL" else 2
        if task["execution_class"] == "MULTI_TURN_RETRIEVAL":
            per_task = 6
        if (
            input_tokens > (32000 if agent else 100000)
            or output_tokens > 2048
            or sum(r["task_id"] == task_id for r in calls) >= per_task
            or len(calls) + 1 > max_calls
            or len(combined) + 1 > 112
            or sum(r["input_tokens"] for r in calls) + input_tokens > max_input
            or sum(r["output_tokens"] for r in calls) + output_tokens > max_output
            or sum(r["input_tokens"] for r in combined) + input_tokens > 9296000
            or sum(r["output_tokens"] for r in combined) + output_tokens > 229376
            or sum(r["input_tokens"] for r in total) + input_tokens > 42901736
            or sum(r["output_tokens"] for r in total) + output_tokens > self.grant.output_tokens
            or sum(Decimal(r["reserved_yuan"]) for r in combined) + price > Decimal("22.00")
            or (
                self.phase == "A"
                and sum(Decimal(r["reserved_yuan"]) for r in calls) + price > Decimal("3.20")
            )
            or (
                agent
                and sum(r["execution_class"] == "AGENT_TOOL_TASK" for r in calls) + 1
                > (
                    reallocation.agent_provider_calls
                    if self.phase == "A" and reallocation is not None
                    else 12
                    if self.phase == "A"
                    else 16
                )
            )
        ):
            raise BudgetBlocked("finite_budget_exhausted")
        return dict(
            supplement_sha256=self.authorization_sha256,
            supplement_phase=self.phase,
            case_id=task["case_id"],
            execution_class=task["execution_class"],
            authorization_lane="FINITE_TARGETED_AGENT_A"
            if self.phase == "A" and agent
            else "FINITE_CLASSIFIED_SCOPE",
            **(
                {"reallocation_sha256": digest(reallocation)}
                if self.phase == "A" and reallocation is not None
                else {}
            ),
        )

    def reserve_targeted_agent(self, **values):
        if self.phase != "A":
            raise BudgetBlocked("finite_targeted_agent_phase")
        return self.reserve(
            **dict(values, pilot=False, judge=False, authorization_lane="FINITE_TARGETED_AGENT_A")
        )

    def activate_phase_b(self, certificate, *, evidence_path):
        certificate = DevelopmentAcceptance.model_validate(certificate)
        evidence = self._evidence_path(evidence_path)
        if hashlib.sha256(evidence.read_bytes()).hexdigest() != certificate.evidence_sha256:
            raise BudgetBlocked("finite_gate_evidence_identity")
        with self._locked():
            rows = self._rows()
            self._validate_authority(rows)
            if self._phase_rows(rows, "SUPPLEMENT_PHASE_B_ACTIVATED"):
                raise BudgetBlocked("finite_phase_b_already_activated")
            calls = self._phase_rows(rows, "RESERVED", "A")
            states = self._states(rows)
            if (
                not calls
                or any(states[r["call_id"]] != "COMPLETED" for r in calls)
                or not set(certificate.actual_completed_call_ids) <= {r["call_id"] for r in calls}
            ):
                raise BudgetBlocked("finite_gate_requires_actual_complete_phase_a")
            return self._append(
                rows,
                "SUPPLEMENT_PHASE_B_ACTIVATED",
                "finite-phase-b:" + self.authorization.id,
                supplement_sha256=self.authorization_sha256,
                supplement_phase="B",
                certificate=certificate.model_dump(mode="json"),
                evidence_path=str(evidence.relative_to(self.root.parent)),
            )

    def _evidence_path(self, path):
        path = Path(path)
        if not path.is_absolute():
            path = self.root.parent / path
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(self.root.parent):
            raise BudgetBlocked("finite_gate_evidence_path")
        return path.resolve()

    def _phase_b_gate(self, rows):
        gates = self._phase_rows(rows, "SUPPLEMENT_PHASE_B_ACTIVATED")
        if len(gates) != 1:
            raise BudgetBlocked("finite_phase_b_not_eligible")
        gate = gates[0]
        certificate = DevelopmentAcceptance.model_validate(gate["certificate"])
        try:
            evidence = self._evidence_path(gate["evidence_path"])
            if hashlib.sha256(evidence.read_bytes()).hexdigest() != certificate.evidence_sha256:
                raise ValueError("gate_evidence_changed")
        except (OSError, ValueError):
            raise BudgetBlocked("finite_gate_evidence_identity") from None
        return certificate

    def register_final_cohort(self, cohort):
        if self.phase != "B":
            raise BudgetBlocked("finite_final_requires_phase_b")
        cohort = FinalValidationCohort.model_validate(cohort.model_dump(mode="json"))
        expected = {c.case_id: c.execution_class for c in self.authorization.original_cases}
        actual = {t.task_id[len(cohort.cohort_id) + 1 :]: t.execution_class for t in cohort.tasks}
        with self._locked():
            rows = self._rows()
            self._validate_authority(rows)
            gate = self._phase_b_gate(rows)
            if actual != expected or cohort.candidate_sha256 != gate.candidate_sha256:
                raise BudgetBlocked("finite_final_original_scope_or_candidate")
            if self._phase_rows(rows, "FINAL_COHORT_ADMITTED", "B"):
                raise BudgetBlocked("finite_final_one_cohort_only")
            self.check_unresolved(rows)
            if sum(r["kind"] == "TASK_ADMITTED" for r in rows) + 33 > self.grant.logical_tasks:
                raise BudgetBlocked("release_quality_logical_limit")
            return self._append(
                rows,
                "FINAL_COHORT_ADMITTED",
                "final-cohort:" + cohort.cohort_id,
                cohort=cohort.model_dump(mode="json"),
                cohort_sha256=digest(cohort),
                supplement_sha256=self.authorization_sha256,
                supplement_phase="B",
            )

    def reserve_final_agent(self, *, cohort_id, **values):
        if self.phase != "B":
            raise BudgetBlocked("finite_final_requires_phase_b")
        return super().reserve_final_agent(cohort_id=cohort_id, **values)
