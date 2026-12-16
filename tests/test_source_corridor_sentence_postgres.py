"""Real isolated PG acceptance gates; synthetic model/index replies, zero sends."""

import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from sqlalchemy import func, select
from test_conversation_api import client
from test_conversation_api_postgres import Runtime, paths, submit
from test_conversation_evidence_postgres import accept, prepare
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark

from citeweave import conversations as core
from citeweave.conversation_contract import Admission, CoreConflict
from citeweave.conversation_models import ConversationAcceptanceRow, ConversationRunRow
from citeweave.db import engine, transaction
from citeweave.document_profiles import content_hash
from citeweave.domain import (
    ChildSpanRow,
    ChunkRow,
    IndexRow,
    ProviderPhaseRow,
    RetrievalChildRow,
    StructureArtifactRow,
    StructureNodeRow,
    VersionRow,
)
from citeweave.evidence import Block, Box, Scope, bind_span, digest
from citeweave.retrieval import BM25Encoder
from citeweave.schemas import Answer
from citeweave.settings import settings
from citeweave.source_corridor_sentence import REVISION
from citeweave.tokenization import TOKENIZERS


def record_control(name, value):
    """Optional full engineering receipts, never a model-quality assessment."""
    if output := os.getenv("CW_SENTENCE_CONTROL_OUTPUT"):
        path = Path(output).resolve()
        if ".runtime" not in path.parts:
            raise ValueError("ignored_control_output_required")
        path.mkdir(parents=True, exist_ok=True)
        with (path / (name + ".json")).open("x", encoding="utf8") as stream:
            json.dump(
                dict(
                    provenance="ORIGINAL_SYNTHETIC_SOURCE_AUTHORED_GENERATOR_REAL_PG_AND_PRODUCT_API",
                    provider_requests=0,
                    semantic_quality_assessment="NOT_ASSESSED_NOT_REAL_MODEL_OUTPUT",
                    **value,
                ),
                stream,
                ensure_ascii=False,
                indent=2,
            )


def test_enabled_sentence_profile_preserves_normal_durable_publication(evidence_case, monkeypatch):
    monkeypatch.setattr(settings(), "structural_source_corridor_completion", True)
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", True)
    prepared = prepare(evidence_case)
    published = accept(evidence_case, prepared)
    assert published.result.answer == prepared[2].answer


@pytest.mark.parametrize("enabled", [False, True])
def test_forged_sentence_receipt_cannot_publish(evidence_case, monkeypatch, enabled):
    prepared = prepare(evidence_case)
    monkeypatch.setattr(settings(), "structural_source_corridor_completion", True)
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", enabled)
    altered = prepared[2].model_copy(deep=True)
    altered.evidence_pack.decisions.append(dict(reason=REVISION))
    code = "conflict" if enabled else "not_enabled"
    with pytest.raises(CoreConflict, match="documentary_source_corridor_sentence_" + code):
        accept(evidence_case, prepared, result=altered)


