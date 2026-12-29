"""Evidence units shared by section guides. No document identity is inferred."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .compose import _content
from .contract import Category, Purpose
from .sources import Document


@dataclass(frozen=True, slots=True)
class Paragraph:
    at: tuple[int, ...]
    text: str
    heading: bool
    section: int | None

    @property
    def start(self) -> int:
        return self.at[0]

    @property
    def clean(self) -> str:
        return " ".join(self.text.split())

    def follows(self, other: Paragraph) -> bool:
        return self.start == other.at[-1] + 1


@dataclass(frozen=True)
class Pick:
    role: str
    rows: tuple[Paragraph, ...]
    kind: Category = "summary"
    visible: tuple[int, int] | None = None

    @property
    def members(self) -> tuple[int, ...]:
        return tuple(n for row in self.rows for n in row.at)


@dataclass(frozen=True, slots=True)
class Answer:
    text: str
    source: Paragraph


@dataclass(frozen=True)
class Guide:
    title: str
    boundary: str
    groups: tuple[tuple[Pick, ...], ...]
    purpose: Purpose = "overview"
    suggestions: tuple[str, ...] = ()
    terms: tuple[str, ...] = ()
    continued: bool = False
    answer: Answer | None = None


Rows = tuple[Paragraph, ...]


def paragraphs(document: Document, *, start_before: int | None = None) -> Rows:
    """Tables, directories, hidden material and partial paragraphs break adjacency."""
    doc = _content(document)
    lengths = {first: len(parts) for first, parts in doc.runs}
    rows = []
    cursor = 0
    # Bound the starting position only. A complete paragraph can cross the cutoff.
    stop = len(doc.units) if start_before is None else min(start_before, len(doc.units))
    while cursor < stop:
        end = cursor + lengths.get(cursor, 1)
        parts = doc.units[cursor:end]
        lead = parts[0]
        if all(p.eligible and not p.table and p.text.strip() for p in parts):
            line = "".join(p.text for p in parts)
            rows.append(Paragraph(tuple(range(cursor, end)), line, bool(lead.level), lead.section))
        cursor = end
    return tuple(rows)


def words(value: str) -> frozenset[str]:
    """Literal overlap used for linking, never a semantic similarity score."""
    return frozenset(
        w
        for w in re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", value.casefold())
        if len(w) > 1 and w not in _FUNCTION
    )


_FUNCTION = frozenset(
    "be been to of or at on from in by an as is are for if it the and also that these this we "
    "our with which can will has have should would more their only was all they into either but "
    "such other use used observation proposal support document following case cases".split()
)


def shared_title(a: str, b: str) -> bool:
    left, right = words(a), words(b)
    if min(len(left), len(right)) < 2:
        return False
    # Both headings must retain a majority of their own content words.
    return 2 * len(left & right) > max(len(left), len(right))


def consecutive(rows: Rows) -> bool:
    return all(b.follows(a) for a, b in zip(rows, rows[1:], strict=False))


def sentences(line: str):
    """Literal offsets only. Keep dotted initialisms, decimals and e.g. intact."""
    start = 0
    for end in re.finditer(
        r"(?<!\bi\.e)(?<!\be\.g)(?<!\bFig)(?<!\bet al)(?<!\bvs)[!?。！？.](?=\s+(?:[A-ZΑ-Ω0-9]|[\u3400-\u9fff])|\s*$)",
        line,
    ):
        stop = end.end()
        yield start, stop, line[start:stop]
        start = stop
        while start < len(line) and line[start].isspace():
            start += 1
    if line[start:].strip():
        yield start, len(line), line[start:]


def excerpt(
    role: str, row: Paragraph, start: int = 0, end: int | None = None, kind: Category = "summary"
) -> Pick:
    interval = (start, end or len(row.text))
    return Pick(role, (row,), kind, None if interval == (0, len(row.text)) else interval)
