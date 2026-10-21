"""Finite new authority cannot reset admissions, UNKNOWNs or old grants."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget, RecoveryCampaignGrant
from citeweave.evaluation.foundation.release_authority import ReleaseQualityBudget, ReleaseQualityGrant


def grant(root, **changes):
    now = datetime.now(timezone.utc)
    return ReleaseQualityGrant(
        **dict(
            dict(
                id="new-independent-authority",
                manifest_sha256="1" * 64,
                owner_request_sha256="2" * 64,
                journal_directory=root,
                owned_database="cw_conversation_test_" + "a" * 32,
                issued_at=now,
                expires_at=now + timedelta(days=7),
                rag_calls=1200,
                judge_calls=200,
                logical_tasks=500,
                requests_per_task=8,
                input_tokens=40_000_000,
                output_tokens=4_000_000,
                max_yuan=Decimal(200),
                judge_yuan=Decimal(20),
                pilot_calls=48,
                pilot_yuan=Decimal(10),
            ),
            **changes,
        )
    )


def reserve(budget, call, task="candidate:task", judge=False):
    return budget.reserve(
        call_id=call,
        task_id=task,
        request_sha256="3" * 64,
        input_tokens=100,
        output_tokens=100,
        pilot=False,
        judge=judge,
    )


def test_admissions_and_stricter_per_task_limit_survive_reconnection(tmp_path):
    authority = grant(tmp_path, logical_tasks=1, requests_per_task=2)
    budget = ReleaseQualityBudget(tmp_path, authority)
    with pytest.raises(BudgetBlocked, match="not_admitted"):
        reserve(budget, "unadmitted")
    budget.admit_task("candidate:task", manifest_sha256="4" * 64)
    for call in ("first", "second"):
        reserve(budget, call)
        budget.transition(call, "KNOWN_NOT_SENT")
    restored = ReleaseQualityBudget(tmp_path, authority)
    with pytest.raises(BudgetBlocked, match="already_admitted"):
        restored.admit_task("candidate:task", manifest_sha256="4" * 64)
    with pytest.raises(BudgetBlocked, match="logical_limit"):
        restored.admit_task("other:task", manifest_sha256="5" * 64)
    with pytest.raises(BudgetBlocked, match="per_task_limit"):
        reserve(restored, "third")
    assert restored.summary()["rag_calls"] == 2
    assert len([r for r in restored.evidence() if r["kind"] == "TASK_ADMITTED"]) == 1


def test_unknown_blocks_even_other_candidate_and_judge(tmp_path):
    authority = grant(tmp_path)
    budget = ReleaseQualityBudget(tmp_path, authority)
    budget.admit_task("candidate:task", manifest_sha256="4" * 64)
    reserve(budget, "unknown")
    budget.transition("unknown", "DISPATCHED")
    budget.transition("unknown", "UNKNOWN")
    restored = ReleaseQualityBudget(tmp_path, authority)
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        reserve(restored, "judge", judge=True)
    assert restored.summary()["reserved_calls"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        dict(rag_calls=1201),
        dict(judge_calls=201),
        dict(logical_tasks=501),
        dict(max_yuan=201),
        dict(requests_per_task=9),
    ],
)
def test_owner_and_existing_narrower_limits_cannot_expand(tmp_path, changes):
    with pytest.raises(ValidationError):
        grant(tmp_path, **changes)


def test_new_authority_does_not_relax_old_window(tmp_path):
    current = grant(tmp_path)
    with pytest.raises(ValidationError):
        grant(
            tmp_path, expires_at=current.issued_at + timedelta(days=7, seconds=1), issued_at=current.issued_at
        )
    old = current.model_dump(exclude={"authority_revision", "logical_tasks", "requests_per_task"})
    old.update(rag_calls=300, judge_calls=60, max_yuan=50)
    with pytest.raises(ValidationError, match="window_exceeded"):
        RecoveryCampaignGrant.model_validate(old)


def isolate_unknowns(budget, **changes):
    request = b"SYNTHETIC OWNER: retain unknown calls and caps; allow independent new requests only."
    (budget.root / "unknown-isolation-owner-request.txt").write_bytes(request)
    values = dict(
        revision="independent-unknown-v1",
        grant_sha256=digest(budget.grant),
        owner_request_sha256=hashlib.sha256(request).hexdigest(),
        approved_at=datetime.now(timezone.utc).isoformat(),
    )
    values.update(changes)
    (budget.root / "unknown-isolation-authorization.json").write_text(json.dumps(values), encoding="utf8")


def unknown_budget(tmp_path, **caps):
    budget = ReleaseQualityBudget(tmp_path, grant(tmp_path, **caps))
    budget.admit_task("old:task", manifest_sha256="4" * 64)
    budget.reserve(
        call_id="old",
        task_id="old:task",
        request_sha256="3" * 64,
        input_tokens=100,
        output_tokens=100,
        pilot=False,
    )
    budget.transition("old", "DISPATCHED")
    budget.transition("old", "UNKNOWN")
    return budget


def independent_reservation(budget, *, call="new", task="new:task", request="5" * 64):
    if not any(row["kind"] == "TASK_ADMITTED" and row["task_id"] == task for row in budget.evidence()):
        budget.admit_task(task, manifest_sha256="6" * 64)
    return budget.reserve(
        call_id=call,
        task_id=task,
        request_sha256=request,
        input_tokens=100,
        output_tokens=100,
        pilot=False,
    )


def test_explicit_isolation_preserves_unknown_prefix_and_all_occupied_counters(tmp_path):
    budget = unknown_budget(tmp_path)
    before = budget.path.read_bytes()
    previous = budget.summary()
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        budget.require_dispatchable()
    isolate_unknowns(budget)
    assert budget.independent_unknown_enabled is True
    budget.require_dispatchable()
    assert budget.path.read_bytes() == before
    independent_reservation(budget)
    current = budget.summary()
    assert budget.path.read_bytes().startswith(before)
    assert current["states"]["old"] == "UNKNOWN"
    assert current["rag_calls"] == previous["rag_calls"] + 1
    assert Decimal(current["reserved_yuan"]) == 2 * Decimal(previous["reserved_yuan"])
    assert len([r for r in budget.evidence() if r["kind"] == "TASK_ADMITTED"]) == 2
    # The amendment never authorizes overlapping live sends.
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        budget.require_dispatchable()
    budget.transition("new", "DISPATCHED")
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        independent_reservation(budget, call="live-overlap", task="other:task", request="7" * 64)
    budget.transition("new", "UNKNOWN")
    budget.require_dispatchable()
    independent_reservation(budget, call="third", task="third:task", request="8" * 64)
    assert budget.summary()["rag_calls"] == 3
    assert budget.summary()["states"]["new"] == "UNKNOWN"


@pytest.mark.parametrize(
    "changes,error",
    [
        (dict(call="old"), "duplicate_call"),
        (dict(task="old:task"), "unknown_request_replay"),
        (dict(request="3" * 64), "unknown_request_replay"),
    ],
)
def test_isolation_cannot_disguise_unknown_retry_with_a_fresh_call_id(tmp_path, changes, error):
    budget = unknown_budget(tmp_path)
    isolate_unknowns(budget)
    with pytest.raises(BudgetBlocked, match=error):
        independent_reservation(budget, **changes)
    assert budget.summary()["reserved_calls"] == 1


def test_old_campaign_and_unamended_release_keep_the_original_global_gate(tmp_path):
    budget = unknown_budget(tmp_path)
    assert budget.independent_unknown_enabled is False
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        independent_reservation(budget)
    isolate_unknowns(budget)
    historical = CampaignBudget(tmp_path, budget.grant)
    assert historical.independent_unknown_enabled is False
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        historical.require_dispatchable()


@pytest.mark.parametrize("caps", [dict(rag_calls=1), dict(max_yuan=Decimal("0.001"))])
def test_isolated_unknown_still_consumes_hard_authority(tmp_path, caps):
    budget = unknown_budget(tmp_path, **caps)
    isolate_unknowns(budget)
    with pytest.raises(BudgetBlocked, match="budget_exhausted"):
        independent_reservation(budget)


@pytest.mark.parametrize(
    "changes",
    [
        dict(grant_sha256="0" * 64),
        dict(owner_request_sha256="0" * 64),
        dict(approved_at=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat()),
        dict(extra_permission=True),
    ],
)
def test_amendment_cannot_drift_to_another_grant_source_or_future_authority(tmp_path, changes):
    budget = unknown_budget(tmp_path)
    isolate_unknowns(budget, **changes)
    with pytest.raises(BudgetBlocked, match="unknown_authorization_invalid"):
        budget.require_dispatchable()
    assert budget.summary()["reserved_calls"] == 1
