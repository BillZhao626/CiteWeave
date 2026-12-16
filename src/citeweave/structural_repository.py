"""Bounded PostgreSQL reads for captured structural builds and original atoms."""

import re
from contextlib import contextmanager
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Text, cast, select
from sqlalchemy.orm import load_only

from citeweave.db import transaction
from citeweave.document_profiles import content_hash, structural, validate_profile
from citeweave.domain import (
    ChildSpanRow,
    ChunkRow,
    DocumentRow,
    IndexRow,
    RetrievalChildRow,
    StructureArtifactRow,
    StructureNodeRow,
    VersionRow,
)
from citeweave.embeddings import E5
from citeweave.evaluation.foundation.performance_observation import measured
from citeweave.evidence import Block, EvidenceSpan, resolve_span
from citeweave.query_evidence import StructuralBinding, StructuralSnapshot
from citeweave.source_metadata import normalize_source_metadata
from citeweave.tokenization import TOKENIZERS

ATOM_READ_LIMIT = 2000


def capture(db, workspace, body, versions, query_tokens):
    requested = [str(v) for v in (body.document_ids or [])]
    docs = list(db.scalars(select(DocumentRow).where(DocumentRow.kb_id == body.kb_id)))
    by_id = {str(d.id): d for d in docs}
    if requested and any(d not in by_id for d in requested):
        raise HTTPException(404, "document_scope_not_found")
    if requested:
        docs = [by_id[d] for d in requested]
    else:
        docs = sorted((d for d in docs if d.active_version_id in versions), key=lambda d: str(d.id))
    bindings = []
    for doc in docs:
        if doc.active_version_id not in versions:
            raise HTTPException(409, "structure_not_ready")
        v = db.get(VersionRow, doc.active_version_id)
        i = db.get(IndexRow, v.index_collection) if v.index_collection else None
        a = db.get(StructureArtifactRow, i.artifact_id) if i and i.artifact_id else None
        try:
            if (
                not i
                or not a
                or i.state != "PUBLISHED"
                or a.state != "PUBLISHED"
                or i.unit_kind != "structural_child"
                or i.version_id != v.id
                or a.version_id != v.id
                or i.workspace_id != workspace
                or not structural(v.profile)
                or a.profile != v.profile
                or a.profile_hash != content_hash(a.profile)
                or i.index_profile_hash != a.profile_hash
                or i.embedding_identity != E5
                or a.tokenizers != TOKENIZERS
                or not i.bm25
                or i.bm25_hash != content_hash(i.bm25)
            ):
                raise ValueError("binding_mismatch")
            validate_profile(a.profile)
        except ValueError:
            raise HTTPException(409, "structure_not_ready") from None
        bindings.append(
            StructuralBinding(
                document_id=str(doc.id),
                version_id=str(v.id),
                filename=v.filename,
                source_sha256=v.source_sha256,
                artifact_id=str(a.id),
                canonical_sha=a.canonical_sha,
                tree_hash=a.tree_hash,
                membership_hash=a.membership_hash,
                index_name=i.name,
                index_profile_hash=i.index_profile_hash,
                bm25_hash=i.bm25_hash,
                embedding_identity=i.embedding_identity,
                tokenizers=a.tokenizers,
                source_metadata=normalize_source_metadata(v.source_metadata),
            )
        )
    mode = body.evidence_mode
    if mode == "auto":
        mode = (
            "compare"
            if re.search(
                r"\b(compare|comparison|versus|vs\.?|difference|differences)\b|对比|比较|区别",
                body.question,
                re.I,
            )
            else "single"
        )
    return StructuralSnapshot(
        workspace_id=str(workspace),
        kb_id=str(body.kb_id),
        evidence_mode=mode,
        requested_documents=requested,
        bindings=bindings,
        query_tokens=query_tokens,
    )


class SelectionRead:
    """A single invocation's already verified rows, scoped to one captured repository.

    Never reuse this projection for authorization, a later retrieval or Acceptance.
    Full immutable resolution still happens in the backing repository.
    """

    def __init__(self, repository):
        self.snapshot = repository.snapshot
        self._read = repository.atoms
        self.neighbors = repository.neighbors
        self.frontmatter_children = repository.frontmatter_children
        self._repository = repository
        self._rows = {}

    def page_ends(self, ids):
        return self._repository.page_ends(ids)

    def atoms(self, identities):
        if len(identities) > ATOM_READ_LIMIT:
            raise ValueError("evidence_read_limit")
        due = set(identities) - self._rows.keys()
        if due:
            rows = self._read(due, direct_json=True)
            if rows.keys() != due:
                raise ValueError("evidence_membership_missing")
            if len(self._rows) + len(rows) > ATOM_READ_LIMIT:
                return {i: rows[i] if i in rows else self._rows[i] for i in identities}
            self._rows.update(rows)
        return {i: self._rows[i] for i in identities}


