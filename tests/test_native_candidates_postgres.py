"""Owned PostgreSQL and authored HTTP: candidate survival is not quality certification."""

import json
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import runtime
from test_e5b_a0 import call, response
from test_grounded_agent_review_postgres import setup_case

from citeweave import conversations as core
from citeweave.agent_contract import ToolResult
from citeweave.agent_service import AgentService, DeepSeekFunctions
from citeweave.agent_tools import ReadOnlyTools, tool_schemas
from citeweave.answer_candidate_models import NativeCandidateRow
from citeweave.answer_candidates import read_native_candidate, save_native_candidate
from citeweave.api import create_app
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_runtime import PhasePlan
from citeweave.db import transaction
from citeweave.domain import KnowledgeBaseRow
from citeweave.settings import ROOT, settings


def normal(case, monkeypatch, review, *, native=None):
    sample, fixture = case
    sent = 0

    def handler(request):
        nonlocal sent
        sent += 1
        if sent > 1 and isinstance(review, Exception):
            raise review
        text = (native or fixture.atom.text + " [E1]") if sent == 1 else review
        chunks = [
            dict(choices=[dict(delta={"content": text}, finish_reason="stop")]),
            dict(choices=[], usage={"prompt_tokens": 73, "completion_tokens": 20}),
        ]
        return httpx.Response(
            200, text="".join("data: " + json.dumps(x) + "\n\n" for x in chunks) + "data: [DONE]\n\n"
        )

    value, run, requests = runtime(case, monkeypatch, response=handler)
    value.policy = value.policy.model_copy(
        update=dict(
            max_output_tokens=5000,
            max_yuan=Decimal("0.1"),
            phases=(
                *value.policy.phases,
                PhasePlan(purpose="generation_review", input_tokens=300, output_tokens=1024),
            ),
        )
    )
    return value, run, requests


@pytest.mark.parametrize("review", ['{"action":"KEEP",bad}', '{"action":"BLOCK","blocking_reason":"Unsafe"}'])
def test_failed_review_retains_exact_native_candidate_without_final_or_redispatch(
    evidence_case, monkeypatch, review
):
    sample, fixture = evidence_case
    service, run, requests = normal(evidence_case, monkeypatch, review)
    with pytest.raises(CoreConflict, match="generation_review_"):
        service.execute(sample[0], run)
    before = core.read_run_id(*sample[:2], run.id)
    assert before.run.status == "UNKNOWN" and before.accepted is None
    candidate = read_native_candidate(sample[0], "conversation", run.id).candidate
    assert (
        candidate.text == fixture.atom.text + " [E1]" and candidate.publication == "DIAGNOSTIC_ONLY_NOT_FINAL"
    )
    assert candidate.semantic_support == "NOT_ASSESSED" and candidate.citation_status == "BOUND_LABELS_ONLY"
    with transaction() as db:
        row = db.get(NativeCandidateRow, candidate.id)
        body, raw = json.loads(row.request_wire), row.raw_output
        phase_id = row.provider_phase_id
        assert body == requests[0] and raw == candidate.text
    # Reconciliation reads a receipt; it cannot resend either completed phase.
    for _ in range(2):
        assert (
            save_native_candidate(
                sample[0],
                "conversation",
                run.id,
                owner=run.owner,
                fence=run.fence,
                phase_id=phase_id,
                request_body=body,
                raw_output=raw,
                text=raw,
                citations=fixture.material().citations,
            )
            == candidate.id
        )
    assert len(requests) == 2 and core.read_run_id(*sample[:2], run.id) == before
    for operation in (
        update(NativeCandidateRow).values(candidate_text="rewritten"),
        delete(NativeCandidateRow),
    ):
        with pytest.raises(IntegrityError, match="native_candidate_immutable"):
            with transaction() as db:
                db.execute(operation.where(NativeCandidateRow.id == candidate.id))
    with pytest.raises(CoreConflict, match="identity_conflict"):
        save_native_candidate(
            sample[0],
            "conversation",
            run.id,
            owner=run.owner,
            fence=run.fence,
            phase_id=phase_id,
            request_body=body,
            raw_output=raw,
            text="rewritten [E1]",
            citations=fixture.material().citations,
        )
    cfg = Config(str(ROOT / "alembic.ini"))
    with pytest.raises(RuntimeError, match="native_candidate_receipts_retained"):
        command.downgrade(cfg, "0018")


def test_invalid_native_citation_is_diagnostic_not_lost_or_published(evidence_case, monkeypatch):
    sample, _ = evidence_case
    value, run, requests = normal(
        evidence_case, monkeypatch, '{"action":"KEEP"}', native="Wrong label [E999]"
    )
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        value.execute(sample[0], run)
    value = read_native_candidate(sample[0], "conversation", run.id)
    assert (
        value.candidate.text == "Wrong label [E999]" and value.candidate.citation_status == "INVALID_LABELS"
    )
    assert not value.candidate.citations and len(requests) == 1
    assert core.read_run_id(*sample[:2], run.id).accepted is None


