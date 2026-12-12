"""Normal API admission guard against accidentally spending a sealed allowance."""

import threading
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark

from benchmarks.product_candidate import InteractiveCandidate, candidate_app
from citeweave import conversations as core
from citeweave.conversation_models import ConversationAcceptanceRow, ConversationRunRow, ConversationTurnRow
from citeweave.db import transaction
from citeweave.domain import ProviderPhaseRow


def test_new_arbitrary_question_without_authority_has_no_turn_run_phase_or_head_change(
    evidence_case, tmp_path
):
    sample, _ = evidence_case
    worker = object.__new__(InteractiveCandidate)
    worker.args = SimpleNamespace(authorization=tmp_path / "not-authorized.json")
    worker.activation_lock = threading.Lock()
    token = "synthetic-candidate-admission-control"
    client = TestClient(
        candidate_app(worker, token, sample[0]),
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
    )

    def durable_counts():
        with transaction() as db:
            return [
                db.scalar(select(func.count()).select_from(model))
                for model in (
                    ConversationTurnRow,
                    ConversationRunRow,
                    ConversationAcceptanceRow,
                    ProviderPhaseRow,
                )
            ]

    before = durable_counts()
    head = core.read_conversation(*sample[:2]).head
    response = client.post(
        f"/v1/conversations/{sample[1]}/turns",
        json={
            "question": "A new question never registered in an experiment: explain its source conditions.",
            "scope": sample[2].scope.model_dump(mode="json"),
            "expected_head": None,
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "candidate_new_model_authorization_required"
    assert durable_counts() == before
    assert core.read_conversation(*sample[:2]).head == head
    for path in ("/v1/queries", "/v1/agent-runs"):
        blocked = client.post(path, json={"question": "A new question"})
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "candidate_model_path_not_authorized"
        assert blocked.json()["request_id"] == blocked.headers["x-request-id"]
        assert blocked.headers["cache-control"] == "no-store"
    assert client.get("/v1/runtime-capabilities").status_code == 200
    assert durable_counts() == before
