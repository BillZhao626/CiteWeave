"""Read-only exact SourceRange bindings; no fuzzy matching or Gold repair.

Ranges stay source-relative. Product spans can cover a range jointly or overlap;
all witnesses are retained, never converted into a requirement to retrieve all.
"""

import json
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select

from citeweave.blobs import LocalBlobStore
from citeweave.domain import (
    ChunkRow,
    DocumentRow,
    IndexRow,
    KnowledgeBaseRow,
    StructureArtifactRow,
    VersionRow,
)
from citeweave.evaluation.foundation.contracts import Contract, Source
from citeweave.evaluation.foundation.metrics import EvidenceKey
from citeweave.evaluation.support import contains
from citeweave.evaluation.telecom_dataset import SourceRange
from citeweave.evidence import Block, EvidenceSpan, digest, resolve_span

RangeBinding = SourceRange  # Preserve the existing exact source-range contract.


class ProductEvidenceBinding(Contract):
    source: Source
    workspace_id: str
    kb_id: str
    document_id: str
    document_version_id: str
    canonical_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    parser_revision: str
    index_name: str
    index_identity_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    structural_metadata: dict | None = None
    blocks: tuple[Block, ...]
    spans: tuple[EvidenceSpan, ...]
    # Snapshot inputs are not durable PG evidence merely because validated.
    authority: Literal["CALLER_SNAPSHOT", "POSTGRESQL_READBACK"] = "CALLER_SNAPSHOT"
    ready_status: Literal["UNVERIFIED", "READY"] = "UNVERIFIED"

    @model_validator(mode="after")
    def physical_identity(self):
        blocks = {b.block_id: b for b in self.blocks}
        if len(blocks) != len(self.blocks) or len({s.id for s in self.spans}) != len(self.spans):
            raise ValueError("ambiguous_block_or_span_identity")
        for block in self.blocks:
            if (
                str(block.scope.workspace_id) != self.workspace_id
                or str(block.scope.kb_id) != self.kb_id
                or str(block.scope.revision_id) != self.document_version_id
                or block.source_sha256 != self.source.sha256
            ):
                raise ValueError("canonical_scope_or_source_mismatch")
        for span in self.spans:
            block = blocks.get(span.block_id)
            if block is None:
                raise ValueError("span_block_unavailable")
            resolve_span(span, block, block.scope)
        return self


class ResolvedRange(Contract):
    original: SourceRange
    document_id: str
    document_version_id: str
    index_name: str
    index_identity_sha256: str
    witnesses: tuple[EvidenceKey, ...]
    authority: str
    ready_status: str


class EvidenceResolver:
    def __init__(self, bindings, *, workspace_id, kb_id, require_ready=True):
        self.bindings = tuple(
            ProductEvidenceBinding.model_validate(b.model_dump(mode="json")) for b in bindings
        )
        self.workspace_id, self.kb_id = str(workspace_id), str(kb_id)
        self.require_ready = require_ready
        if len({b.source.id for b in self.bindings}) != len(self.bindings):
            raise ValueError("ambiguous_source_version_binding")
        if any(b.workspace_id != self.workspace_id or b.kb_id != self.kb_id for b in self.bindings):
            raise ValueError("unauthorized_source_binding")
        self.by_source = {b.source.id: b for b in self.bindings}
        self.by_span = {str(s.id): (b, s) for b in self.bindings for s in b.spans}
        if len(self.by_span) != sum(len(b.spans) for b in self.bindings):
            raise ValueError("ambiguous_span_identity")

    def resolve(self, original: SourceRange) -> ResolvedRange:
        original = SourceRange.model_validate(original.model_dump(mode="json"))
        binding = self.by_source.get(original.source_id)
        if binding is None:
            raise ValueError("source_binding_unavailable")
        if self.require_ready and (
            binding.authority != "POSTGRESQL_READBACK" or binding.ready_status != "READY"
        ):
            raise ValueError("durable_ready_binding_required")
        if (
            original.source_version != binding.source.version
            or original.source_sha256 != binding.source.sha256
            or original.canonical_sha256 != binding.canonical_sha256
            or original.parser_revision != binding.parser_revision
        ):
            raise ValueError("source_range_version_mismatch")
        block = next((b for b in binding.blocks if b.block_id == original.block_id), None)
        if (
            block is None
            or original.end_offset > len(block.text)
            or digest(block.text[original.start_offset : original.end_offset]) != original.quote_sha256
            or not block.boxes
            or {b.page_index + 1 for b in block.boxes} != {original.page_number}
        ):
            raise ValueError("source_range_not_resolvable")
        spans = tuple(
            s
            for s in binding.spans
            if s.block_id == original.block_id
            and max(s.start_offset, original.start_offset) < min(s.end_offset, original.end_offset)
        )
        ranges = {(original.source_id, original.block_id): [(s.start_offset, s.end_offset) for s in spans]}
        if not contains(ranges, original.model_dump()):
            raise ValueError("source_range_span_coverage_missing")
        return ResolvedRange(
            original=original,
            document_id=binding.document_id,
            document_version_id=binding.document_version_id,
            index_name=binding.index_name,
            index_identity_sha256=binding.index_identity_sha256,
            witnesses=tuple(self.key(str(s.id)) for s in spans),
            authority=binding.authority,
            ready_status=binding.ready_status,
        )

    def key(self, span_id):
        if span_id not in self.by_span:
            raise ValueError("evidence_span_unavailable")
        binding, span = self.by_span[span_id]
        return EvidenceKey(
            source_id=binding.source.id,
            document_version_id=binding.document_version_id,
            span_id=span_id,
            start=span.start_offset,
            end=span.end_offset,
        )

    def project(self, span_ids):
        rows = []
        for identity in dict.fromkeys(span_ids):
            self.key(identity)
            binding, span = self.by_span[identity]
            rows.append(
                dict(
                    source_id=binding.source.id,
                    block_id=span.block_id,
                    start_offset=span.start_offset,
                    end_offset=span.end_offset,
                )
            )
        return rows


