"""Synthetic append-only financial boundary fixtures; no Provider or real ledger."""

import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from test_release_quality_authority import grant, isolate_unknowns

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
from citeweave.evaluation.foundation.release_authority import ReleaseQualityBudget
from citeweave.evaluation.foundation.release_validation import FinalCohortTask, FinalValidationCohort
from citeweave.evaluation.foundation.supplemental_authority import (
    A_CASES,
    AuthorizedCase,
    DevelopmentAcceptance,
    FiniteReleaseAuthorization,
    PhaseAReallocation,
    SupplementalReleaseBudget,
)


def original_cases():
    cases = [AuthorizedCase(case_id=k, execution_class=v[0]) for k, v in A_CASES.items()]
    for kind, target in dict(
        SINGLE_TURN_RETRIEVAL=24, MULTI_TURN_RETRIEVAL=4, AGENT_TOOL_TASK=4, SOURCE_VERSION_GOVERNANCE=1
    ).items():
        for i in range(target - sum(c.execution_class == kind for c in cases)):
            cases.append(AuthorizedCase(case_id="synthetic-" + kind + str(i), execution_class=kind))
    return tuple(cases)


def fixture(root, *, pilot_history=0, unknown=True, historical_cohort=False):
    now = datetime.now(timezone.utc)
    old = grant(root, issued_at=now - timedelta(days=8), expires_at=now - timedelta(days=1))
    base = ReleaseQualityBudget(root, old)
    # Historical states are authored fixtures rather than dispatching through an
    # expired grant. Their exact prefix must survive the new authorization.
    with base._locked():
        rows = []
        for i in range(pilot_history + int(unknown)):
            task = "old-task-" + str(i)
            rows.append(
                base._append(rows, "TASK_ADMITTED", "task:" + task, task_id=task, manifest_sha256="a" * 64)
            )
            rows.append(
                base._append(
                    rows,
                    "RESERVED",
                    "old-" + str(i),
                    task_id=task,
                    request_sha256="b" * 64,
                    input_tokens=100,
                    output_tokens=100,
                    pilot=i < pilot_history,
                    judge=False,
                    reserved_yuan="0.001",
                )
            )
            rows.append(base._append(rows, "UNKNOWN" if i == pilot_history else "COMPLETED", "old-" + str(i)))
    if historical_cohort:
        cohort = FinalValidationCohort(
            cohort_id="old-original",
            candidate_sha256="a" * 64,
            execution_manifest_sha256="c" * 64,
            tasks=tuple(
                FinalCohortTask(task_id="old-original:" + c.case_id, execution_class=c.execution_class)
                for c in original_cases()
            ),
        )
        with base._locked():
            rows = base._rows()
            base._append(
                rows,
                "FINAL_COHORT_ADMITTED",
                "final-cohort:old-original",
                cohort=cohort.model_dump(mode="json"),
                cohort_sha256=digest(cohort),
            )
    isolate_unknowns(base, approved_at=(old.expires_at - timedelta(hours=1)).isoformat())
    before = base.path.read_bytes() if base.path.exists() else b""
    rows = base.evidence()
    approved = now - timedelta(minutes=1)
    expires = approved + timedelta(hours=47, minutes=55)
    receipt = dict(
        origin="DIRECT_OWNER_REPLY_TO_ASYNC_QUESTION",
        answer="批准分阶段 A+B（建议）",
        first_clock_observed_after_reply_utc=approved.isoformat(),
        conservative_new_window_end_utc=expires.isoformat(),
        human_quality_acceptance=False,
        independent_test_or_publication_authorized=False,
    )
    data = (json.dumps(receipt, ensure_ascii=False) + "\n").encode()
    (root / "finite-owner-request.txt").write_bytes(data)
    auth = FiniteReleaseAuthorization(
        id="focused-test",
        original_grant_sha256=digest(old),
        owner_request_sha256=hashlib.sha256(data).hexdigest(),
        checkpoint_rows=len(rows),
        checkpoint_sha256=rows[-1]["sha256"] if rows else "0" * 64,
        approved_at=approved,
        expires_at=expires,
        original_cases=original_cases(),
    )
    (root / "finite-authorization-v1.json").write_text(auth.model_dump_json(), encoding="utf8")
    return SupplementalReleaseBudget(root, old), base, auth, before


def admit(budget, case="cw-primary-quic-pto-calculation", identity="new", **changes):
    args = dict(manifest_sha256="c" * 64, case_id=case, execution_class=A_CASES[case][0])
    args.update(changes)
    return budget.admit_task(identity, **args)


