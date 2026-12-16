"""Exercise the selected-count path from role validation through a real atomic head."""

import json
from uuid import uuid4

import pytest
import test_conversation_api_postgres as fixtures
import test_conversation_postgres as pg
from conversation_evidence_fixtures import FakeGenerator, FakeModel
from test_corrected_count import CORRECTION, DECLARATION, ITEM, QUESTION, QUOTE
from test_navigation_query import catalogue
from test_state_fact_writes import draft_wire

from citeweave import conversations as core
from citeweave import history_relevance as role
from citeweave.conversation_evidence import produce
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_interpretation import InterpretationInput
from citeweave.settings import settings

pytestmark = pg.pytestmark
isolated_pg = pg.isolated_pg
evidence_case = fixtures.evidence_case


@pytest.mark.parametrize(
    "case", ["selected", "disabled", "elsewhere", "different_mention", "old_question", "narrower_unit"]
)
def test_binding_retains_correction_provenance_and_only_active_intent(
    case, evidence_case, monkeypatch, tmp_path
):
    sample, fixture = evidence_case
    ws, cid, template = sample
    old = pg.StateValue(id=uuid4(), kind="constraint", key=ITEM.key, value=DECLARATION)
    first = pg.history_accept(sample, put=(old,), question=DECLARATION)
    edit = (
        CORRECTION.replace("spare-ticket", "refundable spare-ticket")
        if case == "narrower_unit"
        else CORRECTION
    )
    replace = template.model_copy(update=dict(expected_head=first.id, question=edit))
    run = core.admit(ws, cid, "edit", replace, pg.execution())
    new = pg.StateValue(id=uuid4(), kind="constraint", key=ITEM.key, value=ITEM.value, replaces=(old.id,))
    delta = pg.ResolvedConversationDelta(
        source_turn_id=run.turn_id,
        previous_snapshot_id=first.id,
        put=(new,),
        topic_relation="continue",
        relations=(
            pg.HistoryRelation(kind="correction", target=first.state.source, state_item_ids=(old.id,)),
        ),
    )
    head = core.accept(
        *pg.finish_args(sample, run),
        pg.ProducedResult(kind="clarification", text="Synthetic control"),
        pg.StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=first.id),
        delta=delta,
    )
    q = QUESTION
    if case == "elsewhere":
        q = q.replace("select?", "select for Atlas-QA?")
    if case == "old_question":
        q = q.replace("did we select", "did we previously select")
    body = template.model_copy(update=dict(expected_head=head.id, question=q))
    ask = core.admit(ws, cid, "ask", body, pg.execution())
    query = pg.HistoryQuery(scope=body.scope, expected_head=head.id)
    history = pg.read_history(ws, cid, query, permit=pg.LocalHistoryRead(), candidate_mode=True)
    ctx = InterpretationInput(
        conversation_id=cid, turn_id=ask.turn_id, request=body, previous=head, history=history
    )
    monkeypatch.setattr(role, "ROOT", tmp_path)
    for key, val in dict(
        interpretation_contract="relevance-v10",
        interpretation_state_actions=True,
        interpretation_state_writes=True,
        interpretation_state_replacements=True,
        interpretation_memory_lifecycle=True,
        interpretation_state_use_profile="exclusive-return-v2",
        turn_memory="lifecycle-v4",
        turn_recent_correction=False if case == "disabled" else "selected-count",
    ).items():
        monkeypatch.setattr(settings(), key, val)
    ref = dict(quote=QUOTE, occurrence=0)
    raw = draft_wire(
        ctx,
        head.state.source,
        topic="continue",
        dependency="required",
        facts=[],
        corrections=[],
        put=[],
        ambiguities=[],
        references=[dict(mention=ref)],
        state_uses=[
            dict(
                item_id=str(new.id),
                use="inherit_value",
                mention=dict(quote="trial", occurrence=0) if case == "different_mention" else ref,
            )
        ],
    )
    resolved, draft, _ = role.resolve_response(
        raw,
        context=ctx,
        candidates=role.CandidateHistory(query=query, history=history),
        run_id=ask.id,
        navigation=catalogue(fixture),
    )
    writer = FakeGenerator()
    answer, decision = produce(
        ws,
        ask.id,
        resolved,
        draft=draft,
        retriever=StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch),
        generator=writer,
        max_input_bytes=131072,
    )
    if case == "selected":
        assert answer.kind == "documentary_answer" and decision.selected_query == q + "\n" + ITEM.value
        (request,) = writer.inputs
        assert [e.item for e in request.working_state] == [new]
        assert {s.source for s in request.history} == {first.state.source, head.state.source}
        assert not decision.delta.put and not decision.delta.deactivate
        assert [f.value for f in decision.facts if f.source] == [new.value]
        assert json.loads(raw)["references"] == [dict(mention=ref)]
    else:
        assert answer.kind == "clarification" and not writer.inputs
    result = core.accept(
        *pg.finish_args(sample, ask),
        answer,
        pg.StateSnapshot(source_turn_id=ask.turn_id, previous_snapshot_id=head.id),
        delta=decision.delta,
        interpretation=(resolved, draft),
    )
    fixtures.engine().dispose()
    assert core.read_conversation(ws, cid).head == result
    assert [
        (e.item.key, e.item.value) for e in result.state.entries if e.active and e.item.kind == "constraint"
    ] == [(ITEM.key, ITEM.value)]
    assert core.admit(ws, cid, "ask", body, pg.execution()).id == ask.id
