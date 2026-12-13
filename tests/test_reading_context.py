"""Source identity, scope and exact codepoint/whitespace safeguards for reading."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

import citeweave.reading_context as module
from citeweave.evidence import Block, Scope, bind_span, digest


def fixture(monkeypatch):
    workspace, kb, version = uuid4(), uuid4(), uuid4()
    block = Block(
        scope=Scope(workspace_id=workspace, kb_id=kb, revision_id=version),
        block_id="original-paragraph",
        source_sha256=digest("original source"),
        text="  Context 😀. Exact cited condition.\nUncited exception remains readable.  ",
    )
    quote = "Exact cited condition."
    start = block.text.index(quote)
    span = bind_span(block, start, start + len(quote), quote)
    chunk = SimpleNamespace(version_id=version, block=block.model_dump(), evidence=span.model_dump())
    row = SimpleNamespace(
        id=version, kb_id=kb, source_sha256=block.source_sha256, index_collection=None, status="READY"
    )
    monkeypatch.setattr(module, "authorized_version", lambda *args: row)
    db = SimpleNamespace(get=lambda *args: chunk)
    return workspace, version, block, span, chunk, db


def test_complete_source_context_is_exact_and_not_new_support(monkeypatch):
    workspace, version, block, span, _, db = fixture(monkeypatch)
    result = module.reading_context(db, workspace, version, span.id)
    assert result.canonical_text == block.text
    assert digest(result.canonical_text) == result.canonical_text_sha256
    assert result.role == "reading_context_not_additional_support"
    assert result.canonical_text[span.start_offset : span.end_offset] == span.quote


@pytest.mark.parametrize("fault", ["workspace", "version", "quote", "source"])
def test_context_cannot_cross_scope_or_repair_corrupt_identity(monkeypatch, fault):
    workspace, version, _, span, chunk, db = fixture(monkeypatch)
    if fault == "workspace":
        workspace = uuid4()
    elif fault == "version":
        version = uuid4()
    elif fault == "quote":
        chunk.evidence["quote"] = "invented"
    else:
        chunk.block["source_sha256"] = digest("wrong source")
    with pytest.raises(HTTPException) as exc:
        module.reading_context(db, workspace, version, span.id)
    assert exc.value.status_code in {404, 409}


@pytest.mark.parametrize("fault", [None, "missing_member", "wrong_neighbor_version"])
@pytest.mark.parametrize("index_state", ["PUBLISHED", "SUPERSEDED"])
def test_published_parent_preserves_member_order_and_fails_closed(monkeypatch, fault, index_state):
    workspace, version, block, span, first, _ = fixture(monkeypatch)
    second_block = block.model_copy(
        update=dict(block_id="next-original-line", text="This line completes the condition.")
    )
    second_span = bind_span(second_block, 0, len(second_block.text), second_block.text)
    second = SimpleNamespace(
        version_id=version,
        block=second_block.model_dump(),
        evidence=second_span.model_dump(),
        id=second_span.id,
    )
    first.id = span.id
    artifact = SimpleNamespace(id=uuid4(), version_id=version, state="PUBLISHED")
    version_row = SimpleNamespace(
        id=version,
        kb_id=block.scope.kb_id,
        source_sha256=block.source_sha256,
        index_collection="ready-index",
        status="READY",
    )
    parent = SimpleNamespace(id=uuid4(), heading_ids=[], content_ids=[str(span.id), str(second_span.id)])
    monkeypatch.setattr(module, "authorized_version", lambda *args: version_row)

    def get(kind, identity):
        if kind is module.ChunkRow:
            return first
        if kind is module.IndexRow:
            return SimpleNamespace(artifact_id=artifact.id, state=index_state)
        return artifact

    rows = [second, first]  # SQL result order is deliberately not reading order.
    if fault == "missing_member":
        rows = [first]
    if fault == "wrong_neighbor_version":
        second.version_id = uuid4()
    db = SimpleNamespace(get=get, scalar=lambda query: parent, scalars=lambda query: rows)
    if fault:
        with pytest.raises(HTTPException) as exc:
            module.reading_context(db, workspace, version, span.id)
        assert exc.value.status_code == 409
    else:
        result = module.reading_context(db, workspace, version, span.id)
        assert result.boundary == "published_parent"
        assert [b.canonical_text for b in result.blocks] == [block.text, second_block.text]
        assert result.evidence_id == span.id


def test_uncommitted_source_never_exposes_partial_reading_blocks(monkeypatch):
    monkeypatch.setattr(module, "authorized_version", lambda *args: SimpleNamespace(status="INDEXING"))

    def unexpected_read(*args):
        raise AssertionError("must reject before reading partial chunks")

    with pytest.raises(HTTPException) as exc:
        module.reading_context(SimpleNamespace(get=unexpected_read), uuid4(), uuid4(), uuid4())
    assert exc.value.detail == "reading_context_version_not_ready"