@pytest.fixture
def corridor_case(monkeypatch, request):
    """Original source laid out as immutable PDF lines; no real-source scoring."""
    workspace, scope = metadata()
    with transaction() as db:
        document = db.get(VersionRow, scope.version_ids[0]).document_id
    fixture = Fixture(workspace, scope, document)
    lines = (
        "Original miniature protocol.",
        "The first release condition is documented here.",
        "Independent context remains in the same paragraph.",
        "Another complete original line is retained.",
        "The following note records a version change.",
        "Improved handling of both input kinds",
        getattr(request, "param", "and correct preservation of the counter."),
    )
    atoms, children = [], []
    for n, line in enumerate(lines):
        block = Block(
            scope=Scope(workspace_id=workspace, kb_id=scope.kb_id, revision_id=fixture.version),
            source_sha256="0" * 64,
            block_id=f"original-sentence-line-{n}",
            text=line,
            locator_kind="pdf_bbox",
            boxes=(Box(page_index=0, left=0.1, right=0.9, top=0.1 + n * 0.02, bottom=0.115 + n * 0.02),),
        )
        span = bind_span(block, 0, len(line), line)
        atoms.append(
            ChunkRow(
                id=span.id,
                version_id=fixture.version,
                text=line,
                block=block.model_dump(mode="json"),
                evidence=span.model_dump(mode="json"),
            )
        )
        children.append(
            RetrievalChildRow(
                id=uuid4(),
                version_id=fixture.version,
                artifact_id=fixture.artifact,
                parent_node_id=fixture.parent_id,
                ordinal=n,
                retrieval_text=line,
                text_hash=digest(line),
                membership_hash=content_hash([str(span.id)]),
                tokenizers=TOKENIZERS,
                token_counts={"bge": 20},
                details={},
            )
        )
    bm25 = vars(BM25Encoder.fit(list(lines)))
    fixture.binding = fixture.binding.model_copy(update={"bm25_hash": content_hash(bm25)})
    with transaction() as db:
        version = db.get(VersionRow, fixture.version)
        version.profile, version.index_collection = fixture.profile, fixture.binding.index_name
        db.add_all(atoms)
        db.add(
            StructureArtifactRow(
                id=fixture.artifact,
                version_id=fixture.version,
                parser_revision=fixture.profile["parser_revision"],
                profile_hash=content_hash(fixture.profile),
                profile=fixture.profile,
                canonical_sha=fixture.binding.canonical_sha,
                tree_hash=fixture.binding.tree_hash,
                membership_hash=fixture.binding.membership_hash,
                tokenizers=TOKENIZERS,
                state="DRAFT",
            )
        )
        db.flush()
        db.add(
            StructureNodeRow(
                id=fixture.parent_id,
                artifact_id=fixture.artifact,
                parent_node_id=None,
                kind="partition",
                number=None,
                title="Original sentence proof",
                heading_ids=[],
                content_ids=[str(a.id) for a in atoms],
                reading_order=0,
                page_start=0,
                page_end=0,
                confidence="FALLBACK_PAGE",
                reasons=[],
                details={},
            )
        )
        db.add(
            IndexRow(
                name=fixture.binding.index_name,
                workspace_id=workspace,
                version_id=fixture.version,
                state="PUBLISHED",
                unit_kind="structural_child",
                artifact_id=fixture.artifact,
                index_profile_hash=fixture.binding.index_profile_hash,
                embedding_identity=fixture.binding.embedding_identity,
                bm25=bm25,
                bm25_hash=fixture.binding.bm25_hash,
            )
        )
        db.flush()
        db.add_all(children)
        db.flush()
        for atom, child in zip(atoms, children, strict=True):
            db.add(
                ChildSpanRow(child_id=child.id, evidence_id=atom.id, version_id=fixture.version, position=0)
            )
        db.flush()
        db.get(StructureArtifactRow, fixture.artifact).state = "PUBLISHED"

    def branch(binding, snapshot, name, query, cancelled):
        hits = []
        for n in (1, 5):
            view = NS(
                child_id=children[n].id,
                artifact=fixture.artifact,
                version=fixture.version,
                ids=[str(atoms[n].id)],
                child={"row": children[n]},
                parent_id=fixture.parent_id,
            )
            hits.extend(Fixture.branch(view, binding, snapshot, name, query, cancelled))
        return hits

    fixture.branch = branch
    fixture.tail = atoms[-1]
    conversation = core.create(workspace, "sentence-proof")
    admission = Admission(question="Which release condition is documented?", scope=scope, expected_head=None)
    monkeypatch.setattr(settings(), "structural_source_corridor_completion", True)
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", True)
    return (workspace, conversation.id, admission), fixture


