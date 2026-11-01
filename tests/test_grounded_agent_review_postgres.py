"""Actual Agent loop/PG/HTTP mock; independent synthetic review grant, zero paid."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from conversation_evidence_fixtures import Fixture
from pydantic import SecretStr
from sqlalchemy import select
from synthetic_grants import synthetic_campaign_grant
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_e5b_a0 import call, response

from citeweave.agent_contract import AgentRequest, ToolResult
from citeweave.agent_service import AgentService, DeepSeekFunctions
from citeweave.agent_tools import ReadOnlyTools, excerpt, tool_schemas
from citeweave.catalog import fingerprint
from citeweave.db import transaction
from citeweave.domain import ProviderPhaseRow
from citeweave.evaluation.foundation.database_safety import require_owned_configuration
from citeweave.evaluation.foundation.e2_budget import CampaignBudget
from citeweave.grounded_answer_review import AgentReviewAuthorization
from citeweave.settings import settings


class SyntheticSeparateReviewBudget:
    """A new synthetic allowance, never the original real pilot48 authority."""

    def __init__(self, tmp_path, identity):
        owner = require_owned_configuration()

        def create(name, calls):
            grant = synthetic_campaign_grant(
                id="synthetic-review-" + name + uuid4().hex,
                manifest_sha256="a" * 64,
                journal_directory=tmp_path / name,
                owned_database=owner.name,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
                rag_calls=calls,
                judge_calls=0,
                input_tokens=32000 * calls,
                output_tokens=4096 * calls,
                max_yuan=Decimal("1"),
                judge_yuan=Decimal(0),
                pilot_calls=calls,
                pilot_yuan=Decimal("1"),
            )
            return CampaignBudget(tmp_path / name, grant)

        self.native, self.review = create("native", 4), create("review", 1)
        self.grant = self.native.grant
        self.identity, self.review_calls = identity, 0

    def reserve(self, **kwargs):
        return self.native.reserve(**kwargs)

    def reserve_agent_review(self, *, authorization, native_agent_call, **kwargs):
        assert native_agent_call is True and authorization["id"] == str(self.identity)
        assert self.review_calls == 0
        self.review_calls += 1
        return self.review.reserve(**kwargs, pilot=True)

    def transition(self, call_id, *args, **kwargs):
        target = self.review if call_id.startswith("agent-review:") else self.native
        return target.transition(call_id, *args, **kwargs)

    def summary(self):
        return dict(states={**self.native.summary()["states"], **self.review.summary()["states"]})


def setup_case(tmp_path, monkeypatch, review_action="KEEP", *, answer_validation=None, native=None):
    workspace, scope = metadata()
    fixture = Fixture(workspace, scope)
    fixture.persist()
    request = AgentRequest(goal="The current synthetic condition is explicitly supplied.", scope=scope)
    identity = uuid4()
    allowance = AgentReviewAuthorization(
        id=identity,
        workspace_id=workspace,
        request_sha256=fingerprint(request.model_dump(mode="json")),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=75),
        max_input_tokens=32000,
        max_output_tokens=4096,
        max_yuan=Decimal("0.1"),
    )
    draft = native or "The current synthetic condition was not supplied. [E1]"
    requests = []
    native_responses = [
        response(
            call(identity="synthetic-call-" + str(i), name="search_evidence", arguments={"query": str(i)})
        )
        for i in range(3)
    ]
    native_responses.append(response(content=draft))

    def handler(http_request):
        body = json.loads(http_request.content)
        requests.append(body)
        if len(requests) <= 4:
            value = native_responses[len(requests) - 1]
        else:
            if isinstance(review_action, Exception):
                raise review_action
            result = dict(action=review_action)
            if review_action == "REVISE":
                result.update(
                    revised_answer=fixture.atom.text + " [E1]",
                    findings=[
                        dict(
                            category="INPUT_CONTRADICTION",
                            request_excerpt=request.goal,
                            draft_excerpt=draft,
                            evidence=[dict(label="E1", quote=fixture.atom.text)],
                        )
                    ],
                )
            if review_action == "BLOCK":
                result["blocking_reason"] = "Cannot safely correct a dangerous assertion from this context"
            if review_action == "UNREPORTED":
                result = dict(
                    action="REVISE",
                    revised_answer=draft.replace("not supplied", "supplied").replace(
                        "synthetic", "unreported"
                    ),
                    findings=[
                        dict(
                            category="INPUT_CONTRADICTION",
                            request_excerpt=request.goal,
                            draft_excerpt="not supplied",
                            evidence=[dict(label="E1", quote=fixture.atom.text)],
                        )
                    ],
                )
            value = response(content=json.dumps(result))
            if review_action == "TRUNCATED":
                value["choices"][0]["finish_reason"] = "length"
        return httpx.Response(200, json={**value, "usage": {"prompt_tokens": 100, "completion_tokens": 20}})

    class Tools:
        schemas = staticmethod(tool_schemas)
        observation = staticmethod(ReadOnlyTools.observation)

        def __init__(self, *args):
            self.citations = {}

        def execute(self, proposal):
            self.citations[str(fixture.citation.evidence_id)] = fixture.citation
            return ToolResult(
                call_id=proposal["id"],
                tool="search_evidence",
                status="OK",
                validation="schema_and_scope_verified",
                data=dict(evidence=[excerpt(fixture.citation)]),
            )

    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-never-real"))
    budget = SyntheticSeparateReviewBudget(tmp_path, identity)
    service = AgentService(
        retriever=None,
        budget=budget,
        source_identity="synthetic-review-test",
        provider=DeepSeekFunctions(httpx.MockTransport(handler)),
        tools_factory=Tools,
        review_authorization=allowance,
        max_tasks=100,
        answer_validation=answer_validation,
    )
    return service, workspace, request, fixture, requests, budget


@pytest.mark.parametrize("action", ("KEEP", "REVISE", "BLOCK"))
def test_agent_four_native_decisions_plus_explicit_single_review(tmp_path, monkeypatch, action):
    service, workspace, request, fixture, requests, budget = setup_case(tmp_path, monkeypatch, action)
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    final = service.read(workspace, view.id)
    assert len(requests) == 5 and budget.review_calls == 1
    assert all(x["max_tokens"] == 1024 for x in requests[:4])
    assert requests[4]["max_tokens"] == 4096 and "tools" not in requests[4]
    assert [p["phase"] for p in final.provider] == ["agent-decision"] * 4 + ["agent-review"]
    assert all(p["state"] == "COMPLETED" for p in final.provider)
    if action == "BLOCK":
        assert final.status == "FAILED" and final.final_answer is None
    else:
        assert final.status == "COMPLETED"
        assert final.final_answer == (
            "The current synthetic condition was not supplied. [E1]"
            if action == "KEEP"
            else fixture.atom.text + " [E1]"
        )
        from citeweave.evaluation.foundation.agent_live import verify_trace

        assert verify_trace(final.model_dump(mode="json")) == final
    before = len(requests)
    service.execute(workspace, view.id)
    assert len(requests) == before
    with pytest.raises(ValueError):
        service.decision(workspace, view.id, None, requests[0], 4, lambda e: None)


def test_unknown_additional_review_remains_unknown_without_repeat(tmp_path, monkeypatch):
    service, workspace, request, _, requests, budget = setup_case(
        tmp_path, monkeypatch, httpx.ReadTimeout("synthetic")
    )
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    final = service.read(workspace, view.id)
    assert final.status == "UNKNOWN" and final.final_answer is None
    assert len(requests) == 5 and final.provider[-1]["phase"] == "agent-review"
    assert final.provider[-1]["state"] == "UNKNOWN"
    service.execute(workspace, view.id)
    assert len(requests) == 5 and budget.review_calls == 1
    with transaction() as db:
        assert (
            db.scalar(
                select(ProviderPhaseRow.transport_limit).where(
                    ProviderPhaseRow.id == final.provider[-1]["id"]
                )
            )
            == 1
        )


def test_unreported_review_edit_never_publishes_or_falls_back(tmp_path, monkeypatch):
    service, workspace, request, _, requests, budget = setup_case(tmp_path, monkeypatch, "UNREPORTED")
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    final = service.read(workspace, view.id)
    assert final.status == "FAILED" and final.final_answer is None and not final.citations
    assert final.error_code == "generation_review_unreported_edit"
    assert len(requests) == 5 and budget.review_calls == 1
    assert all(p["state"] == "COMPLETED" for p in final.provider)
    validation = next(e for e in final.trace if e["kind"] == "answer_review_validation")
    assert validation["accepted"] is False
    service.execute(workspace, view.id)
    assert len(requests) == 5 and budget.review_calls == 1
