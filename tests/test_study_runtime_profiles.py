"""Verify the constructed RuntimePolicy, not the study's display arm name."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from benchmarks import memory_study
from citeweave.conversation_contract import Admission, Scope


@pytest.mark.parametrize(
    "arm,expected",
    [("D", "lexical-v1"), ("candidate", "lexical-v1"), ("A", "current-v1"), ("E", "current-v1")],
)
def test_execution_passes_effective_recall_policy_and_records_it(monkeypatch, tmp_path, arm, expected):
    monkeypatch.setitem(memory_study.PROFILE, arm, expected)
    workspace, conversation, run_id = uuid4(), uuid4(), uuid4()
    request = Admission(
        question="Original synthetic scope",
        expected_head=None,
        scope=Scope(kb_id=uuid4(), version_ids=(uuid4(),)),
    )
    run = SimpleNamespace(
        id=run_id, conversation_id=conversation, deadline=datetime.now(timezone.utc) + timedelta(minutes=4)
    )
    monkeypatch.setattr(memory_study.core, "execution_input", lambda *args: (request, None))
    captured = []

    class Runtime:
        def __init__(self, policy, *args, **kwargs):
            captured.append(policy)

        def execute(self, *args):
            return "original synthetic result"

    monkeypatch.setattr(memory_study, "ProductionRuntime", Runtime)
    study = object.__new__(memory_study.Study)
    study.out, study.accounting = tmp_path, object()
    study.guard = lambda *args: ({"arm": arm}, {"attribution": "Original synthetic rights"})
    assert study.execute(workspace, run) == "original synthetic result"
    assert captured[0].history_recall == expected
    record = json.loads((tmp_path / "runs" / str(run_id) / "runtime-policy.json").read_text("utf8"))
    assert record["history_recall"] == expected
