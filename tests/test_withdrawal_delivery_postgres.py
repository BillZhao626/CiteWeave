"""A past removal can explain a clarification without being selected for inheritance."""

from uuid import uuid4

import pytest
import test_conversation_postgres as pg

from citeweave import conversations as core
from citeweave.conversation_evidence import produce
from citeweave.conversation_interpretation import (
    Ambiguity,
    InterpretationDraft,
    InterpretationInput,
    TextSpan,
)
from citeweave.settings import settings

pytestmark = pg.pytestmark
isolated_pg = pg.isolated_pg
sample = pg.sample


def removed_setting(sample, monkeypatch, prefix, question):
    cfg = settings()
    monkeypatch.setattr(cfg, "turn_memory", "lifecycle-v4")
    monkeypatch.setattr(cfg, "interpretation_state_use_profile", "exclusive-return-v2")
    monkeypatch.setattr(cfg, "turn_note_attribution", True)
    workspace, cid, template = sample
    fact = "storage class of Mire is bronze"
    item = pg.StateValue(id=uuid4(), key="mire.storage_class", kind="constraint", value=prefix + fact)
    first = pg.history_accept(sample, put=(item,), question="Save that the " + fact + ".")
    ref = first.state.source
    change = template.model_copy(
        update=dict(expected_head=first.id, question="Clear the storage class for Mire.")
    )
    run = core.admit(workspace, cid, "remove", change, pg.execution())
    old = pg.ResolvedConversationDelta(
        source_turn_id=run.turn_id,
        previous_snapshot_id=first.id,
        relations=(pg.HistoryRelation(kind="correction", target=ref, state_item_ids=(item.id,)),),
        topic_relation="continue",
        deactivate=(item.id,),
    )
    head = core.accept(
        *pg.finish_args(sample, run),
        pg.ProducedResult(kind="clarification", text="Synthetic control"),
        pg.StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=first.id),
        delta=old,
    )
    body = template.model_copy(update=dict(question=question, expected_head=head.id))
    attempt = core.admit(workspace, cid, "ask", body, pg.execution())
    history = pg.read_history(
        workspace,
        cid,
        pg.HistoryQuery(expected_head=head.id, scope=body.scope),
        permit=pg.LocalHistoryRead(),
        candidate_mode=True,
    )
    assert not history.selected and len(history.candidates) == 1
    ctx = InterpretationInput(
        conversation_id=cid, turn_id=attempt.turn_id, request=body, previous=head, history=history
    )
    return first, head, attempt, ctx


def altered_history(ctx, ref):
    history = ctx.history
    group = history.candidates[0]
    altered = tuple(
        s.model_copy(
            update=dict(
                request=s.request.model_copy(update=dict(question=s.request.question + " Additional text."))
            )
        )
        if s.ref == ref
        else s
        for s in group.sources
    )
    return ctx.model_copy(
        update=dict(
            history=history.model_copy(
                update=dict(candidates=(group.model_copy(update=dict(sources=altered)),))
            )
        )
    )