@pytest.mark.parametrize(
    "fault",
    [
        "publish",
        "compare",
        "disabled",
        "anchor",
        "body",
        "duplicate",
        "old_mode",
        "missing",
        "erase",
        "disguise",
        "counts",
    ],
)
def test_fallback_after_paragraph_rejection(corridor_case, monkeypatch, fault):
    from citeweave.catalog import fingerprint
    from citeweave.source_corridor_sentence import SEED_REVISION

    sample, fixture = corridor_case
    cfg = settings()
    monkeypatch.setattr(cfg, "structural_fallback_paragraph_completion", True)
    monkeypatch.setattr(cfg, "structural_paragraph_budget_order", True)
    monkeypatch.setattr(
        cfg,
        "structural_source_corridor_sentence_completion",
        "single-passage" if fault == "old_mode" else "seed-sentences",
    )
    if fault == "compare":
        sample = (
            *sample[:2],
            sample[2].model_copy(update={"question": "Compare ordinary versus intentional outcomes."}),
        )
        corridor_case = sample, fixture
    # Only the interrupted sentence was ranked. No second ranked endpoint.
    branch = fixture.branch
    fixture.branch = lambda *a, **kw: branch(*a, **kw)[-1:]
    prepared = prepare(corridor_case)
    output = prepared[2].model_copy(deep=True)
    pack = output.evidence_pack
    assert any(d.get("reason") == "continuation_addition_budget" for d in pack.decisions)
    if fault == "old_mode":
        assert len(pack.spans) == 1 and accept(corridor_case, prepared)
        return
    (receipt,) = [d for d in pack.decisions if d.get("reason") == SEED_REVISION]
    assert len(pack.spans) == 2 and pack.spans[-1].evidence_id == str(fixture.tail.id)
    if fault in ("publish", "compare"):
        if fault == "compare":
            assert pack.evidence_mode == "compare" and pack.source_coverage.coverage_unmet
        assert accept(corridor_case, prepared).result == output
        engine().dispose()
        assert core.read_run_id(*sample[:2], prepared[0].id).accepted.result == output
        return
    if fault == "disabled":
        monkeypatch.setattr(cfg, "structural_source_corridor_sentence_completion", "single-passage")
    elif fault == "anchor":
        receipt["anchor_child_id"] = str(uuid4())
    elif fault == "body":
        receipt["original_member_ids"].reverse()
    elif fault == "duplicate":
        pack.decisions.append(receipt)
    elif fault in ("missing", "erase", "disguise"):
        pack.decisions.remove(receipt)
        if fault != "missing":
            pack.decisions[:] = [
                d for d in pack.decisions if d.get("reason") != "continuation_addition_budget"
            ]
        if fault == "disguise":
            pack.decisions.append(
                dict(
                    reason="bounded_physical_paragraph_completion",
                    seed_child_id=receipt["anchor_child_id"],
                    evidence_ids=receipt["original_member_ids"],
                )
            )
    elif fault == "counts":
        pack = pack.model_copy(update={"added_chars": pack.added_chars + 1})
    output = output.model_copy(
        update={
            "evidence_pack": pack,
            "trace": output.trace.model_copy(
                update={"evidence_identity": fingerprint(pack.model_dump(mode="json"))}
            ),
        }
    )
    with pytest.raises(CoreConflict):
        accept(corridor_case, prepared, result=output)
    assert core.read_conversation(*sample[:2]).head is None


class TailGenerator:
    """An authored source quotation, explicitly not a real model answer."""

    def __init__(self, tail_id):
        self.tail_id, self.inputs = tail_id, []

    def generate(self, context):
        self.inputs.append(context)
        assert any(d.get("reason") == REVISION for d in context.evidence.pack.decisions)
        citation = next(c for c in context.evidence.citations if c.evidence_id == self.tail_id)
        return Answer(
            run_id=context.run_id,
            text=citation.span.quote + " [" + citation.label + "]",
            citations=[citation],
            prompt_version="SYNTHETIC-SENTENCE-PUBLICATION-CONTROL",
            estimated_yuan=0,
        )


