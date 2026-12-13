"""Read an authorized immutable source block, without expanding citation support."""

from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select

from citeweave.db import transaction
from citeweave.domain import ChunkRow, IndexRow, StructureArtifactRow, StructureNodeRow
from citeweave.evidence import Block, EvidenceSpan, resolve_span
from citeweave.lifecycle import authorized_version


class ReadingBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    block_id: str
    canonical_text: str
    canonical_text_sha256: str
    source_sha256: str
    normalizer_revision: str


class EvidenceReadingContext(ReadingBlock):
    # Whitespace and Python codepoint offsets are immutable source bytes/identity.
    model_config = ConfigDict(extra="forbid", frozen=True)
    role: Literal["reading_context_not_additional_support"] = "reading_context_not_additional_support"
    document_version_id: UUID
    evidence_id: UUID
    boundary: Literal["block", "published_parent", "published_parent_window"] = "block"
    parent_id: UUID | None = None
    blocks: list[ReadingBlock] = Field(default_factory=list)


def verified_block(chunk, workspace, version, evidence_id):
    try:
        block, span = Block.model_validate(chunk.block), EvidenceSpan.model_validate(chunk.evidence)
        if (
            block.scope.workspace_id != workspace
            or block.scope.kb_id != version.kb_id
            or block.scope.revision_id != version.id
            or chunk.version_id != version.id
            or span.id != evidence_id
            or block.source_sha256 != version.source_sha256
        ):
            raise ValueError("reading_context_identity")
        resolve_span(span, block, block.scope)
    except ValueError:
        raise HTTPException(409, "reading_context_identity_invalid") from None
    return ReadingBlock(
        block_id=block.block_id,
        canonical_text=block.text,
        canonical_text_sha256=span.canonical_text_sha256,
        source_sha256=block.source_sha256,
        normalizer_revision=block.normalizer_revision,
    )


def reading_context(db, workspace, version_id, evidence_id):
    version = authorized_version(db, workspace, version_id)
    if version.status != "READY":
        raise HTTPException(409, "reading_context_version_not_ready")
    chunk = db.get(ChunkRow, evidence_id)
    if chunk is None or chunk.version_id != version_id:
        raise HTTPException(404, "evidence_not_found")
    anchor = verified_block(chunk, workspace, version, evidence_id)
    result = EvidenceReadingContext(
        **anchor.model_dump(), document_version_id=version_id, evidence_id=evidence_id, blocks=[anchor]
    )
    # PDF line atoms are not semantic paragraphs. Use only the durable,
    # published parent membership; never infer adjacency from labels/UUIDs.
    index = db.get(IndexRow, version.index_collection) if version.index_collection else None
    # Index publication is named PUBLISHED; READY is the source-version commit.
    # SUPERSEDED retains a previously published immutable version for old cites.
    if index and index.state not in {"PUBLISHED", "SUPERSEDED"}:
        raise HTTPException(409, "reading_context_index_not_ready")
    artifact = db.get(StructureArtifactRow, index.artifact_id) if index and index.artifact_id else None
    if not artifact or artifact.version_id != version_id or artifact.state != "PUBLISHED":
        return result
    parent = db.scalar(
        select(StructureNodeRow)
        .where(
            StructureNodeRow.artifact_id == artifact.id,
            StructureNodeRow.kind.in_(("page", "partition", "paragraph")),
            or_(
                StructureNodeRow.content_ids.contains([str(evidence_id)]),
                StructureNodeRow.heading_ids.contains([str(evidence_id)]),
            ),
        )
        .order_by(StructureNodeRow.reading_order, StructureNodeRow.id)
        .limit(1)
    )
    if parent is None:
        return result
    members = list(dict.fromkeys([*parent.heading_ids, *parent.content_ids]))
    position = members.index(str(evidence_id))
    full = len(members) <= 160
    if not full:
        low = max(0, min(position - 80, len(members) - 160))
        members = members[low : low + 160]
    identities = [UUID(e) for e in members]
    atoms = {row.id: row for row in db.scalars(select(ChunkRow).where(ChunkRow.id.in_(identities)))}
    if set(atoms) != set(identities):
        raise HTTPException(409, "reading_context_membership_incomplete")
    blocks, seen = [], set()
    for identity in identities:
        block = verified_block(atoms[identity], workspace, version, identity)
        key = block.block_id, block.canonical_text_sha256
        if key not in seen:
            seen.add(key)
            blocks.append(block)
    return result.model_copy(
        update=dict(
            blocks=blocks,
            parent_id=parent.id,
            boundary="published_parent" if full else "published_parent_window",
        )
    )


def mount(app, principal):
    @app.get(
        "/v1/document-versions/{version_id}/evidence/{evidence_id}/reading-context",
        response_model=EvidenceReadingContext,
    )
    def source_block(version_id: UUID, evidence_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            return reading_context(db, workspace, version_id, evidence_id)
