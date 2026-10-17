"""Owned PostgreSQL and native wire mocks; zero paid requests, no business DSN."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from synthetic_grants import synthetic_campaign_grant
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_e5b_a0 import call, response

from citeweave.agent_contract import AgentRequest
from citeweave.agent_models import AgentRunRow
from citeweave.agent_runtime import DIRECT
from citeweave.agent_service import AgentService, DeepSeekFunctions
from citeweave.answering import REFUSAL
from citeweave.api import create_app
from citeweave.db import transaction
from citeweave.domain import ProviderPhaseRow
from citeweave.evaluation.foundation.database_safety import require_owned_configuration
from citeweave.evaluation.foundation.e2_budget import CampaignBudget


def service(tmp_path, responses, *, expired=False):
    workspace, scope = metadata()
    owner = require_owned_configuration()
    grant = synthetic_campaign_grant(
        id="synthetic-a0-" + uuid4().hex,
        manifest_sha256="a" * 64,
        journal_directory=tmp_path / "budget",
        owned_database=owner.name,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=-1 if expired else 120),
        rag_calls=40,
        judge_calls=4,
        input_tokens=640000,
        output_tokens=50000,
        max_yuan=Decimal(5),
        judge_yuan=Decimal(1),
        pilot_calls=40,
        pilot_yuan=Decimal(4),
    )
    received, iterator = [], iter(responses)

    def handler(request):
        received.append(request)
        value = next(iterator)
        if isinstance(value, Exception):
            raise value
        return httpx.Response(
            200,
            json={
                **value,
                "id": "synthetic-provider",
                "model": "deepseek-flash",
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    result = AgentService(
        retriever=None,
        budget=CampaignBudget(tmp_path / "budget", grant),
        source_identity="synthetic-test",
        provider=DeepSeekFunctions(httpx.MockTransport(handler)),
        max_tasks=50,
    )
    return result, workspace, scope, received


@pytest.fixture(autouse=True)
def synthetic_key(monkeypatch):
    from pydantic import SecretStr

    from citeweave.settings import settings

    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-never-real"))


def test_actual_metadata_tool_and_durable_native_phases(tmp_path):
    runtime, workspace, scope, requests = service(tmp_path, [])
    version = str(scope.version_ids[0])
    responses = iter(
        [
            response(
                dict(call(name="get_document_metadata", arguments={"document_version_id": version}), index=0)
            ),
            response(content=REFUSAL),
        ]
    )
    runtime.provider = DeepSeekFunctions(
        httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={**next(responses), "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
            )
        )
    )
    view, fresh = runtime.submit(workspace, AgentRequest(goal="read metadata", scope=scope), "same")
    assert fresh
    runtime.execute(workspace, view.id)
    final = runtime.read(workspace, view.id)
    assert final.status == "REFUSED"
    results = [e["result"] for e in final.trace if e["kind"] == "tool_result"]
    assert results[0]["status"] == "OK" and results[0]["data"]["document_version_id"] == version
    assert len(final.provider) == 2 and all(p["state"] == "COMPLETED" for p in final.provider)
    from copy import deepcopy

    from citeweave.evaluation.foundation.agent_live import evaluate, verify_trace
    from citeweave.evaluation.foundation.contracts import ArtifactRef

    raw = final.model_dump(mode="json")
    evaluated = evaluate(
        raw,
        task_id="actual-wire-mock-test",
        source_refs=(ArtifactRef(id="original-test-source", version="1", sha256="a" * 64),),
        elapsed_ms=1,
    )
    assert evaluated["trace_verified"] and evaluated["real_tool_successes"] == 1
    assert all(
        s["status"] == "MISSING"
        for s in evaluated["score_revision"]["scores"]
        if s["metric_id"] in {"a0_task_success", "a0_support"}
    )
    forged = deepcopy(raw)
    forged["trace"][0]["body"]["max_tokens"] = 9999
    with pytest.raises(ValueError, match="wire_identity"):
        verify_trace(forged)
    forged = deepcopy(raw)
    next(e for e in forged["trace"] if e["kind"] == "tool_result")["model_observation"] = "{}"
    with pytest.raises(ValueError, match="tool_projection"):
        verify_trace(forged)
    forged = deepcopy(raw)
    event = [e for e in forged["trace"] if e["kind"] == "model_request"][1]
    event["body"]["messages"][-1]["tool_call_id"] = "forged-call"
    from citeweave.provider_accounting import request_hash, serialize_request

    event["wire_body"] = serialize_request(event["body"]).decode()
    event["request_sha256"] = request_hash(event["body"])
    next(p for p in forged["provider"] if p["id"] == event["provider_phase_id"])["request_hash"] = event[
        "request_sha256"
    ]
    with pytest.raises(ValueError, match="observation_consumption"):
        verify_trace(forged)
    forged = deepcopy(raw)
    next(e for e in forged["trace"] if e["kind"] == "model_response")["raw_provider_wire_response"] += " "
    with pytest.raises(ValueError, match="raw_wire_identity"):
        verify_trace(forged)
    forged = deepcopy(raw)
    event = [e for e in forged["trace"] if e["kind"] == "model_request"][1]
    event["body"]["messages"][2]["tool_calls"][0]["function"]["name"] = "search_evidence"
    event["wire_body"] = serialize_request(event["body"]).decode()
    event["request_sha256"] = request_hash(event["body"])
    next(p for p in forged["provider"] if p["id"] == event["provider_phase_id"])["request_hash"] = event[
        "request_sha256"
    ]
    with pytest.raises(ValueError, match="observation_consumption"):
        verify_trace(forged)
    old, fresh = runtime.submit(workspace, view.request, "same")
    assert not fresh and old == final
    runtime.execute(workspace, view.id)
    assert runtime.read(workspace, view.id) == final
    with pytest.raises(HTTPException) as conflict:
        runtime.submit(workspace, AgentRequest(goal="different", scope=scope), "same")
    assert conflict.value.status_code == 409
    with pytest.raises(HTTPException) as denied:
        runtime.read(uuid4(), view.id)
    assert denied.value.status_code == 404


def test_uncertain_dispatch_never_reissues_and_identity_is_immutable(tmp_path):
    runtime, workspace, scope, requests = service(tmp_path, [httpx.ReadTimeout("synthetic")])
    view, _ = runtime.submit(workspace, AgentRequest(goal="hello", scope=scope), "unknown")
    runtime.execute(workspace, view.id)
    assert runtime.read(workspace, view.id).status == "UNKNOWN"
    runtime.execute(workspace, view.id)
    assert len(requests) == 1 and runtime.budget.summary()["reserved_calls"] == 1
    with transaction() as db:
        phase_id = db.scalar(select(ProviderPhaseRow.id).where(ProviderPhaseRow.agent_run_id == view.id))
    with pytest.raises(IntegrityError):
        with transaction() as db:
            db.get(ProviderPhaseRow, phase_id).request_hash = "b" * 64
    with pytest.raises(IntegrityError):
        with transaction() as db:
            db.get(AgentRunRow, view.id).status = "RUNNING"


def test_tool_scope_denial_and_api_default_off(tmp_path):
    runtime, workspace, scope, requests = service(
        tmp_path,
        [response(call(name="get_document_metadata", arguments={"document_version_id": str(uuid4())}))],
    )
    view, _ = runtime.submit(workspace, AgentRequest(goal="other source", scope=scope), "denied")
    runtime.execute(workspace, view.id)
    final = runtime.read(workspace, view.id)
    assert final.status == "FAILED" and final.error_code == "tool_scope_denied"
    assert [e["result"]["status"] for e in final.trace if e["kind"] == "tool_result"] == ["DENIED"]
    token = "synthetic-agent-api-token-123456"
    app = create_app(admin_token=token, workspace_id=workspace)
    with TestClient(app) as client:
        assert client.get("/v1/agent-runs/" + str(view.id)).status_code == 401
        assert (
            client.get(
                "/v1/agent-runs/" + str(view.id), headers={"Authorization": "Bearer " + token}
            ).status_code
            == 503
        )


def test_api_idempotency_and_authentication(tmp_path):
    runtime, workspace, scope, requests = service(tmp_path, [response(content=DIRECT)])
    token = "synthetic-agent-api-token-123456"
    app = create_app(admin_token=token, workspace_id=workspace, agent_runtime=runtime)
    headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "native-api"}
    body = AgentRequest(goal="capabilities", scope=scope).model_dump(mode="json")
    with TestClient(app) as client:
        assert client.post("/v1/agent-runs", json=body).status_code == 401
        first = client.post("/v1/agent-runs", json=body, headers=headers)
        assert first.status_code == 202
        identity = first.json()["id"]
        second = client.post("/v1/agent-runs", json=body, headers=headers)
        assert second.json()["id"] == identity and second.json()["status"] == "COMPLETED"
        assert len(requests) == 1
        read = client.get("/v1/agent-runs/" + identity, headers=headers).json()
        assert read["final_answer"] == DIRECT


def test_safe_termination_before_dispatch(tmp_path):
    runtime, workspace, scope, requests = service(tmp_path, [], expired=True)
    view, _ = runtime.submit(workspace, AgentRequest(goal="expired", scope=scope), "expired")
    final = runtime.terminate(workspace, view.id)
    assert final.status == "FAILED" and final.error_code == "agent_interrupted_no_reissue"
    runtime.execute(workspace, view.id)
    assert not requests


def test_invalid_arguments_hit_four_decision_limit_without_tool_success(tmp_path):
    runtime, workspace, scope, requests = service(
        tmp_path, [response(call(str(i), arguments={"query": 42})) for i in range(4)]
    )
    view, _ = runtime.submit(workspace, AgentRequest(goal="invalid control", scope=scope), "limit")
    runtime.execute(workspace, view.id)
    final = runtime.read(workspace, view.id)
    assert final.status == "LIMIT" and final.error_code == "agent_decision_limit"
    assert len(requests) == len(final.provider) == 4
    assert all(e["result"]["status"] == "INVALID_ARGUMENT" for e in final.trace if e["kind"] == "tool_result")
    from citeweave.evaluation.foundation.agent_live import verify_trace

    verify_trace(final.model_dump(mode="json"))


def test_budget_blocks_before_any_native_send(tmp_path):
    from citeweave.evaluation.foundation.contracts import digest

    runtime, workspace, scope, requests = service(tmp_path, [response(content=DIRECT)])
    grant = runtime.budget.grant.model_copy(update={"max_yuan": Decimal("0.000001")})
    runtime.budget = CampaignBudget(tmp_path / "budget", grant)
    runtime.configuration["campaign"] = digest(grant)
    view, _ = runtime.submit(workspace, AgentRequest(goal="budget control", scope=scope), "budget")
    runtime.execute(workspace, view.id)
    final = runtime.read(workspace, view.id)
    assert final.status == "FAILED" and not requests
    assert final.provider[0]["state"] == "REJECTED"
    assert runtime.budget.summary()["reserved_calls"] == 0


def test_actual_tool_effective_repetition_is_memoized_without_second_access():
    from citeweave.agent_tools import ReadOnlyTools

    workspace, scope = metadata()
    tools = ReadOnlyTools(workspace, scope, None)
    args = {"document_version_id": str(scope.version_ids[0])}
    first = tools.execute(call("a", name="get_document_metadata", arguments=args))
    second = tools.execute(call("b", name="get_document_metadata", arguments=args))
    assert first.status == "OK" and second.status == "REPLAY"
    assert second.call_id == "b" and first.data == second.data
    assert len(tools.completed) == 1


def test_actual_tool_timeout_is_terminal_without_second_provider_decision(tmp_path):
    class TimeoutRetriever:
        def retrieve(self, *args):
            raise TimeoutError()

    runtime, workspace, scope, requests = service(tmp_path, [response(call())])
    runtime.retriever = TimeoutRetriever()
    view, _ = runtime.submit(workspace, AgentRequest(goal="timeout control", scope=scope), "timeout")
    runtime.execute(workspace, view.id)
    final = runtime.read(workspace, view.id)
    assert final.status == "FAILED" and final.error_code == "tool_timeout"
    assert len(requests) == 1
    assert next(e for e in final.trace if e["kind"] == "tool_result")["result"]["status"] == "TIMEOUT"


def test_lost_dispatched_worker_becomes_unknown_and_never_reissues(tmp_path, monkeypatch):
    import time

    from sqlalchemy import func

    from citeweave.evaluation.foundation.contracts import digest

    class WorkerLost(BaseException):
        pass

    class LostProvider:
        def complete(self, body, *, before_send, timeout):
            before_send()
            raise WorkerLost()

    runtime, workspace, scope, requests = service(tmp_path, [])
    grant = runtime.budget.grant.model_copy(
        update={"expires_at": datetime.now(timezone.utc) + timedelta(seconds=2)}
    )
    runtime.budget = CampaignBudget(tmp_path / "budget", grant)
    runtime.configuration["campaign"] = digest(grant)
    runtime.provider = LostProvider()
    view, _ = runtime.submit(workspace, AgentRequest(goal="worker loss control", scope=scope), "lost")
    with pytest.raises(WorkerLost):
        runtime.execute(workspace, view.id)
    with transaction() as db:
        row = db.get(AgentRunRow, view.id)
        # Preserve the immutable deadline; let the two-second synthetic grant
        # expire before the explicit recovery operation.
        assert row.status == "RUNNING"
        assert row.stage == "model_request"
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProviderPhaseRow)
                .where(ProviderPhaseRow.agent_run_id == view.id)
            )
            == 1
        )
    runtime.execute(workspace, view.id)
    assert runtime.budget.summary()["reserved_calls"] == 1 and not requests
    for _ in range(100):
        with transaction() as db:
            elapsed = db.scalar(select(func.clock_timestamp())) >= view.deadline
        if elapsed:
            break
        time.sleep(0.1)
    else:
        pytest.fail("owned_postgres_deadline_not_elapsed_within_finite_test_wait")
    transition = runtime.budget.transition

    def interrupted_journal(*args, **kwargs):
        raise ValueError("synthetic_journal_interruption")

    monkeypatch.setattr(runtime.budget, "transition", interrupted_journal)
    with pytest.raises(ValueError, match="synthetic_journal_interruption"):
        runtime.terminate(workspace, view.id)
    assert runtime.read(workspace, view.id).status == "UNKNOWN"
    assert list(runtime.budget.summary()["states"].values()) == ["DISPATCHED"]
    monkeypatch.setattr(runtime.budget, "transition", transition)
    final = runtime.terminate(workspace, view.id)
    assert final.status == "UNKNOWN" and final.provider[0]["state"] == "UNKNOWN"
    assert list(runtime.budget.summary()["states"].values()) == ["UNKNOWN"]
    runtime.execute(workspace, view.id)
    assert runtime.read(workspace, view.id) == final