@pytest.mark.parametrize("prefix", ["", "the ", "that the ", "Save that the "])
def test_absent_value_is_not_restorable_and_block_corrupted_proof(sample, monkeypatch, prefix):
    cfg = settings()
    workspace, cid, _ = sample
    question = "Reinstate the storage class for Mire."
    first, head, attempt, ctx = removed_setting(sample, monkeypatch, prefix, question)
    draft = InterpretationDraft(
        topic_relation="shift",
        dependency="none",
        ambiguities=(Ambiguity(reason="unresolved_reference", mention=TextSpan(start=0, end=len(question))),),
    )

    def control(context):
        return produce(
            workspace,
            attempt.id,
            context,
            draft=draft,
            retriever=None,
            generator=None,
            max_input_bytes=100000,
        )

    reply, decision = control(ctx)
    assert reply.kind == "clarification" and "withdrawn" in reply.text and "bronze" not in reply.text
    assert not decision.sources and not decision.facts and not decision.selected_query
    assert [v.kind for v in decision.delta.put] == ["ambiguity"]
    snapshot = pg.StateSnapshot(source_turn_id=attempt.turn_id, previous_snapshot_id=head.id)

    def finalize(context, result=reply):
        return core.accept(
            *pg.finish_args(sample, attempt),
            result,
            snapshot,
            delta=decision.delta,
            interpretation=(context, draft),
        )

    for ref in [first.state.source, head.state.source]:
        corrupt = altered_history(ctx, ref)
        assert control(corrupt)[0] == reply
        with pytest.raises(pg.CoreConflict, match="interpretation_durable_provenance_conflict"):
            finalize(corrupt)
    with pytest.raises(pg.CoreConflict, match="interpretation_control_conflict"):
        finalize(ctx, reply.model_copy(update=dict(text="Restored.")))
    monkeypatch.setattr(cfg, "turn_note_attribution", False)
    original, unchanged = control(ctx)
    assert "withdrawn" not in original.text and unchanged.delta == decision.delta
    monkeypatch.setattr(cfg, "turn_note_attribution", True)
    accepted = finalize(ctx)
    assert core.read_conversation(workspace, cid).head == accepted
    assert [e.item.kind for e in accepted.state.entries if e.active] == ["ambiguity"]


