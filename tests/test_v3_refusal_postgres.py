"""Exercise the production validation and PG path with a local mock HTTP transport."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from conversation_evidence_fixtures import FakeModel
from pydantic import SecretStr
from sqlalchemy import func, select
from test_conversation_api import client
from test_conversation_api_postgres import paths, submit
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import SyntheticAccounting, policy

from citeweave.answering import REFUSAL
from citeweave.candidate_validation import REVISION
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_models import ConversationAcceptanceRow, ConversationRunRow
from citeweave.conversation_runtime import ProductionRuntime
from citeweave.db import engine, transaction
from citeweave.llm import DeepSeekProvider
from citeweave.settings import settings


@pytest.mark.parametrize(
    "draft,allowed",
    [
        (REFUSAL[:-1], True),
        (REFUSAL, True),
        (REFUSAL + " The author was Kim.", False),
        (REFUSAL + " Kim. [E1]", False),
        ("Kim [E999]", False),
        ("Kim.", False),
    ],
)
@pytest.mark.parametrize("profile", ["terminal-optional-v2", "exact-v1"])
def test_new_refusal_roundtrip(evidence_case, monkeypatch, draft, allowed, profile):
    if draft == REFUSAL[:-1]:
        allowed = profile == "terminal-optional-v2"
    original, fixture = evidence_case
    question = "Which person signed the first implementation of this receiver protocol?"
    sample = (*original[:2], original[2].model_copy(update={"question": question}))
    monkeypatch.setattr(settings(), "refusal_protocol", profile)
    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("fixture-only-no-network"))
    requests = []

    def response(request):
        requests.append(json.loads(request.content))
        events = [
            dict(id="stub", choices=[dict(delta={"content": draft}, finish_reason="stop")]),
            dict(id="stub", choices=[], usage={"prompt_tokens": 73, "completion_tokens": 20}),
        ]
        return httpx.Response(
            200, text="".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n"
        )

    def gateway():
        return DeepSeekProvider(
            transport=httpx.MockTransport(response), circuit=SimpleNamespace(change=lambda *args: None)
        )

    runtime = ProductionRuntime(
        policy(sample).model_copy(update={"answer_validation": REVISION}),
        SyntheticAccounting(),
        model=FakeModel(),
        provider_factory=gateway,
    )
    runtime.retriever = StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch)
    first = submit(client(sample[0], runtime), sample, key="refusal-check")
    engine().dispose()
    fresh = client(sample[0])
    repeat = submit(fresh, sample, key="refusal-check")
    assert len(requests) == 1
    with transaction() as db:
        status = db.scalars(
            select(ConversationRunRow.status).where(ConversationRunRow.conversation_id == sample[1])
        ).one()
        count = db.scalar(
            select(func.count())
            .select_from(ConversationAcceptanceRow)
            .where(ConversationAcceptanceRow.conversation_id == sample[1])
        )
        rid = db.scalars(
            select(ConversationRunRow.id).where(ConversationRunRow.conversation_id == sample[1])
        ).one()
    other = "exact-v1" if profile == "terminal-optional-v2" else "terminal-optional-v2"
    monkeypatch.setattr(settings(), "refusal_protocol", other)
    assert submit(fresh, sample, key="refusal-check").json() == repeat.json()
    historical = fresh.get("/v1/native-candidates/conversation/" + str(rid))
    assert historical.status_code == 200
    stored = historical.json()["candidate"]
    assert stored["text"] == draft
    assert stored["citation_status"] == ("NO_LABELS" if allowed else "INVALID_LABELS")
    # The first invalid-label gate retains the draft but never dispatches the second check.
    assert [entry["eligible"] for entry in stored["validations"]] == ([True] if allowed else [])
    assert len(requests) == 1
    head = fresh.get(paths(sample)).json()["head_id"]
    if not allowed:
        assert first.status_code == 503 and head is None and count == 0
        assert repeat.json()["accepted"] is None
        return
    assert first.status_code == repeat.status_code == 200
    row = first.json()
    assert repeat.json() == row and count == 1 and status == "ACCEPTED"
    root = paths(sample) + "/runs/" + row["id"]
    assert fresh.get(root).json() == row
    accepted = row["accepted"]
    assert fresh.get(root + "/result").json() == accepted
    assert head == accepted["acceptance_id"]
    assert accepted["result"] == {"text": draft, "kind": "evidence_insufficient"}
    trace = fresh.get(root + "/trace").json()
    assert trace["acceptance_id"] == trace["output_state_id"] == head
    native = fresh.get("/v1/native-candidates/conversation/" + str(UUID(row["id"])))
    assert native.status_code == 200
    if dest := os.getenv("CW_V3_REFUSAL_RECEIPTS"):
        path = Path(dest).resolve()
        assert ".runtime" in path.parts
        path.mkdir(exist_ok=True, parents=True)
        with (path / (row["id"] + ".json")).open("x", encoding="utf8") as f:
            json.dump(
                dict(
                    synthetic=True,
                    provider_calls=0,
                    model_quality=None,
                    question=question,
                    draft=draft,
                    inputs=requests,
                    native=native.json(),
                    response=row,
                    refresh=fresh.get(root).json(),
                    trace=trace,
                    repeat=repeat.json(),
                    head=head,
                    acceptances=count,
                ),
                f,
                ensure_ascii=False,
                indent=2,
            )
