"""An independent allowance must not silently consume the sealed old slots."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from benchmarks.product_candidate import InteractiveCandidate
from citeweave.conversation_contract import CoreConflict


def test_existing_product_policy_rejects_new_48_after_sealed_277(tmp_path):
    now = datetime.now(timezone.utc)
    path = tmp_path / "test-only-owner.json"
    path.write_text(
        json.dumps(
            dict(
                status="APPROVED",
                id="synthetic-policy-probe-no-provider",
                owner_request_sha256="a" * 64,
                manifest_sha256="b" * 64,
                journal_directory=str(tmp_path),
                issued_at=(now - timedelta(minutes=1)).isoformat(),
                expires_at=(now + timedelta(hours=1)).isoformat(),
                max_calls=48,
                max_yuan="1.50",
            )
        ),
        encoding="utf8",
    )
    study = object.__new__(InteractiveCandidate)
    study.args = SimpleNamespace(authorization=path)
    study.manifest, study.out, study.authority_hash = "b" * 64, tmp_path, None
    study.prior = dict(prior_calls=277, prior_safe_yuan="3.974916")
    with pytest.raises(CoreConflict, match="candidate_original_total_ceiling"):
        study._activate_authority()
    assert not (tmp_path / "grant.json").exists()
    assert not (tmp_path / "campaign-journal.jsonl").exists()


def test_explicit_independent_cw01_grant_cannot_be_reissued(monkeypatch, tmp_path):
    from benchmarks import cw01_closure as cw01

    monkeypatch.setattr(cw01, "CAMPAIGN", tmp_path)
    grant = cw01.independent_grant(
        tmp_path, "cw_conversation_test_" + "a" * 32, "b" * 64, "c" * 64, {"calls": 277}
    )
    assert grant.rag_calls == 48 and grant.max_yuan == 1.50
    before = (tmp_path / "grant.json").read_bytes()
    with pytest.raises(ValueError, match="must_not_be_reissued"):
        cw01.independent_grant(tmp_path, grant.owned_database, "b" * 64, "c" * 64, {"calls": 277})
    assert (tmp_path / "grant.json").read_bytes() == before


def test_independent_cw01_counts_all_positions_and_blocks_unknown(monkeypatch, tmp_path):
    from benchmarks import cw01_closure as cw01
    from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
    from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget

    monkeypatch.setattr(cw01, "CAMPAIGN", tmp_path)
    grant = cw01.independent_grant(
        tmp_path, "cw_conversation_test_" + "a" * 32, "b" * 64, "c" * 64, {"calls": 277}
    )
    budget = SettledCampaignBudget(tmp_path, grant)
    for index in range(48):
        budget.reserve(
            call_id=str(index),
            task_id=str(index),
            request_sha256=f"{index:064x}",
            input_tokens=1,
            output_tokens=1,
            pilot=False,
        )
        budget.transition(str(index), "KNOWN_NOT_SENT")
    with pytest.raises(BudgetBlocked, match="campaign_budget_exhausted"):
        budget.reserve(
            call_id="49", task_id="49", request_sha256="f" * 64, input_tokens=1, output_tokens=1, pilot=False
        )
    assert budget.summary()["reserved_calls"] == 48

    other = tmp_path / "unknown-probe"
    monkeypatch.setattr(cw01, "CAMPAIGN", other)
    grant = cw01.independent_grant(other, grant.owned_database, "b" * 64, "c" * 64, {"calls": 277})
    budget = SettledCampaignBudget(other, grant)
    budget.reserve(
        call_id="1", task_id="1", request_sha256="d" * 64, input_tokens=1, output_tokens=1, pilot=False
    )
    budget.transition("1", "DISPATCHED")
    budget.transition("1", "UNKNOWN")
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        budget.reserve(
            call_id="2", task_id="2", request_sha256="e" * 64, input_tokens=1, output_tokens=1, pilot=False
        )


def test_closed_cw01_cannot_resume_paid_launcher(monkeypatch, tmp_path):
    import sys

    from benchmarks import cw01_closure as cw01

    monkeypatch.setattr(cw01, "CAMPAIGN", tmp_path)
    (tmp_path / "model-dispatch-sealed.json").write_text("{}", encoding="utf8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "cw01",
            "--configuration",
            "never-read",
            "--tokenizer",
            "never-read",
            "--owner-request",
            "never-read",
            "--resume-launcher",
        ],
    )
    with pytest.raises(ValueError, match="closed_no_paid_resume"):
        cw01.main()