def test_unknown_review_stays_uncertain_even_with_completed_native_candidate(evidence_case, monkeypatch):
    sample, _ = evidence_case
    service, run, requests = normal(evidence_case, monkeypatch, httpx.ReadTimeout("authored transport loss"))
    with pytest.raises(Exception):
        service.execute(sample[0], run)
    truth = core.read_run_id(*sample[:2], run.id)
    assert truth.run.status == "UNKNOWN" and truth.accepted is None
    assert truth.operational["unknown_reason"] == "PROVIDER_UNCERTAIN"
    assert [p["phase"] for p in truth.operational["provider_phases"]] == ["generation", "generation_review"]
    assert [p["state"] for p in truth.operational["provider_phases"]] == ["COMPLETED", "UNKNOWN"]
    assert read_native_candidate(sample[0], "conversation", run.id).candidate is not None
    assert len(requests) == 2


def test_candidate_api_auth_scope_and_no_publication_route(evidence_case, monkeypatch):
    sample, _ = evidence_case
    service, run, requests = normal(
        evidence_case, monkeypatch, '{"action":"BLOCK","blocking_reason":"Unsafe"}'
    )
    with pytest.raises(CoreConflict):
        service.execute(sample[0], run)
    with pytest.raises(HTTPException) as foreign:
        read_native_candidate(uuid4(), "conversation", run.id)
    assert foreign.value.status_code == 404
    config = settings()
    monkeypatch.setattr(config, "workspace_id", sample[0])
    monkeypatch.setattr(config, "admin_token", type(config.admin_token)("synthetic-candidate-api-only-token"))
    client = TestClient(create_app())
    url = "/v1/native-candidates/conversation/" + str(run.id)
    assert client.get(url).status_code == 401
    headers = {"Authorization": "Bearer synthetic-candidate-api-only-token"}
    response = client.get(url, headers=headers)
    assert (
        response.status_code == 200
        and response.json()["candidate"]["publication"] == "DIAGNOSTIC_ONLY_NOT_FINAL"
    )
    assert "request_wire" not in response.text and 'raw_output"' not in response.text
    assert client.post(url, headers=headers, json={"publish": True}).status_code == 405
    assert (
        client.get(f"/v1/conversations/{sample[1]}/runs/{run.id}/result", headers=headers).status_code == 409
    )
    with transaction() as db:
        db.get(KnowledgeBaseRow, sample[2].scope.kb_id).workspace_id = uuid4()
    assert client.get(url, headers=headers).status_code == 404
    assert len(requests) == 2


def test_agent_candidate_survives_rejected_review_and_keeps_native_identity(tmp_path, monkeypatch):
    service, workspace, request, fixture, requests, budget = setup_case(tmp_path, monkeypatch, "UNREPORTED")
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    actual = service.read(workspace, view.id)
    candidate = read_native_candidate(workspace, "agent", view.id).candidate
    assert candidate.text == "The current synthetic condition was not supplied. [E1]"
    assert actual.status == "FAILED" and actual.final_answer is None
    assert actual.error_code == "generation_review_unreported_edit" and budget.review_calls == 1
    assert len(requests) == 5 and candidate.publication == "DIAGNOSTIC_ONLY_NOT_FINAL"
    with transaction() as db:
        row = db.get(NativeCandidateRow, candidate.id)
        assert json.loads(row.request_wire) == requests[3]
        assert row.provider_phase_id == UUID(actual.provider[3]["id"])
    service.execute(workspace, view.id)
    assert len(requests) == 5


def test_acquisition_control_text_cannot_be_attached_to_a_later_tool_response(tmp_path, monkeypatch):
    original, workspace, request, _, _, budget = setup_case(tmp_path, monkeypatch)
    sent = []
    replies = [
        response(content="authored acquisition control"),
        response(call(name="unknown_tool", arguments={})),
    ]

    def handler(req):
        sent.append(json.loads(req.content))
        return httpx.Response(
            200, json={**replies[len(sent) - 1], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
        )

    class Tools:
        schemas = staticmethod(tool_schemas)
        observation = staticmethod(ReadOnlyTools.observation)
        final_phase = False

        def __init__(self, *args):
            self.citations = {}

        def inventory_message(self):
            return dict(role="user", content="Original authored workflow inventory; not source evidence.")

        def prepare(self, body, *args):
            return body

        def acquisition_feedback(self, *args, **kwargs):
            return dict(reason="authored source acquisition remains incomplete")

        def execute(self, proposal):
            return ToolResult(
                call_id=proposal["id"],
                tool="unknown_tool",
                status="DENIED",
                validation="allowlist_rejected",
                error_code="tool_not_allowed",
            )

    service = AgentService(
        retriever=None,
        budget=budget,
        source_identity=original.source_identity,
        provider=DeepSeekFunctions(httpx.MockTransport(handler)),
        tools_factory=Tools,
        context_profile="a13-2048",
        max_tasks=100,
    )
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    actual = service.read(workspace, view.id)
    assert actual.status == "FAILED" and actual.error_code == "tool_not_allowed"
    assert len(sent) == 2 and all(p["state"] == "COMPLETED" for p in actual.provider)
    assert read_native_candidate(workspace, "agent", view.id).candidate is None
