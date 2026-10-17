"""Finite new authority cannot reset admissions, UNKNOWNs or old grants."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, RecoveryCampaignGrant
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
