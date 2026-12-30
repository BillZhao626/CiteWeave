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
from .guide_units import Paragraph
from .research_contract import Original, SourceExcerpt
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


def _index(doc: Document, *, rows: tuple[Paragraph, ...] | None = None) -> tuple[list[Leaf], int, int]:
    if rows is None:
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


class SkimParagraph(Fixed):
    # The directory page is a locator. A skim never supplies a savable edit.
    entry: int
    offset: int
    pieces: tuple[Original, ...]


class BodySkim(Fixed):
    reading_id: UUID
    kb_id: UUID
    version: ReadSource
    sections: int
    page_size: int
    paragraphs: int
    omitted: int
    rows: tuple[SkimParagraph, ...]


def _bookends(leaves: list[Leaf], rows: tuple[Paragraph, ...]) -> tuple[int, list[tuple[int, Paragraph]]]:
    """Start each chosen section before offering any second paragraphs."""
    # Key by the physical heading ordinal, not its wording or directory page.
    pages = {row.start: leaf.entry.index for leaf in leaves for part in leaf.parts for row in part.rows}
    starts: dict[int | None, list[Paragraph]] = {}
    total = 0
    for row in rows:
        if row.heading:
            continue
        if row.start in pages:
            total += len(row.text)
        # Keep an omitted lead in its place. Never promote the next sentence
        # past an oversize condition or a paragraph we cannot reopen.
        head = starts.setdefault(row.section, [])
        if len(head) < 2:
            head.append(row)
    groups = list(starts.values())
    if len(groups) > 3:
        groups = [groups[0], *groups[-2:]]
    remaining = min(CHAR_LIMIT, total // 4)
    capacity = BLOCK_LIMIT
    chosen: list[tuple[int, Paragraph]] = []
    for i in range(2):
        continuing = []
        for group in groups:
            if i >= len(group):
                continue
            row = group[i]
            if row.start not in pages or len(row.text) > remaining or len(row.at) > capacity:
                # Never start midway through a section after skipping its lead.
                continue
            chosen.append((pages[row.start], row))
            remaining -= len(row.text)
            capacity -= len(row.at)
            continuing.append(group)
        groups = continuing
    return len(starts), sorted(chosen, key=lambda x: x[1].start)


def skim_body(db: Session, turn: Reading, doc: Document) -> BodySkim:
    """An optional structural reading aid, independent of queries and saved answers."""
    version = doc.source.version_id
    require(
        turn.request.version_ids == turn.effective_ids == (version,) and doc.source.format == "DOCX",
        "research_scope_changed",
    )
    source_rows = readable_rows(doc)
    leaves, covered, omitted = _index(doc, rows=source_rows)
    sections, chosen = _bookends(leaves, source_rows)
    positions = tuple(p for _, row in chosen for p in row.at)
    refs = originals(db, doc, positions, "X") if positions else ()
    require(
        tuple(o.ref.ordinal for o in refs) == positions and all(o.ref.version_id == version for o in refs),
        "research_source_incomplete",
    )
    rows = []
    cursor = 0
    for entry, row in chosen:
        end = cursor + len(row.at)
        rows.append(
            SkimParagraph(
                entry=entry,
                offset=entry // LIST_SIZE * LIST_SIZE,
                pieces=refs[cursor:end],
            )
        )
        cursor = end
    return BodySkim(
        reading_id=turn.id,
        kb_id=turn.kb_id,
        version=doc.source,
        sections=sections,
        page_size=LIST_SIZE,
        paragraphs=covered,
        omitted=omitted,
        rows=tuple(rows),
    )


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
