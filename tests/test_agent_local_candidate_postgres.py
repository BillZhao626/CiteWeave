"""Owned PostgreSQL/local adapter controls; authored HTTP only, no model-quality claim."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_grounded_agent_review_postgres import setup_case

from citeweave.agent_service import AgentService
from citeweave.answer_candidate_models import NativeCandidateRow
from citeweave.answer_candidates import read_native_candidate
from citeweave.db import transaction


@pytest.mark.parametrize("truncated", [False, True])
@pytest.mark.parametrize("sampler", ["server-default", "qwen3-nonthinking-v1"])
def test_local_agent_candidate_binds_post_adapter_wire_and_completed_phase(
    tmp_path, monkeypatch, truncated, sampler
):
    """Real Agent/PG/local adapter with authored HTTP, never a model-quality Run."""
    from citeweave.local_model import MODEL, LocalLlamaFunctions, VerifiedLocalModel
    from citeweave.local_research import LocalAgentBudget
    from citeweave.provider_accounting import request_hash

    original, workspace, request, _, requests, _ = setup_case(tmp_path, monkeypatch)
    transport, client = original.provider.transport, httpx.Client

    def respond(req):
        value = transport.handle_request(req).json()
        if truncated and value["choices"][0]["finish_reason"] == "stop":
            value["choices"][0]["finish_reason"] = "length"
            value["choices"][0]["message"]["content"] = '{"answer":"unfinished'
        return httpx.Response(200, json={**value, "model": MODEL})

    monkeypatch.setattr(
        "citeweave.local_model.httpx.Client",
        lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs),
    )
    backend = object.__new__(VerifiedLocalModel)
    backend.identity = ("c" if sampler == "server-default" else "d") * 64
    backend.spec = SimpleNamespace(
        model=MODEL,
        max_output_tokens=2048,
        max_requests=8,  # Shared owned DB contains two authored four-phase Runs.
        phase_timeout_seconds=120,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        endpoint="http://127.0.0.1:1/v1/chat/completions",
        sampling_profile=sampler,
    )
    monkeypatch.setattr(backend, "verify", lambda: None)
    monkeypatch.setattr(backend, "measure", lambda body: {"input_tokens": 100})
    service = AgentService(
        retriever=None,
        budget=LocalAgentBudget(backend),
        source_identity="authored-local-adapter-control",
        provider=LocalLlamaFunctions(backend),
        tools_factory=original.tools_factory,
        max_tasks=100,
    )
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    actual = service.read(workspace, view.id)
    candidate = read_native_candidate(workspace, "agent", view.id).candidate
    assert actual.status == ("FAILED" if truncated else "COMPLETED")
    assert candidate is not None, (actual.error_code, [(e["kind"], e.get("step")) for e in actual.trace])
    if truncated:
        assert actual.error_code == "agent_decision_incomplete" and actual.final_answer is None
        assert candidate.text == '{"answer":"unfinished'
    assert candidate.publication == "DIAGNOSTIC_ONLY_NOT_FINAL"
    assert len(requests) == 4 and all(b["model"] == MODEL and "thinking" not in b for b in requests)
    params = backend.sampling_parameters()
    assert all(all(b.get(k) == v for k, v in params.items()) for b in requests)
    if sampler == "server-default":
        assert all("temperature" not in b and "seed" not in b for b in requests)
    with transaction() as db:
        row = db.get(NativeCandidateRow, candidate.id)
        assert json.loads(row.request_wire) == requests[-1]
        assert row.provider_phase_id == UUID(actual.provider[-1]["id"])
        assert request_hash(requests[-1]) == actual.provider[-1]["request_hash"]
    assert all(p["state"] == "COMPLETED" and Decimal(p["reserved_yuan"]) == 0 for p in actual.provider)
    service.execute(workspace, view.id)
    assert len(requests) == 4
