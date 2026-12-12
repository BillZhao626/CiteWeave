"""Real PG/runtime/Acceptance with authored HTTP replies; zero provider sends."""

import json

import httpx
import pytest
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import runtime

from citeweave import conversations as core
from citeweave.settings import settings


@pytest.mark.parametrize("state_use_profile", ["legacy-v1", "exclusive-v1", "exclusive-return-v2"])
def test_current_write_replacement_and_withdrawal_publish_atomic_scoped_state(
    evidence_case, monkeypatch, state_use_profile
):
    monkeypatch.setattr(settings(), "interpretation_state_use_profile", state_use_profile)
    for name in (
        "interpretation_state_writes",
        "interpretation_state_actions",
        "interpretation_memory_lifecycle",
        "interpretation_state_replacements",
    ):
        monkeypatch.setattr(settings(), name, True)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v10")
    sample, fixture = evidence_case

    def advance(
        question,
        *,
        previous=None,
        facts=(),
        put=(),
        actions=(),
        relation=None,
        sources=None,
        dependency="none",
    ):
        request = sample[2].model_copy(
            update={"question": question, "expected_head": previous.id if previous else None}
        )
        wire = dict(
            topic_relation=relation or ("continue" if previous else "shift"),
            dependency=dependency,
            turn_task=dict(kind="task", value=question, origin=dict(type="current", occurrence=0)),
            relevant_sources=sources
            if sources is not None
            else [previous.state.source.model_dump(mode="json")]
            if previous
            else [],
            navigation_queries=[],
            facts=list(facts),
            put=list(put),
            corrections=[],
            state_actions=list(actions),
        )
        if state_use_profile != "legacy-v1":
            wire["state_uses"] = []
            for action in wire.pop("state_actions"):
                declaration = dict(action)
                declaration["use"] = {
                    "retain": "inherit_value",
                    "replace": "replace_target",
                    "withdraw": "invalidate_target",
                    "restore": "restore_value",
                }[declaration.pop("action")]
                wire["state_uses"].append(declaration)
        responses = iter((json.dumps(wire), fixture.atom.text + " [E1]"))

        def reply(_):
            return httpx.Response(
                200,
                text="data: "
                + json.dumps(dict(choices=[dict(delta=dict(content=next(responses)), finish_reason="stop")]))
                + "\n\ndata: [DONE]\n\n",
            )

        worker, run, calls = runtime(
            ((sample[0], sample[1], request), fixture), monkeypatch, draft=False, response=reply
        )
        acceptance = worker.execute(sample[0], run)
        durable = core.read_run_id(*sample[:2], run.id)
        assert durable.run.status == "ACCEPTED" and durable.accepted == acceptance
        assert core.read_conversation(*sample[:2]).head == acceptance
        assert len(calls) == 2 and acceptance.result.answer.citations == [fixture.citation]
        return acceptance

    first = advance(
        "Remember Device A uses mode X. Explain receiver behavior.",
        facts=[
            dict(kind="constraint", value="Device A uses mode X", origin=dict(type="current", occurrence=0))
        ],
        put=[dict(fact_index=0, key="device-a.mode")],
    )
    old = next(e for e in first.state.entries if e.active)
    current = first
    if state_use_profile == "exclusive-return-v2":
        shifted = advance(
            "Separate question: explain receiver behavior.", previous=first, relation="shift", sources=[]
        )
        assert not any(e.active for e in shifted.state.entries)
        current = advance(
            "Back to Device A: explain its receiver behavior.",
            previous=shifted,
            relation="return",
            dependency="required",
            sources=[first.state.source.model_dump(mode="json")],
            actions=[
                dict(item_id=str(old.item.id), action="restore", mention=dict(quote="Device A", occurrence=0))
            ],
        )
        restored = next(e for e in current.state.entries if e.active)
        assert restored.item.key == old.item.key and restored.item.id != old.item.id
        assert not next(e for e in current.state.entries if e.item.id == old.item.id).active
        old = restored
    second = advance(
        "Change Device A to mode Y. Explain receiver behavior.",
        previous=current,
        actions=[
            dict(
                item_id=str(old.item.id),
                action="replace",
                mention=dict(quote="Change Device A to mode Y", occurrence=0),
                replacement=dict(quote="Device A to mode Y", occurrence=0),
            )
        ],
    )
    assert not next(e for e in second.state.entries if e.item.id == old.item.id).active
    new = next(e for e in second.state.entries if e.active)
    assert new.item.key == old.item.key and new.item.replaces == (old.item.id,)
    assert new.item.value == "Device A to mode Y" and new.introduced_by == second.state.source
    assert second.result.trace.selected_query == "Change Device A to mode Y. Explain receiver behavior."
    third = advance(
        "Withdraw Device A setting. Explain receiver behavior.",
        previous=second,
        actions=[
            dict(
                item_id=str(new.item.id),
                action="withdraw",
                mention=dict(quote="Withdraw Device A setting", occurrence=0),
            )
        ],
    )
    assert not any(e.active for e in third.state.entries)
    assert (
        next(e for e in third.state.entries if e.item.id == new.item.id).introduced_by == second.state.source
    )
    assert first.state.entries[0].active  # Immutable earlier Acceptance is unchanged.