def reserve(budget, call="new-call", task="new", **changes):
    args = dict(
        call_id=call, task_id=task, request_sha256="d" * 64, input_tokens=100, output_tokens=100, pilot=False
    )
    args.update(changes)
    return budget.reserve(**args)


def complete(budget, call):
    budget.transition(call, "DISPATCHED")
    budget.transition(call, "COMPLETED", response_sha256="e" * 64)


def test_separate_window_keeps_original_grant_and_entire_unknown_prefix(tmp_path):
    budget, old, auth, before = fixture(tmp_path)
    original_grant = old.grant.model_dump_json()
    with pytest.raises(BudgetBlocked, match="expired"):
        old.require_dispatchable()
    budget.require_dispatchable()
    assert budget.dispatch_limits.expires_at == auth.expires_at
    assert budget.dispatch_limits.rag_calls == 1270
    assert budget.grant.model_dump_json() == original_grant
    admit(budget)
    row = reserve(budget)
    assert row["pilot"] is False and row["supplement_phase"] == "A"
    assert row["grant_sha256"] == digest(old.grant)
    assert budget.path.read_bytes().startswith(before)
    assert old.summary()["states"]["old-0"] == "UNKNOWN"
    assert old.summary()["rag_calls"] == 2
    assert old.grant.expires_at < auth.approved_at


@pytest.mark.parametrize("fault", ["checkpoint", "grant", "owner", "source", "window"])
def test_bad_binding_fails_without_journal_append(tmp_path, fault):
    budget, _, auth, before = fixture(tmp_path)
    path = tmp_path / "finite-authorization-v1.json"
    value = json.loads(path.read_text())
    if fault == "source":
        (tmp_path / "finite-owner-request.txt").write_text("{}", encoding="utf8")
    elif fault == "window":
        value["expires_at"] = (auth.approved_at + timedelta(hours=48, seconds=1)).isoformat()
    else:
        value[
            {
                "checkpoint": "checkpoint_sha256",
                "grant": "original_grant_sha256",
                "owner": "owner_request_sha256",
            }[fault]
        ] = "f" * 64
    path.write_text(json.dumps(value), encoding="utf8")
    with pytest.raises(BudgetBlocked, match="finite_authorization_invalid"):
        SupplementalReleaseBudget(tmp_path, budget.grant)
    assert budget.path.read_bytes() == before


def test_scope_classification_repeats_and_reconnect_are_not_reset(tmp_path):
    budget, _, _, _ = fixture(tmp_path)
    with pytest.raises(BudgetBlocked, match="scope"):
        admit(budget, execution_class="AGENT_TOOL_TASK")
    with pytest.raises(BudgetBlocked, match="scope"):
        budget.admit_task(
            "wrong", manifest_sha256="c" * 64, case_id="unrelated", execution_class="SINGLE_TURN_RETRIEVAL"
        )
    admit(budget, identity="first")
    admit(budget, identity="second")
    restored = SupplementalReleaseBudget(tmp_path, budget.grant)
    with pytest.raises(BudgetBlocked, match="repeat_limit"):
        admit(restored, identity="third")
    with pytest.raises(BudgetBlocked, match="already_admitted"):
        admit(restored, identity="first")


@pytest.mark.parametrize("fault", ["identity", "classification"])
def test_original_cases_are_bound_to_the_last_pre_amendment_full_cohort(tmp_path, fault):
    budget, _, _, before = fixture(tmp_path, historical_cohort=True)
    path = tmp_path / "finite-authorization-v1.json"
    value = json.loads(path.read_text())
    single = next(c for c in value["original_cases"] if c["case_id"].startswith("synthetic-SINGLE"))
    if fault == "identity":
        single["case_id"] = "new-unapproved-question"
    else:
        multi = next(c for c in value["original_cases"] if c["execution_class"] == "MULTI_TURN_RETRIEVAL")
        single["execution_class"], multi["execution_class"] = (
            multi["execution_class"],
            single["execution_class"],
        )
    path.write_text(json.dumps(value), encoding="utf8")
    with pytest.raises(BudgetBlocked, match="finite_authorization_invalid"):
        SupplementalReleaseBudget(tmp_path, budget.grant)
    assert budget.path.read_bytes() == before


def test_old_unknown_task_or_body_is_never_replayed(tmp_path):
    budget, _, _, _ = fixture(tmp_path)
    with pytest.raises(BudgetBlocked, match="already_admitted"):
        admit(budget, identity="old-task-0")
    admit(budget)
    with pytest.raises(BudgetBlocked, match="unknown_request_replay"):
        reserve(budget, request_sha256="b" * 64)