@pytest.mark.parametrize(
    "corridor_case", ["and correct preservation of the PacketReader counter."], indirect=True
)
@pytest.mark.parametrize("clarifies", [True, False])
def test_append_and_withdrawal_share_one_atomic_delivery(corridor_case, clarifies, monkeypatch):
    import test_conversation_postgres as pg
    from conversation_evidence_fixtures import FakeModel
    from test_withdrawal_delivery_postgres import removed_setting

    from citeweave.conversation_evidence import produce
    from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
    from citeweave.conversation_interpretation import Ambiguity, IntentFact, InterpretationTurnDraft, TextSpan

    sample, fixture = corridor_case
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", "single-passage")
    monkeypatch.setattr(settings(), "turn_independent_question", True)
    operation = "Restore the storage class for Mire."
    query = "Is the PacketReader counter preserved?"
    full = operation + " " + query
    _, head, attempt, ctx = removed_setting(sample, monkeypatch, "", full)
    draft = InterpretationTurnDraft(
        turn_task=IntentFact(kind="task", value=full, span=TextSpan(start=0, end=len(full))),
        topic_relation="return" if clarifies else "shift",
        dependency="unresolved" if clarifies else "none",
        ambiguities=(Ambiguity(reason="unresolved_reference", mention=TextSpan(start=0, end=len(operation))),)
        if clarifies
        else (),
    )
    generator = TailGenerator(fixture.tail.id)
    reply, plan = produce(
        sample[0],
        attempt.id,
        ctx,
        draft=draft,
        retriever=StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch),
        generator=generator,
        max_input_bytes=131072,
    )
    assert plan.mode == "CLARIFY_AND_ANSWER" and plan.selected_query == query
    assert len(generator.inputs) == 1 and "withdrawn" in reply.pending_clarification
    assert reply.answer.citations[0].evidence_id == fixture.tail.id

    def publish(value):
        return core.accept(
            *pg.finish_args(sample, attempt),
            value,
            pg.StateSnapshot(source_turn_id=attempt.turn_id, previous_snapshot_id=head.id),
            delta=plan.delta,
            interpretation=(ctx, draft),
        )

    invalid = reply.model_copy(deep=True)
    proof = next(d for d in invalid.evidence_pack.decisions if d.get("reason") == REVISION)
    proof["base_evidence_ids"].reverse()
    with pytest.raises(CoreConflict, match="documentary_source_corridor_sentence_conflict"):
        publish(invalid)
    assert core.read_conversation(*sample[:2]).head == head
    final = publish(reply)
    engine().dispose()
    current = core.read_run(*sample[:2], "ask")
    assert current.accepted == current.conversation.head == final
    assert current.accepted.result.pending_clarification == reply.pending_clarification
    assert [e.item.kind for e in final.state.entries if e.active] == (["ambiguity"] if clarifies else [])
    assert core.admit(*sample[:2], "ask", ctx.request, pg.execution()).id == attempt.id


def test_append_only_tail_reloads_from_committed_source(corridor_case, monkeypatch):
    sample, fixture = corridor_case
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", "single-passage")
    runtime = Runtime(fixture, "documentary_answer")
    runtime.generator = TailGenerator(fixture.tail.id)
    first = submit(client(sample[0], runtime), sample, key="append")
    assert first.status_code == 200
    run = first.json()
    assert run["accepted"]["result"]["citations"][0]["evidence_id"] == str(fixture.tail.id)
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", False)
    engine().dispose()
    assert submit(client(sample[0]), sample, key="append").json() == run
    assert runtime.calls == len(runtime.generator.inputs) == 1


