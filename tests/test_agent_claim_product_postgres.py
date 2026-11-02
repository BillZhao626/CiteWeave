"""Real owned PostgreSQL/source/Publisher; authored HTTP, never real-model quality."""

import copy
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_e5b_a0 import call, response
from test_source_acquisition_postgres import persist_native

from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService
from citeweave.agent_source_bootstrap import CataloguedClaimSourceTools
from citeweave.answer_candidates import read_native_candidate
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.evaluation.foundation.closure_observation import verify_closure_trace
from citeweave.llm import ProviderError
from citeweave.local_model import MODEL, LocalLlamaFunctions, VerifiedLocalModel
from citeweave.local_model_identity import EIGHT_B
from citeweave.local_research import LocalAgentBudget


@pytest.mark.parametrize("denied,stop_signal", [(False, "ready"), (False, "repeat"), (True, "ready")])
@pytest.mark.parametrize("local_alias", [MODEL, EIGHT_B])
def test_real_source_claim_render_native_and_publisher_preserve_uncertified_semantics(
    tmp_path, monkeypatch, denied, stop_signal, local_alias
):
    workspace, scope, _ = persist_native(tmp_path)
    if denied:

        def reject(*args):
            raise CoreConflict("source_location_scope_denied")

        monkeypatch.setattr("citeweave.agent_source_bootstrap.load_navigation_catalogue", reject)
    request = AgentRequest(goal="Explain the receiver rule and its condition.", scope=scope)
    observed = []

    def handler(http_request):
        body = json.loads(http_request.content)
        observed.append(body)
        if body.get("tool_choice") == "none":
            result = response(
                content=json.dumps(
                    dict(
                        claims=[
                            dict(text="The original receiver retains the blue packet.", labels=["E2"]),
                            dict(text="Only if confirmation is absent.", labels=["E3"]),
                        ],
                        gaps=[],
                    )
                )
            )
        elif len(observed) == 1 or stop_signal == "repeat":
            assert "read_source_location" in {t["function"]["name"] for t in body["tools"]}
            result = response(
                call(
                    identity="authored-read-" + str(len(observed)),
                    name="read_source_location",
                    arguments=dict(
                        location_ref="N1", read_scope="node", need=dict(id="N1", user_excerpt=request.goal)
                    ),
                )
            )
        else:
            result = response(content="READY_FOR_FINAL")
        return httpx.Response(
            200,
            json={**result, "model": local_alias, "usage": {"prompt_tokens": 100, "completion_tokens": 30}},
        )

    client = httpx.Client
    monkeypatch.setattr(
        "citeweave.local_model.httpx.Client",
        lambda **kw: client(transport=httpx.MockTransport(handler), **kw),
    )
    backend = object.__new__(VerifiedLocalModel)
    backend.identity = uuid4().hex * 2
    backend.spec = SimpleNamespace(
        model=local_alias,
        agent_final_schema="claim-blocks-v1",
        initial_source_catalogue=True,
        max_output_tokens=3072,
        max_requests=20,
        phase_timeout_seconds=120,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        endpoint="http://127.0.0.1:1/v1/chat/completions",
    )
    monkeypatch.setattr(backend, "verify", lambda: None)
    monkeypatch.setattr(backend, "measure", lambda body: {"input_tokens": 100})
    service = AgentService(
        retriever=StructuralEvidenceRetriever(model=None),
        budget=LocalAgentBudget(backend),
        source_identity="AUTHORED_CLAIM_PRODUCT_CONTROL_NOT_MODEL_QUALITY",
        provider=LocalLlamaFunctions(backend),
        tools_factory=CataloguedClaimSourceTools,
        context_profile="a13-3072",
        answer_validation="bounded-source-validation-v1",
        max_tasks=1,
    )
    old_backend = copy.copy(backend)
    old_backend.identity = uuid4().hex * 2

    def unavailable_old_resource():
        raise ProviderError("local_model_identity_or_expiry")

    historical = AgentService(
        retriever=StructuralEvidenceRetriever(model=None),
        budget=LocalAgentBudget(old_backend),
        source_identity="AUTHORED_OLD_MANIFEST_NO_MODEL_CALL",
        provider=LocalLlamaFunctions(old_backend),
        identity_guard=unavailable_old_resource,
        max_tasks=100,
    )
    past, _ = historical.submit(workspace, request, uuid4().hex)
    historical.execute(workspace, past.id)
    assert historical.read(workspace, past.id).status == "FAILED" and not observed
    admitted, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, admitted.id)
    actual = service.read(workspace, admitted.id)
    with pytest.raises(HTTPException) as full:
        service.submit(workspace, request, uuid4().hex)
    assert full.value.status_code == 429  # Current manifest still has exactly one slot.
    if denied:
        assert actual.status == "FAILED" and actual.final_answer is None
        assert not observed and not actual.provider
        assert read_native_candidate(workspace, "agent", actual.id).candidate is None
        return
    assert actual.status == "COMPLETED", actual.error_code
    assert "The original receiver retains the blue packet. [E2]" in actual.final_answer
    assert "Only if confirmation is absent. [E3]" in actual.final_answer
    assert actual.semantic_support == "NOT_ASSESSED"
    assert len(observed) == 3 and all(p["state"] == "COMPLETED" for p in actual.provider)
    no_progress = [e for e in actual.trace if e["kind"] == "acquisition_no_progress"]
    assert len(no_progress) == (1 if stop_signal == "repeat" else 0)
    assert observed[-1]["tool_choice"] == "none" and "tools" not in observed[-1]
    assert all(p["provider"] == "llama_cpp_local" and p["model"] == local_alias for p in actual.provider)
    candidate = read_native_candidate(workspace, "agent", actual.id).candidate
    assert candidate and candidate.text == actual.final_answer
    assert candidate.publication == "DIAGNOSTIC_ONLY_NOT_FINAL"
    verify_closure_trace(actual.model_dump(mode="json"))
    tampered = copy.deepcopy(actual.model_dump(mode="json"))
    event = next(e for e in tampered["trace"] if e["kind"] == "source_catalogue_observed")
    event["data"]["sources"][0]["source_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="catalogue_identity"):
        verify_closure_trace(tampered)
    service.execute(workspace, actual.id)
    assert len(observed) == 3
