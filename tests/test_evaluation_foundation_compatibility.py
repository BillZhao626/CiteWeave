"""Legacy adapters add metadata without rewriting or promoting historical evidence."""

from collections import Counter
from pathlib import Path

import pytest

from citeweave.evaluation.foundation.compatibility import load_legacy

ROOT = Path(__file__).resolve().parents[1]


def test_public_holdout_is_exposed_regression_not_new_confirmation():
    bundle = load_legacy("public-protocols-holdout-v1")
    assert len(bundle.dataset.tasks) == 24
    assert bundle.dataset.exposure == "PUBLIC"
    assert {t.split for t in bundle.dataset.tasks} == {"Regression"}
    assert {g.status for g in bundle.gold} == {"PROVISIONAL"}


def test_telecom_counts_and_original_alternative_support_groups_preserved():
    bundle = load_legacy("citeweave-public-telecom-eval-v1")
    assert Counter(t.split for t in bundle.dataset.tasks) == {
        "Development": 32,
        "Regression": 24,
        "Challenge": 16,
    }
    assert bundle.support_payload["cw-telecom-001"]["support_groups"][0]["alternatives"]
    assert all(g.status == "PROVISIONAL" for g in bundle.gold)


def test_dev_proposal_does_not_auto_become_human_gold():
    bundle = load_legacy("citeweave-v02a-development-v3")
    assert len(bundle.dataset.tasks) == 12
    assert len({t.family_id for t in bundle.dataset.tasks}) == 6
    assert bundle.dataset.gold_status == "PROVISIONAL"
    assert bundle.dataset.exposure == "DEVELOPMENT_EXPOSED"
    assert all(g.status == "PROVISIONAL" for g in bundle.gold)


def test_allowlisted_legacy_adapters_preserve_original_bytes():
    ids = (
        "public-standards-v1",
        "public-protocols-holdout-v1",
        "citeweave-public-telecom-eval-v1",
        "citeweave-v02a-development-v3",
    )
    before = {name: (ROOT / "evals" / (name + ".json")).read_bytes() for name in ids}
    for name in ids:
        assert load_legacy(name).dataset.legacy.sha256
    assert before == {name: (ROOT / "evals" / (name + ".json")).read_bytes() for name in ids}


def test_adapter_cannot_discover_or_load_sealed_resource():
    with pytest.raises(ValueError, match="legacy_dataset_not_allowlisted"):
        load_legacy("sealed-owner-material")
