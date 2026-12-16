"""Real isolated PG, controlled role/Writer and explicitly authored history."""

import json
from uuid import uuid4

import pytest
import test_conversation_api_postgres as fixtures
import test_conversation_postgres as pg
from conversation_evidence_fixtures import FakeGenerator, FakeModel
from test_state_fact_writes import draft_wire

from citeweave import conversations as core
from citeweave import history_relevance as role
from citeweave.context_inspection import assembly_observation
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence import produce
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_interpretation import InterpretationInput
from citeweave.conversation_public import trace_view
from citeweave.generation_context import generation_user_content
from citeweave.navigation_catalogue import load_navigation_catalogue
from citeweave.settings import settings

pytestmark = pg.pytestmark
isolated_pg = pg.isolated_pg
evidence_case = fixtures.evidence_case

FIRST = "How many seats did we save for Cedar?"
LAST = "What does agent.schedule() return?"


@pytest.mark.parametrize(
    "mode",
    [
        "off",
        "bindings",
        "document",
        "conditional",
        "unbound",
        "dependent",
        "prefix_symbol",
        "compound",
        "extra",
        "history_symbol",
        "missing",
        "changed",
        "disabled",
        "duplicate",
        "wrong-source",
        "overlap",
        "trailing_operation",
        "old-reference",
        "shared_subject",
        "shared_inside",
        "foreign_subject",
        "partial_subject",
        "mixed_subject",
        "extra_qualifier",
        "bare_object",
        "ambiguous_first",
        "misbound_first",
        "personal_tail",
        "conditional_object",
    ],
)
def test_bound_lookup(evidence_case, monkeypatch, tmp_path, mode):
    sample, fixture = evidence_case
    workspace, cid, template = sample
    initial = "Cedar has 4 seats" if mode != "history_symbol" else "Cedar uses agent.schedule"
    old = pg.StateValue(id=uuid4(), kind="constraint", key="cedar.seats", value=initial)
    second = pg.StateValue(
        id=uuid4(), kind="constraint", key="cedar.outdoor", value="Cedar has 0 outdoor seats"
    )
    if mode == "mixed_subject":
        second = second.model_copy(update={"key": "cedar2.outdoor", "value": "Cedar2 has 0 outdoor seats"})
    shared = mode in {
        "shared_subject",
        "shared_inside",
        "foreign_subject",
        "partial_subject",
        "mixed_subject",
        "extra_qualifier",
    }
    items = (old, second) if shared or mode in ("conditional", "overlap") else (old,)
    first = pg.history_accept(
        sample,
        put=items,
        question=initial + " and " + second.value,
        signals=pg.ResolvedSignals(constraints=tuple(i.value for i in items)),
    )
    clause = FIRST
    tail = LAST
    if mode == "conditional":
        clause = "How many seats did we save for Cedar and how many outdoor seats?"
        tail = "If a client calls agent.schedule(), what value should it expect?"
    if shared:
        owner = {
            "foreign_subject": "Elm",
            "partial_subject": "Cedar.Prod",
            "extra_qualifier": "Cedar on weekdays",
        }.get(mode, "Cedar")
        clause = f"For {owner}, how many seats did we save and how many outdoor seats?"
    if mode == "bare_object":
        tail = "If a client calls agent.schedule(), can it return it?"
    if mode == "conditional_object":
        tail = "If a client calls agent.schedule(), should a user reuse it?"
    if mode == "personal_tail":
        tail = "Can I use agent.schedule()?"
    if mode == "ambiguous_first":
        clause = "What does Cedar support?"
    if mode == "misbound_first":
        clause = "How many seats did we save and how does HTTP work?"
    if mode == "dependent":
        tail = "Will that number work with agent.schedule()?"
    if mode == "prefix_symbol":
        clause = "How many calls to agent.enqueue() did we save?"
    if mode == "compound":
        tail += " Can I pass a tuple?"
    if mode == "extra":
        tail = "Which arguments are supported?"
    if mode == "trailing_operation":
        tail = "Remove Cedar. " + tail
    question = clause + " " + tail
    body = template.model_copy(update=dict(expected_head=first.id, question=question))
    ask = core.admit(workspace, cid, "lookup", body, pg.execution())
    query = pg.HistoryQuery(scope=body.scope, expected_head=first.id)
    h = pg.read_history(workspace, cid, query, permit=pg.LocalHistoryRead(), candidate_mode=True)
    ctx = InterpretationInput(
        conversation_id=cid, turn_id=ask.turn_id, request=body, previous=first, history=h
    )
    for key, val in dict(
        interpretation_contract="relevance-v10",
        interpretation_state_actions=True,
        interpretation_state_writes=True,
        interpretation_state_replacements=True,
        interpretation_memory_lifecycle=True,
        interpretation_state_use_profile="exclusive-return-v2",
        turn_memory="lifecycle-v4",
        turn_lookup_evidence=mode if mode in ("off", "bindings") else "document",
    ).items():
        monkeypatch.setattr(settings(), key, val)
    monkeypatch.setattr(role, "ROOT", tmp_path)
    parts = clause.split(" and ") if mode == "conditional" else [clause] * len(items)
    if shared:
        parts = clause[:-1].split(" and ")
        if mode != "shared_inside":
            parts[0] = parts[0].split(", ")[1]
    if mode == "unbound":
        parts[0] = "Cedar"
    if mode == "old-reference":
        parts[0] = tail
    raw = draft_wire(
        ctx,
        first.state.source,
        topic="continue",
        dependency="required",
        facts=[],
        put=[],
        references=[],
        ambiguities=[],
        corrections=[],
        state_uses=[
            dict(use="inherit_value", item_id=str(item.id), mention=dict(quote=part, occurrence=0))
            for item, part in zip(items, parts, strict=True)
        ],
    )
    nav = load_navigation_catalogue(workspace, body.scope)
    candidates = role.CandidateHistory(query=query, history=h)
    revised, draft, _ = role.resolve_response(
        raw, context=ctx, candidates=candidates, run_id=ask.id, navigation=nav
    )
    writer = FakeGenerator()
    queries = []

    class Model(FakeModel):
        def query_tokens(self, question):
            queries.append(question)
            return super().query_tokens(question)

    answer, decision = produce(
        workspace,
        ask.id,
        revised,
        draft=draft,
        retriever=StructuralEvidenceRetriever(model=Model(), branch_query=fixture.branch),
        generator=writer,
        max_input_bytes=131072,
    )
    full = question + "\n" + "\n".join(i.value for i in items)
    expected = mode in {
        "document",
        "conditional",
        "shared_subject",
        "shared_inside",
        "missing",
        "changed",
        "disabled",
        "duplicate",
        "wrong-source",
    }
    assert [f.value for f in decision.facts] == [i.value for i in items]
    assert decision.selected_query == full and not decision.delta.put and not decision.delta.deactivate
    assert len(decision.bindings) == (0 if mode in ("off", "overlap") else len(items))
    assert queries[0] == full
    (sent,) = writer.inputs
    assert sent.retrieval_query == answer.trace.selected_query == (tail if expected else full)
    body_wire, pack = generation_user_content(sent).split("\n", 1)
    task = json.loads(body_wire)
    assert task["original_question"] == question and task["validated_query"] == full
    assert task.get("actual_retrieval_query") == (tail if expected else None)
    assert [e["item"]["id"] for e in task["working_state"]] == [str(i.id) for i in items]
    assert pack == answer.evidence_pack.prompt_json

    def commit(product):
        return core.accept(
            *pg.finish_args(sample, ask),
            product,
            pg.StateSnapshot(source_turn_id=ask.turn_id, previous_snapshot_id=first.id),
            delta=decision.delta,
            interpretation=(revised, draft),
        )

    if mode in {"missing", "changed", "disabled", "duplicate", "wrong-source"}:
        altered = answer.model_copy(deep=True)
        decisions = altered.evidence_pack.decisions
        (proof,) = [p for p in decisions if p.get("reason") == "bound_lookup_search_v1"]
        if mode == "missing":
            decisions.remove(proof)
        elif mode == "changed":
            proof["projected_query"] = "other query"
        elif mode == "duplicate":
            decisions.append(proof)
        elif mode == "wrong-source":
            proof["start"] += 1
        elif mode == "disabled":
            monkeypatch.setattr(settings(), "turn_lookup_evidence", "off")
        # Also recompute the untrusted digest. Validation must rebuild the proof.
        from citeweave.catalog import fingerprint

        altered = altered.model_copy(
            update={
                "trace": altered.trace.model_copy(
                    update={"evidence_identity": fingerprint(altered.evidence_pack.model_dump(mode="json"))}
                )
            }
        )
        with pytest.raises(CoreConflict):
            commit(altered)
        assert core.read_conversation(workspace, cid).head == first
        return
    result = commit(answer)
    fixtures.engine().dispose()
    final = core.read_run_id(workspace, cid, ask.id)
    assert final.accepted == result and result.state.entries == first.state.entries
    projection = assembly_observation(result, trace_view(final), decision, revised)
    assert projection.interpreted_query == full and projection.separated_lookup == expected
    assert projection.total_rows == len(answer.evidence_pack.spans)
    assert not projection.changes
    if mode == "document":
        for field, forged in (
            ("selected_query", full),
            ("acceptance_id", uuid4()),
            ("evidence_pack_identity", "0" * 64),
        ):
            with pytest.raises(ValueError, match="context_"):
                assembly_observation(
                    result, trace_view(final).model_copy(update={field: forged}), decision, revised
                )
    assert core.admit(workspace, cid, "lookup", body, pg.execution()).id == ask.id
