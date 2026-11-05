"""Typed headless lookup removes routing inference; technical/history paths remain."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_source_identity import QUESTION

from citeweave.conversation_contract import Admission, Scope
from citeweave.local_research import LocalResearchRuntime


@pytest.mark.parametrize(
    "change,expected",
    [
        ({}, True),
        ({"head": True}, False),
        ({"question": "说明正文版本并计算编码参数。"}, False),
        ({"question": "上次文档正文的会议号和版本是什么？"}, False),
        ({"kind": "FORMAL_STANDARD"}, False),
        ({"native": False}, False),
        ({"sources": 2}, False),
    ],
)
def test_only_registered_single_native_headless_identity_uses_predeclared_intent(
    monkeypatch, change, expected
):
    import citeweave.local_research as local
    from citeweave import conversation_runtime as runtime
    from citeweave import conversations, db, document_profiles

    request = Admission(
        question=change.get("question", QUESTION),
        scope=Scope(kb_id=uuid4(), version_ids=tuple(uuid4() for _ in range(change.get("sources", 1)))),
        expected_head=uuid4() if change.get("head") else None,
    )
    monkeypatch.setattr(conversations, "execution_input", lambda *a: (request, None))

    @contextmanager
    def transaction():
        yield SimpleNamespace(
            get=lambda *a: SimpleNamespace(
                status="READY", profile={}, source_metadata={"kind": change.get("kind", "MEETING_RECORD")}
            )
        )

    monkeypatch.setattr(db, "transaction", transaction)
    monkeypatch.setattr(document_profiles, "native_office", lambda p: change.get("native", True))
    monkeypatch.setattr(local, "LocalAccounting", lambda b: None)

    class Capture:
        def __init__(self, policy, *a, **kw):
            self.policy = policy

        def execute(self, *a):
            return self.policy

    monkeypatch.setattr(runtime, "ProductionRuntime", Capture)
    value = object.__new__(LocalResearchRuntime)
    value.backend = SimpleNamespace(
        identity="a" * 64, spec=SimpleNamespace(source_identity_resolution=True, max_output_tokens=4096)
    )
    run = SimpleNamespace(
        id=uuid4(), conversation_id=uuid4(), deadline=datetime.now(timezone.utc) + timedelta(minutes=5)
    )
    policy = value.execute(uuid4(), run)
    assert (policy.reviewed_interpretation is not None) == expected
    assert [p.purpose for p in policy.phases] == (
        ["generation"] if expected else ["interpretation", "generation"]
    )
    assert policy.max_calls == len(policy.phases) and policy.request == request
