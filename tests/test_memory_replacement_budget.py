"""A finite research grant cannot be replayed under a second journal name."""

import sys

import pytest

from benchmarks import system_quality


def test_second_campaign_name_is_rejected_before_environment_or_service_access(monkeypatch, tmp_path):
    path = tmp_path / "second-paid-campaign"
    argv = [
        "system_quality",
        "--out",
        str(path),
        "--port",
        "18755",
        "--max-calls",
        "10",
        "--max-yuan",
        "0.80",
        "--resume-from",
        "missing-checkpoint",
        "--memory-replacement-study",
    ]
    for flag in ("--configuration", "--corpus", "--rights", "--tokenizer"):
        argv += [flag, "must-not-be-read"]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="single_authorized_phase"):
        system_quality.main()
    assert not path.exists()