def test_targeted_agent_allowance_is_explicit_and_does_not_reclassify_or_reset_pilot(tmp_path):
    budget, old, _, _ = fixture(tmp_path, pilot_history=48)
    case = "cw-primary-h3-connect-half-close"
    admit(budget, case, "connect1")
    with pytest.raises(BudgetBlocked, match="lane_required"):
        reserve(budget, task="connect1")
    for task, case in [
        ("connect1", case),
        ("connect2", case),
        ("persistent", "cw-primary-quic-persistent-congestion"),
    ]:
        if task != "connect1":
            admit(budget, case, task)
        for i in range(4):
            call = task + str(i)
            row = budget.reserve_targeted_agent(
                call_id=call, task_id=task, request_sha256="d" * 64, input_tokens=32000, output_tokens=2048
            )
            assert row["execution_class"] == "AGENT_TOOL_TASK" and row["pilot"] is False
            assert row["authorization_lane"] == "FINITE_TARGETED_AGENT_A"
            complete(budget, call)
    with pytest.raises(BudgetBlocked, match="finite_budget_exhausted"):
        budget.reserve_targeted_agent(
            call_id="over", task_id="persistent", request_sha256="d" * 64, input_tokens=100, output_tokens=100
        )
    assert sum(r["kind"] == "RESERVED" and r["pilot"] for r in old.evidence()) == 48
    assert (
        sum(
            r["kind"] == "RESERVED" and r.get("authorization_lane") == "FINITE_TARGETED_AGENT_A"
            for r in old.evidence()
        )
        == 12
    )


@pytest.mark.parametrize(
    "changes", [dict(input_tokens=100001), dict(output_tokens=2049), dict(judge=True), dict(pilot=True)]
)
def test_new_per_call_bounds_judge_and_pilot_remain_closed(tmp_path, changes):
    budget, _, _, _ = fixture(tmp_path)
    admit(budget)
    with pytest.raises(BudgetBlocked, match="finite_"):
        reserve(budget, **changes)


def test_reserved_money_not_actual_billing_controls_phase_ceiling(tmp_path):
    budget, _, _, _ = fixture(tmp_path)
    admit(budget, identity="seed")
    with budget._locked():
        rows = budget._rows()
        rows.append(
            budget._append(
                rows,
                "RESERVED",
                "seed-call",
                task_id="seed",
                request_sha256="e" * 64,
                input_tokens=1,
                output_tokens=1,
                pilot=False,
                judge=False,
                reserved_yuan="3.19",
                supplement_sha256=budget.authorization_sha256,
                supplement_phase="A",
                case_id="cw-primary-quic-pto-calculation",
                execution_class="SINGLE_TURN_RETRIEVAL",
            )
        )
        budget._append(rows, "COMPLETED", "seed-call")
    admit(budget)
    with pytest.raises(BudgetBlocked, match="finite_budget_exhausted"):
        reserve(budget, input_tokens=100000, output_tokens=2048)


def gate_and_cohort(budget, tmp_path):
    admit(budget)
    reserve(budget)
    complete(budget, "new-call")
    evidence = tmp_path / "actual-assessment.json"
    evidence.write_bytes(b"SYNTHETIC COMPLETED-OUTPUT ASSESSMENT FIXTURE; NOT REAL HUMAN")
    gate = DevelopmentAcceptance(
        candidate_sha256="f" * 64,
        evidence_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest(),
        actual_completed_call_ids=("new-call",),
        net_task_pass_gain=1,
        source_prerequisites_complete=True,
    )
    budget.activate_phase_b(gate, evidence_path=evidence)
    cohort = FinalValidationCohort(
        cohort_id="focused-b",
        candidate_sha256="f" * 64,
        execution_manifest_sha256="c" * 64,
        tasks=tuple(
            FinalCohortTask(task_id="focused-b:" + c.case_id, execution_class=c.execution_class)
            for c in budget.authorization.original_cases
        ),
    )
    return gate, cohort, evidence