@pytest.mark.parametrize("supported", [True, False])
@pytest.mark.parametrize("clarifies", [True, False])
def test_mixed_delivery_is_atomic_checked_and_reloadable(sample, monkeypatch, tmp_path, supported, clarifies):
    import json

    from conversation_evidence_fixtures import FakeGenerator, FakeModel, Fixture

    from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
    from citeweave.conversation_interpretation import IntentFact, InterpretationTurnDraft, interpret
    from citeweave.conversation_public import accepted_result
    from citeweave.db import engine, transaction
    from citeweave.domain import VersionRow
    from citeweave.evidence import Block, Box, Scope
    from citeweave.generation_context import generation_user_content

    workspace, cid, template = sample
    scope = template.scope
    with transaction() as db:
        document = db.get(VersionRow, scope.version_ids[0]).document_id
    block = Block(
        scope=Scope(workspace_id=workspace, kb_id=scope.kb_id, revision_id=scope.version_ids[0]),
        source_sha256="0" * 64,
        block_id="synthetic-evidence",
        text="PacketReader discards damaged messages."
        if supported
        else "A reader discards damaged messages.",
        locator_kind="pdf_bbox",
        boxes=(Box(page_index=0, left=0.1, top=0.1, right=0.9, bottom=0.2),),
    )
    fixture = Fixture(workspace, scope, document, block=block)
    fixture.persist()
    question = "Reinstate the storage class for Mire."
    technical = "Does PacketReader discard damaged messages?"
    full = question + " " + technical
    first, head, attempt, ctx = removed_setting(sample, monkeypatch, "the ", full)
    draft = InterpretationTurnDraft(
        turn_task=IntentFact(kind="task", span=TextSpan(start=0, end=len(full)), value=full),
        topic_relation="return" if clarifies else "shift",
        dependency="unresolved" if clarifies else "none",
        ambiguities=(Ambiguity(reason="unresolved_reference", mention=TextSpan(start=0, end=len(question))),)
        if clarifies
        else (),
    )
    original = interpret(ctx, draft=draft)
    assert original.mode == ("CLARIFY" if clarifies else "USE_ORIGINAL")
    generator = FakeGenerator()

    class CheckedRetriever(StructuralEvidenceRetriever):
        def retrieve(self, workspace, scope, query, **kwargs):
            assert query == technical
            return super().retrieve(workspace, scope, query, **kwargs)

    def route(context):
        return produce(
            workspace,
            attempt.id,
            context,
            draft=draft,
            retriever=CheckedRetriever(model=FakeModel(), branch_query=fixture.branch),
            generator=generator,
            max_input_bytes=131072,
        )

    if clarifies:
        old, before = route(ctx)
        assert before.mode == "CLARIFY" and old.kind == "clarification" and not generator.inputs
    else:
        from citeweave.independent_question import plan_delivery
        from citeweave.turn_memory import delivery_withdrawals

        assert plan_delivery(ctx, draft, original, delivery_withdrawals(ctx, original)) == original
    monkeypatch.setattr(settings(), "turn_independent_question", True)
    delivery, decision = route(ctx)
    assert decision.mode == "CLARIFY_AND_ANSWER"
    assert decision.ambiguities == original.ambiguities and decision.delta == original.delta
    assert "withdrawn" in delivery.pending_clarification and "bronze" not in delivery.pending_clarification
    assert delivery.trace.original_question == full and delivery.trace.selected_query == technical
    assert not delivery.trace.history_sources and not delivery.trace.state_item_ids
    if supported:
        assert delivery.kind == "documentary_answer" and delivery.text == block.text + " [E1]"
        (writer,) = generator.inputs
        wire = generation_user_content(writer)
        intent = json.loads(wire.splitlines()[0])
        assert intent["original_question"] == intent["validated_query"] == technical
        assert intent["interpretation"] == dict(mode="USE_ORIGINAL", topic_relation="shift", facts=[])
        assert "Mire" not in wire and "bronze" not in wire and "withdrawn_settings" not in intent
        with pytest.raises(pg.CoreConflict, match="independent_document_projection"):
            generation_user_content(writer.model_copy(update={"retrieval_query": full}))
        with pytest.raises(pg.CoreConflict, match="independent_document_projection"):
            generation_user_content(writer.model_copy(update={"withdrawn_settings": ("Mire",)}))

        from test_grounded_answer_review import Calls, kept

        from citeweave import grounded_answer_review as review
        from citeweave.conversation_runtime import ProductionGenerator
        from citeweave.settings import ROOT

        prompt_path = "prompts/" + review.REVISION + ".txt"
        (tmp_path / "prompts").mkdir()
        (tmp_path / prompt_path).write_bytes((ROOT / prompt_path).read_bytes())
        monkeypatch.setattr(review, "ROOT", tmp_path)
        calls = Calls(delivery.text, kept())
        assert ProductionGenerator(calls).generate(writer).text == delivery.text
        assert len(calls.called) == 2
        for _, messages in calls.called:
            raw = json.dumps(messages)
            assert technical in raw and "Mire" not in raw and "bronze" not in raw
    else:
        assert delivery.kind == "evidence_insufficient" and not generator.inputs

    def finish(result, context=ctx, delta=decision.delta):
        return core.accept(
            *pg.finish_args(sample, attempt),
            result,
            pg.StateSnapshot(source_turn_id=attempt.turn_id, previous_snapshot_id=head.id),
            delta=delta,
            interpretation=(context, draft),
        )

    for bogus in (None, "I changed the setting."):
        with pytest.raises(pg.CoreConflict, match="documentary_result_conflict"):
            finish(delivery.model_copy(update={"pending_clarification": bogus}))
    forged_trace = delivery.trace.model_copy(update={"selected_query": full})
    with pytest.raises(pg.CoreConflict, match="documentary_result_conflict"):
        finish(delivery.model_copy(update={"trace": forged_trace}))
    with pytest.raises(pg.CoreConflict, match="interpretation_control_conflict"):
        finish(pg.ProducedResult(kind="evidence_insufficient", text="No evidence"))
    with pytest.raises(pg.CoreConflict, match="interpretation_control_conflict"):
        finish(delivery, delta=decision.delta.model_copy(update={"previous_snapshot_id": first.id}))
    for source in [first.state.source, head.state.source]:
        with pytest.raises(pg.CoreConflict, match="interpretation_durable_provenance_conflict"):
            finish(delivery, altered_history(ctx, source))
    assert core.read_conversation(workspace, cid).head == head
    accepted = finish(delivery)
    monkeypatch.setattr(settings(), "turn_independent_question", False)
    engine().dispose()
    replay = core.read_run(workspace, cid, "ask")
    assert replay.accepted == replay.conversation.head == accepted
    result = accepted_result(replay).result
    assert result.pending_clarification == delivery.pending_clarification and result.text == delivery.text
    active = [e.item.kind for e in accepted.state.entries if e.active]
    assert active == (["ambiguity"] if clarifies else [])
    assert core.admit(workspace, cid, "ask", ctx.request, pg.execution()).id == attempt.id