@pytest.mark.parametrize("lost_receipt", [False, True])
def test_real_sentence_publishes_and_same_key_recovers_after_connection_restart(corridor_case, lost_receipt):
    sample, fixture = corridor_case
    runtime = Runtime(fixture, "lost_receipt" if lost_receipt else "documentary_answer")
    runtime.generator = TailGenerator(fixture.tail.id)
    first = submit(client(sample[0], runtime), sample, key="sentence")
    assert first.status_code == (503 if lost_receipt else 200)
    engine().dispose()
    fresh = client(sample[0])  # New app with inference unavailable; durable replay only.
    recovered = submit(fresh, sample, key="sentence")
    assert recovered.status_code == 200
    run = recovered.json()
    accepted = run["accepted"]
    assert run["status"] == "ACCEPTED"
    assert runtime.calls == len(runtime.generator.inputs) == 1
    root = paths(sample) + "/runs/" + run["id"]
    assert fresh.get(root).json() == run
    assert fresh.get(root + "/result").json() == accepted
    assert fresh.get(paths(sample)).json()["head_id"] == accepted["acceptance_id"]
    citation = accepted["result"]["citations"][0]
    assert citation["evidence_id"] == str(fixture.tail.id)
    assert citation["span"]["quote"] == fixture.tail.text
    source = fresh.get(f"/v1/document-versions/{fixture.version}/evidence/{fixture.tail.id}/reading-context")
    assert source.status_code == 200 and source.json()["canonical_text"] == fixture.tail.text
    trace = fresh.get(root + "/trace").json()
    assert trace["acceptance_id"] == trace["output_state_id"] == accepted["acceptance_id"]
    assert trace["semantic_support"] == "NOT_ASSESSED"
    with transaction() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ConversationAcceptanceRow)
                .where(ConversationAcceptanceRow.conversation_id == sample[1])
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(ConversationRunRow)
                .where(ConversationRunRow.conversation_id == sample[1])
            )
            == 1
        )
        assert db.scalar(select(func.count()).select_from(ProviderPhaseRow)) == 0
    record_control(
        "committed_response_lost" if lost_receipt else "committed_response_received",
        dict(
            request=sample[2].model_dump(mode="json"),
            first_http=first.status_code,
            first_response=first.json(),
            recovered_http=recovered.status_code,
            recovered_response=run,
            exact_generation_input=runtime.generator.inputs[0].model_dump(mode="json"),
            trace=trace,
            source_reading=source.json(),
            durable_readback=core.read_run_id(*sample[:2], runtime.generator.inputs[0].run_id).model_dump(
                mode="json"
            ),
            generator_calls=len(runtime.generator.inputs),
            runtime_calls=runtime.calls,
            durable_run_count=1,
            durable_acceptance_count=1,
            provider_phase_count=0,
        ),
    )


@pytest.mark.parametrize("fault", ["wrong_endpoint", "disabled_at_commit"])
def test_real_tail_cannot_publish_after_proof_or_enablement_changes(corridor_case, monkeypatch, fault):
    sample, fixture = corridor_case
    runtime = Runtime(fixture)
    runtime.generator = TailGenerator(fixture.tail.id)
    original = core.accept
    attempted, codes = [], []

    def altered(*args, **kwargs):
        result = args[6].model_copy(deep=True)
        receipt = next(d for d in result.evidence_pack.decisions if d.get("reason") == REVISION)
        if fault == "wrong_endpoint":
            receipt["endpoint_child_id"] = str(uuid4())
        else:
            monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", False)
        attempted.append(result.model_dump(mode="json"))
        try:
            return original(*args[:6], result, *args[7:], **kwargs)
        except CoreConflict as exc:
            codes.append(str(exc))
            raise

    monkeypatch.setattr(core, "accept", altered)
    api = client(sample[0], runtime)
    first = submit(api, sample, key="sentence")
    assert first.status_code == 503
    replay = submit(client(sample[0]), sample, key="sentence")
    assert replay.status_code == 202 and replay.json()["accepted"] is None
    assert core.read_conversation(*sample[:2]).head is None
    assert runtime.calls == len(runtime.generator.inputs) == 1
    assert codes == [
        "documentary_source_corridor_sentence_" + ("conflict" if fault == "wrong_endpoint" else "not_enabled")
    ]
    with transaction() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ConversationAcceptanceRow)
                .where(ConversationAcceptanceRow.conversation_id == sample[1])
            )
            == 0
        )
        assert db.scalar(select(func.count()).select_from(ProviderPhaseRow)) == 0
    record_control(
        fault,
        dict(
            request=sample[2].model_dump(mode="json"),
            first_http=first.status_code,
            first_response=first.json(),
            replay_http=replay.status_code,
            replay_response=replay.json(),
            exact_generation_input=runtime.generator.inputs[0].model_dump(mode="json"),
            attempted_durable_results=attempted,
            exact_commit_conflicts=codes,
            head=None,
            generator_calls=len(runtime.generator.inputs),
            runtime_calls=runtime.calls,
            durable_acceptance_count=0,
            provider_phase_count=0,
        ),
    )
