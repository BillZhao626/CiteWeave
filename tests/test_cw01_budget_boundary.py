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
