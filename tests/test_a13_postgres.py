import json

from test_agent_postgres import service
from test_agent_postgres import synthetic_key as synthetic_key
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_e5b_a0 import call, response

from citeweave.agent_closure import ClosureTools
from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService
from citeweave.answering import REFUSAL
from citeweave.evaluation.foundation.agent_live import verify_trace


def test_real_ledger_separate_final_phase_and_idempotency(tmp_path):
    values = [
        response(call(name="get_document_metadata", arguments={})),
        response(content="READY_FOR_FINAL"),
        response(content=json.dumps(dict(answer=REFUSAL, citations=[], quotes=[]), ensure_ascii=False)),
    ]
    base, workspace, scope, requests = service(tmp_path, values)
    values[0]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(
        dict(document_version_id=str(scope.version_ids[0]))
    )
    runtime = AgentService(
        retriever=None,
        budget=base.budget,
        source_identity="synthetic-closure",
        provider=base.provider,
        tools_factory=ClosureTools,
        context_profile="a13-2048",
    )
    view, _ = runtime.submit(workspace, AgentRequest(goal="missing evidence", scope=scope), "closure")
    runtime.execute(workspace, view.id)
    final = runtime.read(workspace, view.id)
    assert final.status == "REFUSED" and len(requests) == 3
    verify_trace(final.model_dump(mode="json"))
    assert json.loads(requests[-1].content)["tool_choice"] == "none"
    assert json.loads(requests[-1].content)["response_format"] == {"type": "json_object"}
    assert "response_format" not in json.loads(requests[0].content)
    runtime.execute(workspace, view.id)
    assert runtime.read(workspace, view.id) == final and len(requests) == 3