def test_phase_b_requires_actual_completed_phase_a_and_same_candidate_evidence(tmp_path):
    budget, old, _, _ = fixture(tmp_path)
    phase_b = SupplementalReleaseBudget(tmp_path, budget.grant, phase="B")
    with pytest.raises(BudgetBlocked, match="not_eligible"):
        phase_b.require_dispatchable()
    gate, cohort, evidence = gate_and_cohort(budget, tmp_path)
    row = phase_b.register_final_cohort(cohort)
    assert row["supplement_phase"] == "B"
    case = next(c for c in budget.authorization.original_cases if c.execution_class == "AGENT_TOOL_TASK")
    task = cohort.cohort_id + ":" + case.case_id
    phase_b.admit_task(
        task, manifest_sha256="c" * 64, case_id=case.case_id, execution_class=case.execution_class
    )
    row = phase_b.reserve_final_agent(
        cohort_id=cohort.cohort_id,
        call_id="b-agent",
        task_id=task,
        request_sha256="d" * 64,
        input_tokens=32000,
        output_tokens=2048,
    )
    assert row["pilot"] is False and row["execution_class"] == "AGENT_TOOL_TASK"
    assert old.summary()["states"].get("finite-phase-b:focused-test") is None
    complete(phase_b, "b-agent")
    with pytest.raises(BudgetBlocked, match="one_cohort"):
        phase_b.register_final_cohort(
            cohort.model_copy(
                update={
                    "cohort_id": "other",
                    "tasks": tuple(
                        t.model_copy(update={"task_id": "other:" + t.task_id.split(":", 1)[1]})
                        for t in cohort.tasks
                    ),
                }
            )
        )
    evidence.write_bytes(b"CHANGED AFTER GATE")
    with pytest.raises(BudgetBlocked, match="evidence_identity"):
        phase_b.require_dispatchable()


def test_phase_b_cannot_activate_from_unknown_or_claim_formal_human_success(tmp_path):
    budget, _, _, _ = fixture(tmp_path)
    admit(budget)
    reserve(budget)
    budget.transition("new-call", "DISPATCHED")
    budget.transition("new-call", "UNKNOWN")
    evidence = tmp_path / "assessment.json"
    evidence.write_bytes(b"fixture")
    values = dict(
        candidate_sha256="f" * 64,
        evidence_sha256=hashlib.sha256(b"fixture").hexdigest(),
        actual_completed_call_ids=("new-call",),
        net_task_pass_gain=1,
        source_prerequisites_complete=True,
    )
    with pytest.raises(BudgetBlocked, match="requires_actual_complete"):
        budget.activate_phase_b(values, evidence_path=evidence)
    with pytest.raises(ValidationError):
        DevelopmentAcceptance(**dict(values, human="PASS"))


def reallocation_fixture(root, *, pending_last=False):
    budget, old, auth, _ = fixture(root, pilot_history=48)
    for identity, case in [
        ("connect1", "cw-primary-h3-connect-half-close"),
        ("connect2", "cw-primary-h3-connect-half-close"),
        ("persistent", "cw-primary-quic-persistent-congestion"),
        ("goaway", "cw-primary-h3-goaway-retry"),
        ("postauth", "cw-primary-quic-post-handshake-auth"),
        ("mss", "cw-primary-tcp-effective-mss"),
    ]:
        admit(budget, case, identity)
        agent = A_CASES[case][0] == "AGENT_TOOL_TASK"
        for i in range(4 if agent else 2):
            call = identity + str(i)
            args = dict(
                call_id=call,
                task_id=identity,
                request_sha256="d" * 64,
                input_tokens=32000 if agent else 100000,
                output_tokens=2048,
            )
            if agent:
                budget.reserve_targeted_agent(**args)
            else:
                budget.reserve(**args, pilot=False)
            if not (pending_last and identity == "mss" and i == 1):
                complete(budget, call)
    rows = budget.evidence()
    prefix = budget.path.read_bytes()
    approved = datetime.now(timezone.utc)
    request = dict(
        origin="DIRECT_OWNER_REPLY_TO_ASYNC_QUESTION",
        answer="批准一次新 CONNECT 验证（建议）",
        first_clock_observed_after_reply_utc=approved.isoformat(),
    )
    raw = (json.dumps(request, ensure_ascii=False) + "\n").encode()
    (root / "phase-a-reallocation-owner-request.json").write_bytes(raw)
    value = PhaseAReallocation(
        finite_authorization_sha256=digest(auth),
        owner_request_sha256=hashlib.sha256(raw).hexdigest(),
        checkpoint_rows=len(rows),
        checkpoint_sha256=rows[-1]["sha256"],
        approved_at=approved,
    )
    path = root / "phase-a-reallocation-v1.json"
    path.write_text(value.model_dump_json(), encoding="utf8")
    return budget, old, value, prefix


