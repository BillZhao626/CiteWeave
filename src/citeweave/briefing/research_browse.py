"""A reader can browse an authorized body without supplying a search string.

Only the directory is new. An opened section uses the same complete groups,
membership proof and durable excerpt format as a search in this reading.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .contract import Fixed, Reading, ReadSource
from .research_contract import SourceExcerpt
from .research_sections import (
    BLOCK_LIMIT,
    BODY,
    CHAR_LIMIT,
    Run,
    assemble_passage,
    originals,
    readable_rows,
    runs,
)
from .sources import Document, require

LIST_SIZE = 40


class BodyEntry(Fixed):
    # A directory cursor only, never a citation or an input to an edit.
    index: int
    heading: str | None
    first: str
    last: str
    paragraphs: int
    continuation: bool


class BodyIndex(Fixed):
    reading_id: UUID
    kb_id: UUID
    version: ReadSource
    total: int
    paragraphs: int
    omitted: int
    offset: int
    entries: tuple[BodyEntry, ...]
    opened: int | None
    excerpts: tuple[SourceExcerpt, ...]


@dataclass(frozen=True, slots=True)
class Leaf:
    entry: BodyEntry
    parts: tuple[Run, ...]


def _index(doc: Document) -> tuple[list[Leaf], int, int]:
    rows = readable_rows(doc)
    titles = {p.start: p.clean for p in rows if p.heading}
    pages: list[Leaf] = []
    pending: list[Run] = []
    blocks = chars = covered = 0
    continued = False

    def flush() -> None:
        first = pending[0].rows[0]
        title = titles.get(first.section) if first.section is not None else None
        pages.append(
            Leaf(
                entry=BodyEntry(
                    index=len(pages),
                    heading=title if not title or len(title) <= 160 else title[:159] + "…",
                    first=doc.units[first.start].location,
                    last=doc.units[pending[-1].rows[-1].start].location,
                    paragraphs=sum(len(g.rows) for g in pending),
                    continuation=continued,
                ),
                parts=tuple(pending),
            )
        )

    for part in runs(doc, rows):
        # Never manufacture a truncated span to fit, even across a skipped cell.
        if any(p.heading or not BODY.fullmatch(doc.units[p.start].block_id) for p in part.rows):
            continue
        size = len(part.positions)
        length = sum(len(p.text) for p in part.rows)
        if pending:
            same = part.rows[0].section == pending[-1].rows[-1].section
            if not same or blocks + size > BLOCK_LIMIT or chars + length > CHAR_LIMIT:
                flush()
                pending.clear()
                continued = same
                blocks = chars = 0
        pending.append(part)
        blocks += size
        chars += length
        covered += len(part.rows)
    if pending:
        flush()
    return pages, covered, len(rows) - len(titles) - covered


def browse_body(
    db: Session,
    turn: Reading,
    doc: Document,
    offset: int,
    opened: int | None,
) -> BodyIndex:
    version = doc.source.version_id
    require(
        turn.request.version_ids == turn.effective_ids == (version,) and doc.source.format == "DOCX",
        "research_scope_changed",
    )
    leaves, covered, omitted = _index(doc)
    if offset < 0 or offset % LIST_SIZE or (offset and offset >= len(leaves)):
        raise HTTPException(404, "research_section_not_found")
    excerpt_list = []
    if opened is not None:
        if not offset <= opened < min(len(leaves), offset + LIST_SIZE):
            raise HTTPException(404, "research_section_not_found")
        parts = leaves[opened].parts
        # Prove membership once for this bounded view. Each non-contiguous group
        # still requires a separate explicit choice and a separate save digest.
        positions = tuple(n for part in parts for n in part.positions)
        refs = originals(db, doc, positions, "X")
        cursor = 0
        for part in parts:
            end = cursor + len(part.positions)
            excerpt_list.append(
                SourceExcerpt(
                    span=part.extent(version),
                    material=assemble_passage(turn, doc, part, refs[cursor:end]),
                )
            )
            cursor = end
    return BodyIndex(
        reading_id=turn.id,
        kb_id=turn.kb_id,
        version=doc.source,
        total=len(leaves),
        paragraphs=covered,
        omitted=omitted,
        offset=offset,
        entries=tuple(leaf.entry for leaf in leaves[offset : offset + LIST_SIZE]),
        opened=opened,
        excerpts=tuple(excerpt_list),
    )