class StructuralRepository:
    def __init__(self, snapshot, *, session=None):
        self.snapshot = snapshot
        self.bindings = {b.version_id: b for b in snapshot.bindings}
        self.session = session

    @contextmanager
    def _read(self):
        # Acceptance already owns a connection and source locks. Borrow its
        # Session without changing the caller's transaction lifecycle.
        if self.session is not None:
            yield self.session
        else:
            with transaction() as db:
                yield db

    def builds(self):
        result = {}
        with self._read() as db:
            for b in self.bindings.values():
                index = db.get(IndexRow, b.index_name)
                artifact = db.get(StructureArtifactRow, UUID(b.artifact_id))
                version = db.get(VersionRow, UUID(b.version_id))
                if (
                    not index
                    or not artifact
                    or not version
                    or index.state not in {"PUBLISHED", "SUPERSEDED"}
                    or artifact.state != "PUBLISHED"
                    or str(index.artifact_id) != b.artifact_id
                    or str(index.version_id) != b.version_id
                    or index.unit_kind != b.unit_kind
                    or str(index.workspace_id) != self.snapshot.workspace_id
                    or index.index_profile_hash != b.index_profile_hash
                    or index.embedding_identity != b.embedding_identity
                    or index.bm25_hash != b.bm25_hash
                    or content_hash(index.bm25) != b.bm25_hash
                    or artifact.tree_hash != b.tree_hash
                    or artifact.membership_hash != b.membership_hash
                    or artifact.canonical_sha != b.canonical_sha
                    or version.source_sha256 != b.source_sha256
                    or (
                        b.source_metadata is not None
                        and normalize_source_metadata(version.source_metadata) != b.source_metadata
                    )
                ):
                    raise ValueError("structural_snapshot_mismatch")
                result[b.version_id] = index.bm25
        return result

    def children(self, identities):
        if len(identities) > 800:
            raise ValueError("candidate_read_limit")
        with self._read() as db:
            rows = list(
                db.scalars(
                    select(RetrievalChildRow).where(RetrievalChildRow.id.in_([UUID(i) for i in identities]))
                )
            )
            members = (
                db.execute(
                    select(ChildSpanRow)
                    .where(ChildSpanRow.child_id.in_([c.id for c in rows]))
                    .order_by(ChildSpanRow.child_id, ChildSpanRow.position)
                )
                .scalars()
                .all()
            )
            groups: dict[str, list[ChildSpanRow]] = {str(c.id): [] for c in rows}
            for m in members:
                groups[str(m.child_id)].append(m)
            nodes, pending = {}, {c.parent_node_id for c in rows}
            for _ in range(24):
                if not pending:
                    break
                fetched = list(
                    db.scalars(
                        select(StructureNodeRow)
                        .options(
                            load_only(
                                StructureNodeRow.id,
                                StructureNodeRow.artifact_id,
                                StructureNodeRow.parent_node_id,
                                StructureNodeRow.kind,
                                StructureNodeRow.number,
                                StructureNodeRow.title,
                                StructureNodeRow.heading_ids,
                                StructureNodeRow.content_ids,
                                StructureNodeRow.confidence,
                            )
                        )
                        .where(StructureNodeRow.id.in_(pending))
                    )
                )
                nodes.update({n.id: n for n in fetched})
                pending = {
                    n.parent_node_id for n in fetched if n.parent_node_id and n.parent_node_id not in nodes
                }
            result = {}
            for c in rows:
                b = self.bindings.get(str(c.version_id))
                ms = groups[str(c.id)]
                ids = [str(m.evidence_id) for m in ms]
                if (
                    not b
                    or str(c.artifact_id) != b.artifact_id
                    or c.tokenizers != TOKENIZERS
                    or not ids
                    or c.membership_hash != content_hash(ids)
                    or any(m.version_id != c.version_id or m.position != n for n, m in enumerate(ms))
                ):
                    raise ValueError("child_membership_mismatch")
                parent = nodes.get(c.parent_node_id)
                if (
                    not parent
                    or parent.artifact_id != c.artifact_id
                    or not set(ids) <= set(parent.content_ids)
                ):
                    raise ValueError("child_parent_mismatch")
                path, node = [], parent
                for _ in range(24):
                    if node.artifact_id != c.artifact_id:
                        raise ValueError("section_artifact_mismatch")
                    path.append(
                        {"id": str(node.id), "number": node.number, "title": node.title, "kind": node.kind}
                    )
                    if node.parent_node_id is None:
                        break
                    node = nodes.get(node.parent_node_id)
                    if not node:
                        raise ValueError("section_parent_missing")
                else:
                    raise ValueError("section_depth_limit")
                result[str(c.id)] = dict(
                    row=c, span_ids=ids, parent=parent, binding=b, section_path=list(reversed(path))
                )
                # The verified ancestor is already in memory. Its end IDs can prove
                # that a partition boundary is also a physical page boundary.
                if parent.kind == "partition" and (full := nodes.get(parent.parent_node_id)):
                    if full.kind == "page" and full.content_ids and full.confidence == "FALLBACK_PAGE":
                        result[str(c.id)]["physical_edges"] = (full.content_ids[0], full.content_ids[-1])
            if set(result) != set(identities):
                raise ValueError("child_scope_mismatch")
        return result

    def page_ends(self, ids):
        """Look up the already identified final atoms of at most six seed pages."""
        if not ids:
            return {}
        if len(ids) > 6:
            raise ValueError("page_end_bound")
        with self._read() as db:
            keys = list(
                db.scalars(
                    select(ChildSpanRow.child_id)
                    .where(
                        ChildSpanRow.evidence_id.in_([UUID(i) for i in ids]),
                        ChildSpanRow.version_id.in_([UUID(v) for v in self.bindings]),
                    )
                    .order_by(ChildSpanRow.child_id)
                    .limit(7)
                )
            )
        if len(keys) > 6:
            return {}
        return self.children({str(k) for k in keys}) if keys else {}

    def frontmatter_children(self):
        """Two authorized first native parts; no title inference or source expansion."""
        result = {}
        with self._read() as db:
            for binding in self.snapshot.bindings[:2]:
                parts = list(
                    db.scalars(
                        select(StructureNodeRow)
                        .where(
                            StructureNodeRow.artifact_id == UUID(binding.artifact_id),
                            StructureNodeRow.kind == "native_part",
                        )
                        .order_by(StructureNodeRow.details["artifact_order"].as_integer())
                        .limit(32)
                    )
                )
                part = next((p for p in parts if p.content_ids), None)
                if part is None or part.confidence != "VERIFIED_RULE":
                    continue
                child = db.scalar(
                    select(RetrievalChildRow.id)
                    .where(
                        RetrievalChildRow.artifact_id == part.artifact_id,
                        RetrievalChildRow.parent_node_id == part.id,
                        RetrievalChildRow.version_id == UUID(binding.version_id),
                    )
                    .order_by(RetrievalChildRow.ordinal)
                    .limit(1)
                )
                if child is not None:
                    result.update(self.children({str(child)}))
        return result

    def atoms(self, identities, *, direct_json=False):
        if type(direct_json) is not bool:
            raise ValueError("explicit_atom_json_profile")
        if len(identities) > ATOM_READ_LIMIT:
            raise ValueError("evidence_read_limit")
        with (
            measured(
                "atom_sql_fetch_json_orm_decode", requested_atoms=len(identities), direct_json=direct_json
            ),
            self._read() as db,
        ):
            if direct_json:
                from citeweave.structural_atom_json import JsonAtom

                # Cast only these columns. Do not change the connection's JSON
                # decoder or introduce a cross-request cache/session identity.
                values = db.execute(
                    select(
                        ChunkRow.id,
                        ChunkRow.version_id,
                        ChunkRow.text,
                        cast(ChunkRow.block, Text),
                        cast(ChunkRow.evidence, Text),
                    ).where(ChunkRow.id.in_([UUID(i) for i in identities]))
                )
                rows = [JsonAtom(*row) for row in values]
            else:
                rows = list(
                    db.scalars(select(ChunkRow).where(ChunkRow.id.in_([UUID(i) for i in identities])))
                )
        result = {}
        with measured("atom_binding_total", actual_atoms=len(rows)):
            for row in rows:
                b = self.bindings.get(str(row.version_id))
                if direct_json:
                    with measured("pydantic_span_validation", direct_json=True):
                        span = EvidenceSpan.model_validate_json(row.evidence_json)
                    with measured("pydantic_block_geometry_validation", direct_json=True):
                        block = Block.model_validate_json(row.block_json)
                else:
                    with measured("pydantic_span_validation", boxes=len(row.evidence.get("boxes", []))):
                        span = EvidenceSpan.model_validate(row.evidence)
                    with measured(
                        "pydantic_block_geometry_validation", char_boxes=len(row.block.get("char_boxes", []))
                    ):
                        block = Block.model_validate(row.block)
                if (
                    not b
                    or span.id != row.id
                    or str(span.scope.revision_id) != b.version_id
                    or str(span.scope.workspace_id) != self.snapshot.workspace_id
                    or str(span.scope.kb_id) != self.snapshot.kb_id
                    or span.source_sha256 != b.source_sha256
                    or row.text != span.quote
                ):
                    raise ValueError("evidence_scope_mismatch")
                with measured("immutable_span_resolve"):
                    resolve_span(span, block, block.scope)
                result[str(row.id)] = row
        if set(result) != set(identities):
            raise ValueError("evidence_membership_missing")
        return result

    def neighbors(self, seeds, radius=1):
        if type(radius) is not int or not 1 <= radius <= 8 or len(seeds) > 6:
            raise ValueError("neighbor_read_bound")
        identities: list[str] = []
        with self._read() as db:
            for seed in seeds:
                c = seed["row"]
                identities.extend(
                    str(i)
                    for i in db.scalars(
                        select(RetrievalChildRow.id)
                        .where(
                            RetrievalChildRow.parent_node_id == c.parent_node_id,
                            RetrievalChildRow.artifact_id == c.artifact_id,
                            RetrievalChildRow.version_id == c.version_id,
                            RetrievalChildRow.ordinal.in_(
                                [
                                    i
                                    for i in range(c.ordinal - radius, c.ordinal + radius + 1)
                                    if i != c.ordinal
                                ]
                            ),
                        )
                        .order_by(RetrievalChildRow.ordinal)
                    )
                )
        return self.children(list(dict.fromkeys(identities))) if identities else {}
