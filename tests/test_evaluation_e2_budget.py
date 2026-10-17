from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget, CampaignGrant


@pytest.fixture(autouse=True)
def historical_authorization_clock(monkeypatch):
    """Keep this historical grant test deterministic without widening its expiry."""
    import sys

    import citeweave.evaluation.foundation.e2_budget as module

    class HistoricalClock(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls(2026, 10, 16, 12, tzinfo=timezone.utc)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)

    monkeypatch.setattr(module, "datetime", HistoricalClock)
    monkeypatch.setattr(sys.modules[__name__], "datetime", HistoricalClock)


def budget(tmp_path, **changes):
    values = dict(
        id="test",
        journal_directory=tmp_path,
        owned_database="cw_conversation_test_" + "a" * 32,
        manifest_sha256="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        rag_calls=3,
        judge_calls=0,
        input_tokens=100,
        output_tokens=100,
        max_yuan=Decimal("1"),
        judge_yuan=0,
        pilot_calls=2,
        pilot_yuan=Decimal("0.5"),
    )
    values.update(changes)
    return CampaignBudget(tmp_path, CampaignGrant(**values))


def reserve(value, call="one", **changes):
    args = dict(
        call_id=call, task_id="task", request_sha256="b" * 64, input_tokens=30, output_tokens=30, pilot=True
    )
    args.update(changes)
    return value.reserve(**args)


def finish(value, call="one"):
    value.transition(call, "DISPATCHED")
    value.transition(call, "COMPLETED", response_sha256="c" * 64)


def test_recovery_unknown_and_pending_reservations_cannot_redispatch(tmp_path):
    value = budget(tmp_path)
    reserve(value)
    recovered = CampaignBudget(tmp_path, value.grant)
    with pytest.raises(BudgetBlocked, match="unresolved"):
        reserve(recovered, "two")
    recovered.transition("one", "DISPATCHED")
    recovered.transition("one", "UNKNOWN")
    with pytest.raises(BudgetBlocked, match="unresolved"):
        reserve(recovered, "two")
    with pytest.raises(BudgetBlocked, match="duplicate"):
        reserve(recovered)


def test_all_caps_apply_and_known_unsent_does_not_recycle_authority(tmp_path):
    value = budget(tmp_path, rag_calls=2)
    reserve(value)
    value.transition("one", "KNOWN_NOT_SENT")
    reserve(value, "two")
    finish(value, "two")
    with pytest.raises(BudgetBlocked, match="exhausted"):
        reserve(value, "three", pilot=False)
    assert value.summary()["reserved_yuan"] == "0.0006"
    assert value.summary()["rag_calls"] == 2


@pytest.mark.parametrize(
    "changes",
    [
        dict(input_tokens=101),
        dict(output_tokens=101),
        dict(max_yuan=Decimal("0.0001")),
        dict(pilot_yuan=Decimal("0.0001")),
        dict(judge=True),
    ],
)
def test_input_output_cost_and_judge_fail_closed(tmp_path, changes):
    grant_changes = {k: v for k, v in changes.items() if k in {"max_yuan", "pilot_yuan"}}
    call_changes = {k: v for k, v in changes.items() if k not in grant_changes}
    with pytest.raises(BudgetBlocked, match="exhausted"):
        reserve(budget(tmp_path, **grant_changes), **call_changes)


def test_expiry_tampering_partial_write_and_grant_drift_block(tmp_path):
    value = budget(tmp_path, expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    with pytest.raises(BudgetBlocked, match="expired"):
        reserve(value)
    value = budget(tmp_path)
    reserve(value)
    finish(value)
    other = budget(tmp_path, id="different")
    with pytest.raises(BudgetBlocked):
        other.summary()
    value.path.write_bytes(value.path.read_bytes().replace(b'"task"', b'"evil"'))
    with pytest.raises(BudgetBlocked):
        value.summary()
    value.path.write_bytes(b'{"truncated":')
    with pytest.raises(BudgetBlocked, match="incomplete"):
        value.summary()


def test_one_authorization_cannot_restart_counters_in_another_directory(tmp_path):
    value = budget(tmp_path)
    reserve(value)
    finish(value)
    with pytest.raises(BudgetBlocked, match="directory_conflict"):
        CampaignBudget(tmp_path / "fresh-counter", value.grant)
