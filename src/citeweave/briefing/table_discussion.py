"""Bring a printed table caption and paragraphs using its literal label together.

A label occurrence is a navigation aid. It is not proof that the authors
refer to this exact table or that the accompanying claim is true.
"""

from __future__ import annotations

import re

from .research_contract import TableDirectory, TableDiscussion, TableListing, TableMention
from .research_sections import BODY, CHAR_LIMIT, RESULT_LIMIT, readable_rows
from .sources import Document
from .study_tables import Table, caption_label

# Keep the menu smaller than the existing native-table preview budget.
_DIRECTORY_BYTES = 240_000


def directory(doc: Document, grids: tuple[Table, ...]) -> TableDirectory:
    entries: list[TableListing] = []
    budget = _DIRECTORY_BYTES
    for grid in grids:
        # Only authenticated caption text, never a title guessed from a
        # neighbour, the ordinal number or the user's question.
        caption = " ".join(doc.units[i].text.strip() for i in grid.leading)
        entry = TableListing(
            number=grid.number,
            height=len(grid.rows),
            width=grid.width,
            caption=caption,
        )
        budget -= len(entry.model_dump_json().encode()) + 1
        if budget < 0:
            break
        entries.append(entry)
    return TableDirectory(count=len(grids), entries=tuple(entries))


def _literal(marker: str) -> re.Pattern[str]:
    # Do not treat a numeric prefix as a match for decimal or section
    # labels, suffix letters or ranges. CJK prose need not use spaces.
    word = r"[a-zA-Z0-9_]" if marker.startswith("表") else r"\w"
    return re.compile(rf"(?<!{word}){re.escape(marker)}(?!{word}|[.．]\d|\s*[-–—]\s*\d)")


def discussion(doc: Document, grid: Table, room: int, used: int) -> tuple[TableDiscussion, tuple[int, ...]]:
    head = grid.leading
    marker = caption_label(doc.units[head[0]].text.strip()) if head else None
    if not marker:
        return TableDiscussion(marker=None, status="unlabelled", matches=0, paragraphs=()), ()

    needle = _literal(marker)
    matches = 0
    paragraphs: list[TableMention] = []
    points: list[int] = []
    remaining = CHAR_LIMIT - used
    for row in readable_rows(doc):
        if row.start in head:
            continue
        # A second possible caption, even outside the small-table
        # directory, makes the label unsafe for automatic pairing.
        title = caption_label(row.text.strip())
        if title and "".join(title.casefold().split()) == "".join(marker.casefold().split()):
            return TableDiscussion(marker=marker, status="ambiguous", matches=0, paragraphs=()), ()
        if (
            title
            or row.heading
            or not BODY.fullmatch(doc.units[row.start].block_id)
            or any(doc.units[p].boundary or doc.units[p].numbering or doc.units[p].notation for p in row.at)
            or not (match := needle.search(row.text))
        ):
            continue
        matches += 1
        if len(paragraphs) >= RESULT_LIMIT or len(row.at) > room or len(row.text) > remaining:
            continue
        # No cut-off suffixes or concatenation across different paragraphs.
        remaining -= len(row.text)
        room -= len(row.at)
        points.extend(row.at)
        paragraphs.append(TableMention(labels=tuple(f"T{p}" for p in row.at), start=match.start()))
    return TableDiscussion(
        marker=marker, status="single", matches=matches, paragraphs=tuple(paragraphs)
    ), tuple(points)
