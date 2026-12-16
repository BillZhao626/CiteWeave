"""Isolated PG. Synthetic tasks and model outputs; real role, evidence and publication code."""

import json
from uuid import uuid4

import pytest
import test_conversation_api_postgres as fixtures
import test_conversation_postgres as pg
from conversation_evidence_fixtures import FakeGenerator, FakeModel
from test_navigation_query import catalogue
from test_state_fact_writes import current, draft_wire

from citeweave import conversations as core
from citeweave import history_relevance as role
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence import produce
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_interpretation import InterpretationInput
from citeweave.replacement_binding import DISTINCT_COUNT, separate_count
from citeweave.settings import settings

pytestmark = pg.pytestmark
isolated_pg = pg.isolated_pg
evidence_case = fixtures.evidence_case

OWNER = "Remember that the editor for Opal is Violet."
SUB = "Use Slate instead of Violet for Opal."
SET = "Remember 7 spare tickets for the Atlas trial."
COUNT = "Change the Atlas spare-ticket count to 0."
EXAMPLE = "Remember the example format for Peridot is Decimal."
SHIFT = "Correction: the example format for Peridot is now Hex."
TAIL = " Which command prints the help page?"


@pytest.mark.parametrize(
    "case",
    [
        "count",
        "qualified",
        "separate",
        "set_shift",
        "set_omitted",
        "set_wrong_literal",
        "set_bare",
        "set_withdraw",
        "set_replace",
        "late",
        "after_decode",
        "target_in_tail",
        "other_measure",
        "overlap",
        "wrong_owner",
        "wrong_target",
        "second_question",
        "scope",
        "dotted",
        "path",
        "dotted_edit",
        "dotted_value",
        "substitution",
        "disabled",
        "repeated",
        "inverted",
        "prior_only",
        "replacement_ordinal",
        "shift",
        "dependent",
        "unchosen",
        "other_key",
        "missing_proof",
        "no_tail",
        "numeral",
    ],
)
def test_edit_validation_and_atomic_publication(evidence_case, monkeypatch, tmp_path, case):
    sample, fixture = evidence_case
    ws, cid, template = sample
    key, original, change, target, literal, topic = "atlas.spare_tickets", SET, COUNT, COUNT, "0", "continue"
    occurrence = 0
    tail = TAIL
    if case in {
        "substitution",
        "disabled",
        "repeated",
        "inverted",
        "prior_only",
        "replacement_ordinal",
        "overlap",
        "scope",
        "dotted",
        "path",
        "dotted_edit",
        "dotted_value",
    }:
        key, original, change, target, literal = "opal.editor", OWNER, SUB, "Violet", SUB[4:]
        occurrence = 3
        if case in {"dotted", "path", "dotted_edit", "dotted_value"}:
            occurrence, literal = 0, "Slate"
            if case == "dotted_edit":
                change = change.replace("Opal", "Opal.QA")
            elif case == "dotted_value":
                original = original.replace("Violet", "Violet.B")
            else:
                key = "opal.qa.editor"
                original = original.replace("Opal", "Opal.QA" if case == "dotted" else "Opal/QA")
        if case == "repeated":
            tail = " Does Violet have a help page?"
        if case == "inverted":
            change = "Use Violet instead of Slate for Opal."
            literal = change[4:]
        if case == "prior_only":
            literal = target
        if case == "overlap":
            target = "aa"
            original, change = original.replace("Violet", "aa"), SUB.replace("Violet", "aa")
            literal = change[4:]
            tail = " Which code shows aaa?"
        if case == "scope":
            key = "opal.secondary.editor"
            original = original.replace("Opal", "Opal-QA")
    elif case in {"shift", "dependent", "unchosen", "other_key", "no_tail", "missing_proof"}:
        key, original, change, target, literal, topic = (
            "peridot.example_format",
            EXAMPLE,
            SHIFT,
            SHIFT,
            SHIFT[12:],
            "shift",
        )
        if case == "dependent":
            tail = " What have we selected?"
        if case == "other_key":
            key = "peridot.font"
        if case == "no_tail":
            tail = ""
    elif case == "numeral":
        key, original = "atlas.spare_tickets", "Remember that Atlas has 7 spare tickets."
        change = "Make that 0 tickets for Atlas."
        target, literal, topic = change[:-1], change[10:-1], "shift"
    elif case == "other_measure":
        key, original, change, target, literal = "peridot.accent_color", EXAMPLE, SHIFT, SHIFT, SHIFT[12:]
    elif case == "target_in_tail":
        target = "command"
    elif case in {"qualified", "wrong_owner", "wrong_target", "late", "after_decode"}:
        change = (
            COUNT.replace("spare-ticket", "refundable spare-ticket")
            if case in {"qualified", "late", "after_decode"}
            else COUNT.replace("Atlas", "Atlas2" if case == "wrong_owner" else "Atlas-QA")
        )
        target = change
    elif case == "separate" or case.startswith("set_"):
        change = "Set the Atlas refundable spare-ticket count to 0."
        target, literal = change, change[8:-1]
    elif case == "second_question":
        tail = " Which command reports 9?"
        literal = "9"

    old = pg.StateValue(id=uuid4(), kind="constraint", key=key, value=original)
    first = pg.history_accept(
        sample, put=(old,), question=original, signals=pg.ResolvedSignals(constraints=(original,))
    )
    body = template.model_copy(update=dict(expected_head=first.id, question=change + tail))
    ask = core.admit(ws, cid, "replacement", body, pg.execution())
    query = pg.HistoryQuery(scope=body.scope, expected_head=first.id)
    hist = pg.read_history(ws, cid, query, permit=pg.LocalHistoryRead(), candidate_mode=True)
    ctx = InterpretationInput(
        conversation_id=cid, turn_id=ask.turn_id, request=body, previous=first, history=hist
    )
    for k, v in dict(
        interpretation_contract="relevance-v10",
        interpretation_state_actions=True,
        interpretation_state_writes=True,
        interpretation_state_replacements=True,
        interpretation_memory_lifecycle=True,
        interpretation_state_use_profile="exclusive-return-v2",
        turn_memory="lifecycle-v4",
    ).items():
        monkeypatch.setattr(settings(), k, v)
    monkeypatch.setattr(
        settings(), "turn_replacement_binding", case not in {"disabled", "late", "after_decode"}
    )
    sources = [] if case == "unchosen" else [first.state.source]
    raw = draft_wire(
        ctx,
        *sources,
        topic=topic,
        facts=[],
        put=[],
        ambiguities=[],
        corrections=[],
        references=[],
        state_uses=[
            dict(
                use="replace_target",
                item_id=str(old.id),
                mention=dict(quote=target, occurrence=occurrence),
                replacement=dict(quote=literal, occurrence=1 if case == "replacement_ordinal" else 0),
            )
        ],
    )
    separate = case == "separate" or case.startswith("set_")
    if separate and case != "set_replace":
        omit = case in {"set_omitted", "set_withdraw"}
        field = (
            literal
            if case not in {"set_wrong_literal", "set_bare"}
            else ("count to 0" if case == "set_wrong_literal" else "0")
        )
        withdraw = case == "set_withdraw"
        raw = draft_wire(
            ctx,
            *([first.state.source] if withdraw else []),
            topic="shift" if case == "set_shift" else "continue",
            facts=[] if omit else [current(field, "constraint")],
            put=[] if omit else [dict(fact_index=0, key="atlas.refundable_spare_tickets")],
            ambiguities=[],
            corrections=[],
            references=[],
            state_uses=[
                dict(use="invalidate_target", item_id=str(old.id), mention=dict(quote=change, occurrence=0))
            ]
            if withdraw
            else [],
        )
    if case in {"separate", "count", "shift", "wrong_owner"}:

        def messages(active):
            monkeypatch.setattr(settings(), "turn_replacement_binding", active)
            return role.candidate_messages(
                ctx, role.CandidateHistory(query=query, history=hist), navigation=catalogue(fixture)
            )

        off, on = messages(False), messages(True)
        assert on[1] == off[1]
        assert on[0]["content"] == off[0]["content"] + ("\n\n" + DISTINCT_COUNT if separate else "")
        if separate:
            for other in ("overall", "current", "new", "total", "original"):
                assert not separate_count(body.question.replace("refundable", other), hist.state_projection)
            assert not separate_count(body.question.replace("Atlas", "Atlas2"), hist.state_projection)
            assert not separate_count(body.question, hist.state_projection * 2)
            assert not separate_count(
                body.question.replace(" Which", " Undo that. Which"), hist.state_projection
            )
    monkeypatch.setattr(role, "ROOT", tmp_path)
    if case == "missing_proof":
        (tmp_path / ".runtime").write_text("not writable as directory", encoding="utf8")
    writer = FakeGenerator()

    def run():
        resolved, draft, _ = role.resolve_response(
            raw,
            context=ctx,
            candidates=role.CandidateHistory(query=query, history=hist),
            run_id=ask.id,
            navigation=catalogue(fixture),
        )
        if case == "after_decode":
            monkeypatch.setattr(settings(), "turn_replacement_binding", True)
        answer, decision = produce(
            ws,
            ask.id,
            resolved,
            draft=draft,
            retriever=StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch),
            generator=writer,
            max_input_bytes=131072,
        )
        return resolved, draft, answer, decision

    if case == "late":
        resolved, draft, answer, decision = run()
        monkeypatch.setattr(settings(), "turn_replacement_binding", True)
        with pytest.raises(CoreConflict, match="replacement_count_unit"):
            core.accept(
                *pg.finish_args(sample, ask),
                answer,
                pg.StateSnapshot(source_turn_id=ask.turn_id, previous_snapshot_id=first.id),
                delta=decision.delta,
                interpretation=(resolved, draft),
            )
        assert core.read_conversation(ws, cid).head == first
        return
    if case == "separate":
        resolved, draft, answer, decision = run()
        assert decision.mode == "USE_ORIGINAL" and decision.selected_query == body.question
        assert not decision.delta.deactivate and len(writer.inputs) == 1
        receipt = core.accept(
            *pg.finish_args(sample, ask),
            answer,
            pg.StateSnapshot(source_turn_id=ask.turn_id, previous_snapshot_id=first.id),
            delta=decision.delta,
            interpretation=(resolved, draft),
        )
        fixtures.engine().dispose()
        assert core.read_conversation(ws, cid).head == receipt
        assert [(e.item.key, e.item.value) for e in receipt.state.entries if e.active] == [
            (old.key, old.value),
            ("atlas.refundable_spare_tickets", literal),
        ]
        return
    if case not in {"count", "substitution", "shift", "numeral"}:
        with pytest.raises(CoreConflict) as blocked:
            run()
        if case == "missing_proof":
            assert "receipt_unavailable" in str(blocked.value)
        assert not writer.inputs
        assert core.read_conversation(ws, cid).head == first
        return
    resolved, draft, answer, decision = run()
    assert decision.mode == "USE_ORIGINAL" and decision.selected_query == body.question
    assert decision.delta.topic_relation == "continue" and not decision.delta.deactivate
    (new,) = decision.delta.put
    assert (new.key, new.value, new.replaces) == (key, literal, (old.id,))
    assert not [fact for fact in decision.facts if fact.source]
    assert core.read_conversation(ws, cid).head == first
    receipt = json.loads(
        (
            tmp_path
            / ".runtime"
            / "interpretation-state-action-representations"
            / str(ask.id)
            / "receipt.json"
        ).read_bytes()
    )
    if case != "count":
        assert any(x["kind"] == "explicit-replacement-binding-v1" for x in receipt["repairs"])
    assert len(writer.inputs) == 1
    result = core.accept(
        *pg.finish_args(sample, ask),
        answer,
        pg.StateSnapshot(source_turn_id=ask.turn_id, previous_snapshot_id=first.id),
        delta=decision.delta,
        interpretation=(resolved, draft),
    )
    fixtures.engine().dispose()
    assert core.read_conversation(ws, cid).head == result
    assert [e.item for e in result.state.entries if e.active] == [new]
    assert result.state.entries[0].change == "superseded"
    assert core.admit(ws, cid, "replacement", body, pg.execution()).id == ask.id