def test_reallocation_opens_only_one_connect_and_keeps_total_pilot_and_history(tmp_path):
    before_budget, old, value, prefix = reallocation_fixture(tmp_path)
    with pytest.raises(BudgetBlocked, match="reallocation_changed"):
        before_budget.require_dispatchable()
    budget = SupplementalReleaseBudget(tmp_path, old.grant)
    limits = budget.phase_a_limits
    assert limits["agent_calls"] == 16 and limits["calls"] == 22 and limits["max_yuan"] == "3.20"
    assert limits["new_pto_admissions"] is False
    with pytest.raises(BudgetBlocked, match="connect_only"):
        admit(budget, identity="not-new-pto")
    with pytest.raises(BudgetBlocked, match="connect_only"):
        reserve(budget, call="old-extra", task="mss")
    row = admit(budget, "cw-primary-h3-connect-half-close", "connect3")
    assert row["reallocation_sha256"] == digest(value)
    for i in range(4):
        call = "connect3-" + str(i)
        row = budget.reserve_targeted_agent(
            call_id=call, task_id="connect3", request_sha256="e" * 64, input_tokens=32000, output_tokens=2048
        )
        assert row["reallocation_sha256"] == digest(value)
        assert row["supplement_sha256"] == before_budget.authorization_sha256
        assert row["execution_class"] == "AGENT_TOOL_TASK" and row["pilot"] is False
        complete(budget, call)
    assert budget.path.read_bytes().startswith(prefix)
    assert sum(r["kind"] == "RESERVED" and r["pilot"] for r in old.evidence()) == 48
    assert len(budget._phase_rows(budget.evidence(), "RESERVED", "A")) == 22
    with pytest.raises(BudgetBlocked, match="repeat_limit"):
        admit(budget, "cw-primary-h3-connect-half-close", "connect4")
    with pytest.raises(BudgetBlocked, match="budget_exhausted"):
        budget.reserve_targeted_agent(
            call_id="connect3-extra",
            task_id="connect3",
            request_sha256="e" * 64,
            input_tokens=1,
            output_tokens=1,
        )


@pytest.mark.parametrize("fault", ["owner", "answer", "checkpoint", "finite", "future", "expiry", "unsafe"])
def test_reallocation_invalid_binding_never_appends_or_changes_old_limits(tmp_path, fault):
    budget, old, value, before = reallocation_fixture(tmp_path)
    path = tmp_path / "phase-a-reallocation-v1.json"
    data = json.loads(path.read_text())
    if fault == "owner":
        data["owner_request_sha256"] = "f" * 64
    elif fault == "answer":
        receipt = tmp_path / "phase-a-reallocation-owner-request.json"
        raw = json.loads(receipt.read_text(encoding="utf8"))
        raw["answer"] = "同意无限继续"
        payload = json.dumps(raw).encode()
        receipt.write_bytes(payload)
        data["owner_request_sha256"] = hashlib.sha256(payload).hexdigest()
    elif fault == "checkpoint":
        data["checkpoint_sha256"] = "f" * 64
    elif fault == "finite":
        data["finite_authorization_sha256"] = "f" * 64
    elif fault in {"future", "expiry"}:
        approved = (
            datetime.now(timezone.utc) + timedelta(hours=1)
            if fault == "future"
            else budget.authorization.expires_at
        )
        data["approved_at"] = approved.isoformat()
    else:
        data["agent_provider_calls"] = 17
    path.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(BudgetBlocked, match="reallocation_invalid"):
        SupplementalReleaseBudget(tmp_path, old.grant)
    assert old.path.read_bytes() == before
    assert old.grant.pilot_calls == 48 and old.grant.rag_calls == 1200


def test_reallocation_checkpoint_cannot_admit_unknown_or_unfinished_call(tmp_path):
    budget, old, _, before = reallocation_fixture(tmp_path, pending_last=True)
    with pytest.raises(BudgetBlocked, match="reallocation_invalid"):
        SupplementalReleaseBudget(tmp_path, old.grant)
    assert budget.path.read_bytes() == before


def test_reallocation_immutable_after_new_admission_and_missing_receipt_cannot_erase_it(tmp_path):
    _, old, _, _ = reallocation_fixture(tmp_path)
    budget = SupplementalReleaseBudget(tmp_path, old.grant)
    admit(budget, "cw-primary-h3-connect-half-close", "connect3")
    before = budget.path.read_bytes()
    (tmp_path / "phase-a-reallocation-v1.json").unlink()
    (tmp_path / "phase-a-reallocation-owner-request.json").unlink()
    with pytest.raises(BudgetBlocked, match="reallocation_invalid"):
        budget.require_dispatchable()
    assert budget.path.read_bytes() == before
