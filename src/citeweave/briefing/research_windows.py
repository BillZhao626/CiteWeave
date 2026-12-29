"""Recover a continuous set of complete paragraphs independently of any model."""

from __future__ import annotations

from .research_contract import WindowSpan
from .research_sections import BLOCK_LIMIT, CHAR_LIMIT, Run, _number, readable_rows, runs
from .sources import Document, require

CHANGED = "research_excerpt_changed"


def _touches(doc: Document, left, right) -> bool:
    # Unit ordinals alone can hide an omitted Word paragraph.
    n = _number(doc, left)
    return n is not None and right.follows(left) and _number(doc, right) == n + 1


def sections(doc: Document, parts: tuple[Run, ...]) -> tuple[Run, ...]:
    """Attach immediately enclosing, successively deeper headings to the first body."""
    found = []
    prefix = []
    for part in parts:
        first = part.rows[0]
        if prefix and not _touches(doc, prefix[-1], first):
            prefix = []
        if first.heading:
            if prefix and doc.units[first.start].level <= doc.units[prefix[-1].start].level:
                prefix = []
            prefix.append(first)
            continue
        if (
            prefix
            and first.section == prefix[-1].start
            and len(part.positions) + sum(len(x.at) for x in prefix) <= BLOCK_LIMIT
            and sum(len(x.text) for x in (*prefix, *part.rows)) <= CHAR_LIMIT
        ):
            part = Run((*prefix, *part.rows))
        found.append(part)
        prefix = []
    return tuple(found)


def focus(section: Run, starts: tuple[int, ...]) -> Run:
    """A heading points at its body. Two body hits retain their bridge and context."""
    ids = {row.start: i for i, row in enumerate(section.rows)}
    require(
        len(starts) == min(2, len(ids)) and len(set(starts)) == len(starts) and set(starts) <= ids.keys(),
        CHANGED,
    )
    anchors = [ids[p] for p in starts]
    if section.rows[anchors[0]].heading:
        return section
    return Run(section.rows[max(0, min(anchors) - 1) : max(anchors) + 2])


def reconstruct(doc: Document, span: WindowSpan) -> Run:
    """Verify the stored range and anchors. Never rerank to read history."""
    window = span.window
    if window is None or span.version_id != doc.source.version_id or doc.source.format != "DOCX":
        require(False, CHANGED)
        raise AssertionError
    for group in sections(doc, runs(doc, readable_rows(doc))):
        if window.starts[0] in {r.start for r in group.rows}:
            piece = focus(group, window.starts)
            require((piece.positions[0], piece.positions[-1]) == (span.first, span.last), CHANGED)
            return piece
    require(False, CHANGED)
    raise AssertionError
