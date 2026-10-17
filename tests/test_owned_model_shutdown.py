"""PID reuse controls use authored processes and never stop real services."""

import hashlib
import runpy
from pathlib import Path

import psutil
import pytest

targets = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/real_e2e_environment.py"))[
    "owned_model_targets"
]


class Process:
    def __init__(self, pid, created=10, command="owned-model"):
        self.pid, self.created, self.command = pid, created, command

    def create_time(self):
        return self.created

    def cmdline(self):
        return [self.command]


def receipt(pid, created=10):
    return dict(
        processes=[
            dict(pid=pid, create_time=created, command_sha256=hashlib.sha256(b"owned-model").hexdigest())
        ]
    )


def test_retired_reused_pid_untouched_and_current_model_selected():
    models, seen = targets(
        [(False, receipt(1)), (True, receipt(2))], process=lambda pid: Process(pid, 20 if pid == 1 else 10)
    )
    assert [p.pid for p in models] == [2]
    assert seen[0]["status"] == "RETIRED_PID_REUSED_UNTOUCHED"


def test_current_pid_identity_mismatch_fails_before_any_termination():
    with pytest.raises(ValueError, match="current_owned_model_identity_mismatch"):
        targets([(True, receipt(1))], process=lambda pid: Process(pid, command="other"))


def test_missing_model_and_duplicate_receipts_are_explicit_and_deduplicated():
    def absent(pid):
        raise psutil.NoSuchProcess(pid)

    models, seen = targets([(True, receipt(1))], process=absent)
    assert not models and seen[0]["status"] == "ABSENT"
    models, _ = targets([(False, receipt(1)), (True, receipt(1))], process=Process)
    assert len(models) == 1