def load_pg_binding(
    db,
    blobs: LocalBlobStore,
    source: Source,
    *,
    workspace_id,
    kb_id,
    version_id,
    expected_index,
    expected_canonical,
    expected_parser,
):
    """Caller owns a read transaction; checks explicit authorized workspace/KB.

    Re-run before accepting an evaluation observation to detect READY/index drift.
    No ingestion, migration, application writes, model or Qdrant calls occur here.
    """
    from citeweave.evaluation.foundation.contracts import digest as artifact_digest

    kb = db.get(KnowledgeBaseRow, UUID(str(kb_id)))
    if not kb or str(kb.workspace_id) != str(workspace_id):
        raise ValueError("unauthorized_source_binding")
    version = db.get(VersionRow, UUID(str(version_id)))
    document = db.get(DocumentRow, version.document_id) if version else None
    index = db.get(IndexRow, expected_index)
    if (
        not version
        or not document
        or not index
        or version.kb_id != kb.id
        or document.kb_id != kb.id
        or version.status != "READY"
        or version.index_collection != expected_index
        or index.state != "PUBLISHED"
        or index.version_id != version.id
        or index.workspace_id != kb.workspace_id
        or version.source_sha256 != source.sha256
        or version.blob_key != source.sha256
        or version.canonical_key != expected_canonical
        or version.profile.get("parser_revision") != expected_parser
    ):
        raise ValueError("ready_index_or_version_drift")
    structural_metadata = None
    if index.unit_kind == "structural_child":
        from citeweave.document_profiles import content_hash

        artifact = db.get(StructureArtifactRow, index.artifact_id) if index.artifact_id else None
        if (
            not artifact
            or artifact.state != "PUBLISHED"
            or artifact.version_id != version.id
            or artifact.canonical_sha != expected_canonical
            or artifact.parser_revision != expected_parser
            or artifact.profile != version.profile
            or artifact.profile_hash != index.index_profile_hash
            or content_hash(artifact.profile) != artifact.profile_hash
            or not index.bm25
            or content_hash(index.bm25) != index.bm25_hash
        ):
            raise ValueError("structural_artifact_or_index_drift")
        structural_metadata = dict(
            artifact_id=str(artifact.id),
            index_profile_hash=index.index_profile_hash,
            bm25_hash=index.bm25_hash,
            embedding_identity=index.embedding_identity,
            tree_hash=artifact.tree_hash,
            membership_hash=artifact.membership_hash,
            tokenizers=artifact.tokenizers,
        )
    # get() verifies the content-addressed bytes. Never reparse an immutable version.
    blobs.get(version.blob_key)
    blocks = tuple(Block.model_validate(b) for b in json.loads(blobs.get(expected_canonical)))
    chunks = tuple(
        db.scalars(
            select(ChunkRow).where(ChunkRow.version_id == version.id).order_by(ChunkRow.id).limit(100001)
        )
    )
    if len(chunks) > 100000:
        raise ValueError("evidence_read_limit")
    spans = []
    by_block = {b.block_id: b for b in blocks}
    for row in chunks:
        span, block = EvidenceSpan.model_validate(row.evidence), Block.model_validate(row.block)
        if span.id != row.id or span.quote != row.text or by_block.get(span.block_id) != block:
            raise ValueError("stored_span_canonical_mismatch")
        spans.append(span)
    identity = dict(
        name=index.name,
        version=str(index.version_id),
        artifact=str(index.artifact_id),
        profile=index.index_profile_hash,
        bm25=index.bm25_hash,
        embedding=index.embedding_identity,
        fence=index.fence,
        unit_kind=index.unit_kind,
        structural_metadata=structural_metadata,
    )
    return ProductEvidenceBinding(
        source=source,
        workspace_id=str(workspace_id),
        kb_id=str(kb_id),
        document_id=str(document.id),
        document_version_id=str(version.id),
        canonical_sha256=expected_canonical,
        parser_revision=expected_parser,
        index_name=expected_index,
        index_identity_sha256=artifact_digest(identity),
        blocks=blocks,
        spans=tuple(spans),
        authority="POSTGRESQL_READBACK",
        ready_status="READY",
        structural_metadata=structural_metadata,
    )


def verify_pg_binding(db, blobs, binding):
    """Re-read the captured durable binding; same-name index mutations invalidate it."""
    from citeweave.evaluation.foundation.contracts import digest as artifact_digest

    if binding.authority != "POSTGRESQL_READBACK":
        raise ValueError("durable_ready_binding_required")
    current = load_pg_binding(
        db,
        blobs,
        binding.source,
        workspace_id=binding.workspace_id,
        kb_id=binding.kb_id,
        version_id=binding.document_version_id,
        expected_index=binding.index_name,
        expected_canonical=binding.canonical_sha256,
        expected_parser=binding.parser_revision,
    )
    if artifact_digest(current) != artifact_digest(binding):
        raise ValueError("captured_evidence_binding_drift")
    return current
