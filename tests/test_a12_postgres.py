"""Owned native wire accounting with candidate output caps; no paid Provider."""

import json

import pytest
from test_agent_postgres import service
from test_agent_postgres import synthetic_key as synthetic_key
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_e5b_a0 import call, response

from citeweave.agent_contract import AgentRequest
from citeweave.agent_research import ResearchTools, ResearchV2Tools
from citeweave.agent_service import AgentService
from citeweave.answering import REFUSAL
from citeweave.evaluation.foundation.agent_live import verify_trace


@pytest.mark.parametrize("cap", [1024, 2048, 3072])
def test_candidate_output_reservation_wire_inventory_and_idempotency(tmp_path, cap):
    values = [
        response(
            call(
                name="get_document_metadata",
                arguments={"document_version_id": "11111111-1111-4111-8111-111111111111"},
            )
        ),
        response(content=REFUSAL),
    ]
    base, workspace, scope, requests = service(tmp_path, values)
    # Bind the synthetic response to the newly created owned fixture scope.
    values[0]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(
        {"document_version_id": str(scope.version_ids[0])}
    )
    runtime = AgentService(
        retriever=None,
        budget=base.budget,
        source_identity="synthetic-a12",
        provider=base.provider,
        max_tasks=8,
        tools_factory=ResearchTools,
        context_profile="a12-" + str(cap),
    )
    view, _ = runtime.submit(
        workspace, AgentRequest(goal="original metadata control", scope=scope), "original"
    )
    runtime.execute(workspace, view.id)
    actual = runtime.read(workspace, view.id)
    assert actual.status == "REFUSED" and len(actual.provider) == 2
    bodies = [json.loads(r.content) for r in requests]
    assert all(b["max_tokens"] == cap for b in bodies)
    inventory = json.loads(bodies[1]["messages"][3]["content"].split("\n", 1)[1])
    assert inventory["sources"][0]["document_version_id"] == str(scope.version_ids[0])
    assert all(r["output_tokens"] == cap for r in runtime.budget.evidence() if r["kind"] == "RESERVED")
    verify_trace(actual.model_dump(mode="json"))
    runtime.execute(workspace, view.id)
    assert runtime.read(workspace, view.id) == actual and len(requests) == 2


def test_length_draft_never_becomes_completed_candidate(tmp_path):
    draft = response(content='{"answer":"unfinished')
    draft["choices"][0]["finish_reason"] = "length"
    base, workspace, scope, requests = service(tmp_path, [draft])
    runtime = AgentService(
        retriever=None,
        budget=base.budget,
        source_identity="synthetic-a12",
        provider=base.provider,
        tools_factory=ResearchTools,
        context_profile="a12-3072",
    )
    view, _ = runtime.submit(workspace, AgentRequest(goal="length control", scope=scope), "length")
    runtime.execute(workspace, view.id)
    actual = runtime.read(workspace, view.id)
    assert (
        actual.status == "FAILED"
        and actual.final_answer is None
        and actual.error_code == "agent_decision_incomplete"
    )
    assert len(requests) == 1 and actual.provider[0]["state"] == "COMPLETED"


def test_v2_json_wire_and_refusal_without_repairing_model_text(tmp_path):
    raw = json.dumps(dict(answer=REFUSAL, quotes=[]), ensure_ascii=False)
    base, workspace, scope, requests = service(tmp_path, [response(content=raw)])
    runtime = AgentService(
        retriever=None,
        budget=base.budget,
        source_identity="synthetic-v2",
        provider=base.provider,
        tools_factory=ResearchV2Tools,
        context_profile="a12-v2-2048",
    )
    view, _ = runtime.submit(
        workspace, AgentRequest(goal="synthetic unsupported question", scope=scope), "v2"
    )
    runtime.execute(workspace, view.id)
    actual = runtime.read(workspace, view.id)
    assert actual.status == "REFUSED" and actual.final_answer == REFUSAL
    assert json.loads(requests[0].content)["response_format"] == {"type": "json_object"}
    assert next(e for e in actual.trace if e["kind"] == "model_decision")["raw_message"]["content"] == raw
    verify_trace(actual.model_dump(mode="json"))
