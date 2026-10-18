"""Explicit delta scope cannot silently accept an empty or missing execution."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_quality_review as review


@pytest.mark.parametrize("names", [[], ["same", "same"]])
def test_empty_or_duplicate_execution_selection_is_rejected_before_export(monkeypatch, tmp_path, names):
    monkeypatch.setattr(review, "RUN", tmp_path)
    with pytest.raises(ValueError, match="explicit_unique_execution_delta_required"):
        review.collect_release_records(execution_names=names)
    assert list(tmp_path.iterdir()) == []


def test_missing_manifest_cannot_produce_a_smaller_accepted_only_delta(monkeypatch, tmp_path):
    monkeypatch.setattr(review, "RUN", tmp_path)
    (tmp_path / "actual-generation").mkdir()
    with pytest.raises(ValueError, match="execution_delta_manifest_missing"):
        review.collect_release_records(execution_names=["actual-generation"])
    assert list((tmp_path / "actual-generation").iterdir()) == []
