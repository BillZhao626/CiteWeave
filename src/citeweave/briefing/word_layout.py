"""Prepare bounded Word layout metadata for an operator-selected set of immutable originals.

The mapping is trusted deployment configuration, like the workspace. Never
accept a layout or digest from a read request. A hit still reads both original
blobs, all canonical identities and the current PG structure. No body, access
decision, user selection, quote or answer is persisted here.
"""

from __future__ import annotations

import argparse
import json
import logging
from hashlib import sha256
from typing import Literal, NamedTuple
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from citeweave.blobs import LocalBlobStore
from citeweave.db import transaction
from citeweave.document_profiles import content_hash, native_source
from citeweave.settings import settings

from .contract import CellAddress, ListMarker
from .numbering import Number
from .sources import (
    _MAX_BLOCKS,
    Binding,
    Document,
    Unit,
    _blocks,
    _document,
    bindings,
    project,
)
from .word_scope import WordOutline

_LOG = logging.getLogger(__name__)
_LIMIT = 4 * 1024 * 1024


class Place(NamedTuple):
    location: str
    level: int
    section: int | None
    table: bool
    eligible: bool
    boundary: bool
    numbering: Number | None
    cell: CellAddress | None
    prose_cell: tuple[str, str, int, int] | None
    marker: ListMarker | None


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    # Invalidate if Word parsing, numbering, native eligibility or table semantics change.
    revision: Literal["word-layout-v1", "word-layout-v2"]
    prose_structure: Literal["frames-2"]
    outline: WordOutline | None = None
    stamp: str
    nodes: str
    gaps: int = Field(ge=0)
    places: tuple[Place, ...] = Field(min_length=1, max_length=_MAX_BLOCKS)

    @model_validator(mode="after")
    def consistent_revision(self):
        if (self.revision == "word-layout-v2") != (self.outline is not None):
            raise ValueError("reading_layout_revision")
        return self


def _signature(db: Session, b: Binding) -> str:
    # xmin and ctid are only hints for the existing process cache. Across restarts
    # authenticate every column of every stored row, including compressed details.
    rows = db.execute(
        text(
            "SELECT n.id, sha256(convert_to(to_jsonb(n)::text, 'UTF8')) "
            "FROM cw3_structure_nodes AS n WHERE n.artifact_id=:artifact ORDER BY n.id"
        ),
        {"artifact": b.artifact_id},
    )
    return content_hash([(str(key), bytes(digest).hex()) for key, digest in rows])


def _encode(b: Binding, doc: Document, nodes: str) -> bytes:
    layout = Layout(
        prose_structure="frames-2",
        revision="word-layout-v2" if doc.word_outline is not None else "word-layout-v1",
        outline=doc.word_outline,
        stamp=b.stamp,
        nodes=nodes,
        gaps=doc.source.gaps,
        places=tuple(
            Place(
                u.location,
                u.level,
                u.section,
                u.table,
                u.eligible,
                u.boundary,
                u.numbering,
                u.cell,
                u.prose_cell,
                u.marker,
            )
            for u in doc.units
        ),
    )
    raw = layout.model_dump_json(exclude={"outline"} if layout.outline is None else None).encode()
    if len(raw) > _LIMIT:
        raise ValueError("reading_layout_too_large")
    return raw


def _decode(b: Binding, blob: bytes, raw: bytes, nodes: str, *, with_markers: bool) -> Document:
    layout = Layout.model_validate_json(raw)
    if layout.stamp != b.stamp or layout.nodes != nodes:
        raise ValueError("reading_layout_stale")
    blocks = _blocks(b, blob)
    if len(blocks) != len(layout.places):
        raise ValueError("reading_layout_length")
    units = []
    for i, (block, p) in enumerate(zip(blocks, layout.places, strict=True)):
        units.append(
            Unit(
                pos=i,
                block_id=block["block_id"],
                text=block["text"] if p.eligible else "",
                location=p.location,
                level=p.level,
                section=p.section,
                table=p.table,
                eligible=p.eligible,
                boundary=p.boundary,
                numbering=p.numbering,
                cell=p.cell,
                prose_cell=p.prose_cell,
                marker=p.marker if with_markers else None,
            )
        )
    if layout.outline and layout.outline.source_sha256 != b.source.source_sha256:
        raise ValueError("reading_layout_outline_changed")
    return _document(b, units, layout.gaps, layout.outline if with_markers else None)


def _store() -> LocalBlobStore:
    return LocalBlobStore(settings().blob_root / "reading-layouts")


def prepared(db: Session, b: Binding, blob: bytes, *, with_markers: bool) -> Document | None:
    digest = settings().reading_docx_layouts.get(b.stamp)
    if not digest or not native_source(b.profile) or b.source.format != "DOCX":
        return None
    try:
        with _store().path(digest).open("rb") as f:
            raw = f.read(_LIMIT + 1)
        if len(raw) > _LIMIT or sha256(raw).hexdigest() != digest:
            raise ValueError("reading_layout_invalid")
    except (OSError, ValueError):
        _LOG.warning("reading_layout_unavailable")
        return None
    nodes = _signature(db, b)
    try:
        return _decode(b, blob, raw, nodes, with_markers=with_markers)
    except ValueError:
        _LOG.warning("reading_layout_incompatible")
        return None


def prepare(kb: UUID, versions: tuple[UUID, ...]) -> dict[str, str]:
    """Read-only business transaction. Verify the exact round trip before pinning any layout."""
    if not 1 <= len(versions) <= 8 or len(set(versions)) != len(versions):
        raise ValueError("reading_layout_selection")
    cfg = settings()
    output = {}
    with transaction() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        selected = bindings(db, cfg.workspace_id, kb, versions)
        if any(b.source.format != "DOCX" or not native_source(b.profile) for b in selected):
            raise ValueError("reading_layout_needs_word")
        for b in selected:
            # No cache here. Verify both blobs, XML, the tree and every canonical mapping.
            doc = project(db, b, with_markers=True)
            nodes = _signature(db, b)
            raw = _encode(b, doc, nodes)
            blob = LocalBlobStore(cfg.blob_root).get(b.source.canonical_sha256)
            if _decode(b, blob, raw, nodes, with_markers=True) != doc:
                raise ValueError("reading_layout_roundtrip")
            output[b.stamp] = raw
            del doc, blob
    store = _store()
    return {stamp: store.put(raw) for stamp, raw in output.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare local Word layouts for the configured workspace.")
    parser.add_argument("--kb", type=UUID, required=True)
    parser.add_argument("--version", type=UUID, action="append", required=True)
    args = parser.parse_args()
    try:
        pins = prepare(args.kb, tuple(args.version))
    except Exception as exc:
        # A CLI traceback may include SQL parameters, configuration or a private file path.
        parser.exit(
            1,
            f"Could not prepare Word layouts ({type(exc).__name__}). Check workspace, version and originals.\n",
        )
    print(json.dumps(pins, sort_keys=True))


if __name__ == "__main__":
    main()
