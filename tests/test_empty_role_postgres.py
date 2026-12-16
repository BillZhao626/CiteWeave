"""PostgreSQL publication for the independent empty-role switch. Local transport only."""

import json

import httpx
import pytest
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import runtime

from citeweave import conversations as core
from citeweave.conversation_contract import CoreConflict
from citeweave.settings import settings


@pytest.mark.parametrize("case", ["empty", "disabled", "null", "ambiguous", "write", "other", "previous"])
def test_missing_roles_cannot_hide_an_action_or_history(evidence_case, monkeypatch, case):
    cfg = settings()
    for name in (
        "interpretation_state_writes",
        "interpretation_state_actions",
        "interpretation_memory_lifecycle",
        "interpretation_state_replacements",
    ):
        monkeypatch.setattr(cfg, name, True)
    monkeypatch.setattr(cfg, "interpretation_state_use_profile", "exclusive-return-v2")
    monkeypatch.setattr(cfg, "interpretation_contract", "relevance-v10")
    monkeypatch.setattr(cfg, "turn_memory", "off")
    monkeypatch.setattr(cfg, "turn_empty_roles", case != "disabled")
    sample, fixture = evidence_case

    def create(prev=None):
        question = "For Device A, explain receiver behavior."
        request = sample[2].model_copy(
            update={"question": question, "expected_head": prev.id if prev else None}
        )
        wire = dict(
            topic_relation="shift",
            dependency="none",
            relevant_sources=[],
            facts=[],
            references=[],
            ambiguities=[],
            put=[],
            corrections=[],
            navigation_queries=[],
            turn_task=dict(kind="task", value=question, origin=dict(type="current", occurrence=0)),
        )
        if case == "null":
            wire["state_uses"] = None
        if case == "ambiguous":
            wire["ambiguities"] = [{}]
        if case == "write":
            wire["facts"] = [dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0))]
            wire["put"] = [dict(key="current.device", fact_index=0, replaces=[])]
        if case == "other":
            wire["turn_task"]["value"] = "A different request"
        raw = iter((json.dumps(wire), fixture.atom.text + " [E1]"))

        def reply(_):
            answer = dict(choices=[dict(delta=dict(content=next(raw)), finish_reason="stop")])
            return httpx.Response(200, text="data: " + json.dumps(answer) + "\n\ndata: [DONE]\n\n")

        return runtime(((*sample[:2], request), fixture), monkeypatch, draft=False, response=reply)

    worker, run, calls = create()
    before = None
    if case in {"empty", "previous"}:
        before = worker.execute(sample[0], run)
        assert not before.state.entries
        assert len(calls) == 2 and before.result.answer.citations == [fixture.citation]
        assert core.read_run_id(*sample[:2], run.id).accepted == before
        assert core.read_conversation(*sample[:2]).head == before
        if case == "empty":
            return
        worker, run, calls = create(before)

    with pytest.raises(CoreConflict):
        worker.execute(sample[0], run)
    assert len(calls) == 1
    assert core.read_run_id(*sample[:2], run.id).accepted is None
    assert core.read_conversation(*sample[:2]).head == before
