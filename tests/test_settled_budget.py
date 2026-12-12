"""Proof-bound completed settlement; unresolved and old-grant protection remain."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget, RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, response_proven


def budget(tmp_path, klass=SettledCampaignBudget):
    now = datetime.now(timezone.utc)
    grant = RecoveryCampaignGrant(
        id="original-synthetic-settlement",
        manifest_sha256="a" * 64,
        owner_request_sha256="b" * 64,
        journal_directory=tmp_path,
        owned_database="cw_conversation_test_" + "a" * 32,
        issued_at=now,
        expires_at=now + timedelta(hours=1),
        rag_calls=2,
        judge_calls=0,
        input_tokens=100_000,
        output_tokens=100_000,
        max_yuan=Decimal(".09"),
        judge_yuan=0,
        pilot_calls=1,
        pilot_yuan=Decimal(".09"),
    )
    return klass(tmp_path, grant)


def reserve(b, identity):
    return b.reserve(
        call_id=identity,
        task_id=identity,
        request_sha256=identity * 64,
        input_tokens=8000,
        output_tokens=8000,
        pilot=False,
    )


def complete(b):
    reserve(b, "a")
    b.transition("a", "DISPATCHED")
    target = b.root / "runs/a/provider/a/output.txt"
    target.parent.mkdir(parents=True)
    target.write_text("original synthetic output", encoding="utf8")
    b.transition(
        "a",
        "COMPLETED",
        response_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        usage={"prompt_tokens": 100, "completion_tokens": 100},
    )
    return target


def test_only_explicit_settled_grant_reuses_proven_unused_hold(tmp_path):
    b = budget(tmp_path)
    complete(b)
    reserve(b, "b")
    assert b.summary()["reserved_yuan"] == "0.16"
    assert Decimal(b.summary()["settled_peak_exposure_yuan"]) == Decimal(".081")
    with pytest.raises(BudgetBlocked):
        reserve(b, "c")


def test_old_grant_stays_nonrefundable(tmp_path):
    b = budget(tmp_path, CampaignBudget)
    complete(b)
    with pytest.raises(BudgetBlocked, match="budget_exhausted"):
        reserve(b, "b")


def test_unknown_retains_full_hold_and_stops_new_dispatch(tmp_path):
    b = budget(tmp_path)
    reserve(b, "a")
    b.transition("a", "DISPATCHED")
    b.transition("a", "UNKNOWN", error_code="synthetic_unknown")
    assert Decimal(b.summary()["settled_peak_exposure_yuan"]) == Decimal(".08")
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        reserve(b, "b")


def test_missing_or_changed_response_cannot_release_money(tmp_path):
    b = budget(tmp_path)
    target = complete(b)
    target.write_text("changed", encoding="utf8")
    with pytest.raises(BudgetBlocked, match="response_identity_not_proven"):
        reserve(b, "b")


def test_legacy_windows_translation_requires_exact_original_event_hash(tmp_path):
    path = tmp_path / "output.txt"
    actual = "original\n中文"
    checksum = hashlib.sha256(actual.encode()).hexdigest()
    path.write_bytes(actual.replace("\n", "\r\n").encode())
    assert not response_proven(path, checksum)
    path.with_name("events.json").write_text(json.dumps([{"text": actual}]), encoding="utf8")
    assert response_proven(path, checksum)
    path.write_bytes(path.read_bytes() + b" ")
    assert not response_proven(path, checksum)
