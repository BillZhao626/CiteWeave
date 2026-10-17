"""Authored finite-loop controls; they are not model answer quality evidence."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_a12_research import citation

from citeweave import agent_acquisition as module
from citeweave.agent_acquisition import ContinuationOpportunity, continuation_hint
from citeweave.agent_contract import AgentRequest, ToolResult
from citeweave.agent_runtime import run_loop
from citeweave.conversation_contract import CoreConflict


class Base:
    def prepare(self, body, request, step, record, profile, finalize=False):
        self.final_phase = finalize or step == 3
        if self.final_phase:
            body["tool_choice"] = "none"
        return body


class Tools(ContinuationOpportunity, Base):
    def __init__(self):
        self.c = citation("Original unfinished condition", label="E1")
        self.citations = {str(self.c.evidence_id): self.c}
        self.visible_labels = {"E1"}
        self.scope = SimpleNamespace(version_ids=(self.c.document_version_id,))
        self.workspace = self.c.span.scope.workspace_id

    def inventory_message(self):
        return dict(role="user", content="Authored scope inventory")

    def schemas(self):
        return []

    def execute(self, call):
        return ToolResult(
            call_id=call["id"], tool="read_evidence_span", status="OK", validation="AUTHORED_FIXTURE", data={}
        )

    def observation(self, result):
        return "AUTHORED_EXACT_RESULT"

    def final_answer(self, raw):
        return raw, {"fixture": True}


def hint(tools):
    return dict(
        tool="read_evidence_span",
        arguments=dict(
            document_version_id=str(tools.c.document_version_id),
            evidence_id=str(tools.c.evidence_id),
            forward_children=3,
            adjacent_children=0,
        ),
        basis=dict(semantic_completeness="NOT_ASSESSED"),
    )


def test_only_visible_cited_nonterminal_lines_can_create_one_opportunity(monkeypatch):
    tools = Tools()
    seen = []

    def metadata(workspace, scope, candidates, visible):
        seen.append(candidates)
        return hint(tools) if candidates else None

    monkeypatch.setattr(module, "continuation_hint", metadata)
    assert tools.acquisition_feedback("[E999]", step=0, decisions_remaining=3, tools_remaining=6) is None
    value = tools.acquisition_feedback("partial [E1]", step=1, decisions_remaining=2, tools_remaining=4)
    assert seen[-1] == [tools.c] and value["suggested_read"]["arguments"]["evidence_id"] == str(
        tools.c.evidence_id
    )
    assert tools.acquisition_feedback("again [E1]", step=1, decisions_remaining=2, tools_remaining=4) is None


@pytest.mark.parametrize("decisions,remaining", [(1, 6), (3, 0)])
def test_final_slot_and_exhausted_tool_budget_never_add_an_iteration(monkeypatch, decisions, remaining):
    monkeypatch.setattr(module, "continuation_hint", lambda *args: pytest.fail("no metadata read permitted"))
    assert (
        Tools().acquisition_feedback("[E1]", step=2, decisions_remaining=decisions, tools_remaining=remaining)
        is None
    )


def test_finished_or_unknown_prefix_citations_do_not_consume_anchor_read_bound(monkeypatch):
    tools = Tools()
    for i in range(2, 15):
        c = citation("Already complete sentence.", label=f"E{i}")
        tools.citations[f"finished-{i}"] = c
        tools.visible_labels.add(c.label)
    seen = []

    def metadata(workspace, scope, candidates, visible):
        seen.append(candidates)
        return hint(tools) if candidates else None

    monkeypatch.setattr(module, "continuation_hint", metadata)
    raw = " ".join(f"[E{i}]" for i in range(2, 15)) + " [E999] incomplete [E1]"
    assert tools.acquisition_feedback(raw, step=1, decisions_remaining=2, tools_remaining=4)
    assert seen == [[tools.c]]


def test_only_twelve_eligible_anchors_reach_published_metadata(monkeypatch):
    tools = Tools()
    for i in range(2, 17):
        c = citation("Unfinished condition", label=f"E{i}")
        tools.citations[f"unfinished-{i}"] = c
        tools.visible_labels.add(c.label)
    seen = []
    monkeypatch.setattr(module, "continuation_hint", lambda w, s, cs, ids: seen.append(cs))
    raw = " ".join(f"[E{i}]" for i in range(1, 17))
    assert tools.acquisition_feedback(raw, step=1, decisions_remaining=2, tools_remaining=4) is None
    assert len(seen[0]) == 12


def test_cross_version_metadata_denied_before_database_contact():
    c = citation()
    with pytest.raises(CoreConflict, match="agent_version_denied"):
        continuation_hint(c.span.scope.workspace_id, SimpleNamespace(version_ids=(uuid4(),)), [c], set())


def test_deferred_stop_keeps_native_tool_origin_and_exact_four_decision_cap(monkeypatch):
    tools = Tools()
    monkeypatch.setattr(module, "continuation_hint", lambda *a: hint(tools))
    request = AgentRequest(
        goal="Original authored question",
        scope=dict(kb_id=tools.c.span.scope.kb_id, version_ids=[tools.c.document_version_id]),
    )
    traces = []
    bodies = []

    def decide(body, step):
        bodies.append(body)
        message = dict(role="assistant", content="Supported [E1]")
        finish = "stop"
        if step == 1:
            finish = "tool_calls"
            message["content"] = None
            message["tool_calls"] = [
                dict(
                    id="actual-authored-model-call",
                    type="function",
                    function=dict(name="read_evidence_span", arguments=json.dumps(hint(tools)["arguments"])),
                )
            ]
        return dict(choices=[dict(finish_reason=finish, message=message)])

    outcome = run_loop(request, tools, decide, traces.append, context_profile="a13-2048")
    assert outcome.status == "COMPLETED" and len(bodies) == 4
    assert len([e for e in traces if e["kind"] == "acquisition_deferred"]) == 1
    actual = [e for e in traces if e["kind"] == "tool_result"]
    assert len(actual) == 1 and actual[0]["proposal"]["id"] == "actual-authored-model-call"
    assert bodies[1]["tool_choice"] == "auto" and bodies[3]["tool_choice"] == "none"
    assert "observed_continuation_guidance" in bodies[1]["messages"][2]["content"]
    assert "observed_continuation_guidance" not in bodies[3]["messages"][2]["content"]
