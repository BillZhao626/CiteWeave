"""Read-only literal discovery in a committed turn's effective scope.

No search index, no new citation, no corrected history. Match within an
authorized block or one verified complete native paragraph, keeping
physical offsets for every highlighted block. Only keep page-sized locations, even on a very common search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal as Tag
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, field_validator
from sqlalchemy.orm import Session

from .contract import Fixed, Reading, ReadWindow, Reference
from .focus import pattern
from .grids import located_cells
from .sources import (
    Binding,
    Document,
    Unit,
    page_coordinates,
    references,
    require,
    resolved_blocks,
    whole_paragraphs,
    window,
)

PAGE_SIZE = 12
_ASCII = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


class TextNeedle(Fixed):
    query: str = Field(min_length=1, max_length=96)
    match_case: bool = False
    ignore_spaces: bool = False

    @field_validator("query")
    @classmethod
    def single(cls, v: str) -> str:
        if not v.strip() or any(ord(c) < 32 for c in v):
            raise ValueError("reading_find_query_required")
        return v.strip()


class FindRequest(TextNeedle):
    version_id: UUID | None = None
    not_excerpted: bool = False
    offset: int = Field(default=0, ge=0, le=400_000)


class TextLocation(Fixed):
    version_id: UUID
    ordinal: int = Field(ge=0, lt=100_000)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class FindOpen(TextNeedle):
    continuation: tuple[TextLocation, ...] = Field(default_factory=tuple, max_length=5)
    location: TextLocation
    center: int | None = Field(default=None, ge=0, lt=100_000)


class FindTogether(Fixed):
    """Use only the facets already bound to a committed recommendation request."""

    all_facets: Tag[True]
    version_id: UUID
    not_excerpted: bool = False
    offset: int = Field(default=0, ge=0, le=400_000)


class FindSection(Fixed):
    """Locate a single typed topic in a verified DOCX outline. Never supply a replacement topic."""

    section_opening: Tag[True]
    version_id: UUID | None = None
    not_excerpted: bool = False
    offset: int = Field(default=0, ge=0, le=400_000)


class OpenSection(Fixed):
    section_opening: Tag[True]
    location: TextLocation
    center: int | None = Field(default=None, ge=0, lt=100_000)


class FacetSpan(Fixed):
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class OpenTogether(Fixed):
    location: TextLocation
    spans: tuple[FacetSpan, ...] = Field(min_length=2, max_length=6)
    center: int | None = Field(default=None, ge=0, lt=100_000)


class TextHit(Fixed):
    location: TextLocation
    source: Reference
    before: str = Field(max_length=34)
    match: str = Field(max_length=120)
    after: str = Field(max_length=42)
    more: bool
    label: str | None
    excerpted: bool


class ContinuedHit(TextHit):
    continuation: tuple[TextLocation, ...] = Field(min_length=1, max_length=5)


class FacetHit(TextHit):
    # One disjoint mark per facet in the saved question's order.
    spans: tuple[FacetSpan, ...] = Field(min_length=2, max_length=6)


class FindPage(Fixed):
    hits: tuple[FacetHit | ContinuedHit | TextHit, ...] = Field(max_length=PAGE_SIZE)
    blocks: int
    gaps: int
    matched: int
    excerpted: int
    total: int
    previous_offset: int | None
    next_offset: int | None


@dataclass(frozen=True, slots=True)
class Literal:
    term: str
    fold_case: bool
    ignore_spaces: bool

    @classmethod
    def for_query(cls, q: TextNeedle) -> Literal:
        s = "".join(q.query.split()) if q.ignore_spaces else q.query
        fold = not q.match_case and any(c.isascii() and c.isalpha() for c in s)
        return cls(s.translate(_ASCII) if fold else s, fold, q.ignore_spaces)

    def first(self, s: str) -> int:
        if self.ignore_spaces:
            s = "".join(s.split())
        if self.fold_case:
            s = s.translate(_ASCII)
        return s.find(self.term)

    def original(self, text: str, index: int) -> tuple[int, int]:
        if index < 0:
            raise ValueError("reading_match_missing")
        end = index + len(self.term)
        if not self.ignore_spaces:
            return index, end
        # Count original Unicode code points only on visible hits.
        # ASCII case folding is always one to one. No Unicode expansion,
        # diacritic removal or joining of separate blocks.
        n = 0
        start = -1
        for i, char in enumerate(text):
            if char.isspace():
                continue
            if n == index:
                start = i
            n += 1
            if n == end:
                return start, i + 1
        raise ValueError("reading_match_offset")


def lookup_label(b: Reading, version: UUID, u: Unit) -> str:
    return f"F{b.request.version_ids.index(version) + 1}-{u.pos + 1}"


def _point(ref: Reference, start: int, end: int) -> TextLocation:
    return TextLocation(
        version_id=ref.version_id, ordinal=ref.ordinal, text_sha256=ref.text_sha256, start=start, end=end
    )


@dataclass(frozen=True, slots=True)
class SameBlock:
    expressions: tuple[re.Pattern[str], ...]

    @classmethod
    def from_turn(cls, b: Reading) -> SameBlock:
        if b.focus.target != "submissions" or len(b.focus.facets) < 2:
            raise HTTPException(404, "reading_match_not_found")
        return cls(tuple(pattern(f.alternatives) for f in b.focus.facets))

    @staticmethod
    def can_read(u: Unit) -> bool:
        return u.eligible and not (u.table or u.cell or u.boundary or u.level)

    def locate(self, text: str) -> tuple[FacetSpan, ...]:
        # Take the first occurrence of each group. Never use overlapping
        # spans for two conditions or join adjacent blocks.
        spans: list[FacetSpan] = []
        for rx in self.expressions:
            match = rx.search(text)
            if not match:
                return ()
            start, end = match.span()
            if any(p.start < end and start < p.end for p in spans):
                return ()
            spans.append(FacetSpan(start=start, end=end))
        return tuple(spans)


def _section_position(b: Reading, doc: Document) -> int | None:
    from .submissions import opening_focus, opening_proposal

    if len(b.effective_ids) < 2 or not opening_focus(b.focus):
        raise HTTPException(404, "reading_match_not_found")
    match = opening_proposal(doc, b.focus.topic)
    if not match:
        return None
    title = match[1].heading
    # Keep literal discovery's ASCII case handling and exact offsets.
    if title.text.strip().translate(_ASCII) != b.focus.topic.translate(_ASCII):
        return None
    return title.pos


def _literal(b: Reading, ask: TextNeedle | FindSection | OpenSection) -> Literal:
    if isinstance(ask, TextNeedle):
        return Literal.for_query(ask)
    return Literal(b.focus.topic.translate(_ASCII), True, False)


@dataclass(frozen=True, slots=True)
class Mention:
    """One occurrence, possibly split by storage inside one proven Word paragraph."""

    units: tuple[Unit, ...]
    marks: tuple[tuple[int, int, int], ...]  # physical ordinal and block-local code points
    facets: tuple[FacetSpan, ...] = ()

    @property
    def pos(self):
        return self.marks[0][0]

    def checked(self, refs, rows):
        # Include *all* physical parts in membership validation, even if a
        # match starts in the middle or only touches one end of the run.
        require(
            all(rows[u.pos].text == u.text for u in self.units),
            "reading_match_changed",
        )
        return tuple(_point(refs[p], lo, hi) for p, lo, hi in self.marks)


def _locate(units: tuple[Unit, ...], literal: Literal | None, together: SameBlock | None) -> Mention | None:
    first = units[0]
    if together:
        if len(units) != 1 or not together.can_read(first):
            return None
        spans = together.locate(first.text)
        return Mention(units, ((first.pos, spans[0].start, spans[0].end),), spans) if spans else None
    assert literal is not None
    text = "".join(x.text for x in units)
    at = literal.first(text)
    if at < 0:
        return None
    lo, hi = literal.original(text, at)
    marks = []
    base = 0
    for u in units:
        top = base + len(u.text)
        if top > lo and base < hi:
            marks.append((u.pos, max(0, lo - base), min(hi, top) - base))
        base = top
    return Mention(units, tuple(marks))


def _groups(doc: Document, joined: bool):
    # Never infer membership from the printed paragraph number, proximity
    # or text similarity. Only complete_runs has verified the parent hash.
    widths = {p: len(parts) for p, parts in doc.runs} if joined else {}
    pos = 0
    while pos < len(doc.units):
        end = pos + widths.get(pos, 1)
        yield doc.units[pos:end]
        pos = end


def _validated(db, bound, docs, selected):
    refs = references(db, docs, selected)
    original = resolved_blocks(db, bound, refs)
    ref_map = {b.source.version_id: {} for b in bound}
    texts = {v: {} for v in ref_map}
    for ref, block in zip(refs, original, strict=True):
        ref_map[ref.version_id][ref.ordinal] = ref
        texts[ref.version_id][ref.ordinal] = block
    return ref_map, texts


def find(
    db: Session,
    b: Reading,
    bound: tuple[Binding, ...],
    docs: tuple[Document, ...],
    ask: FindRequest | FindTogether | FindSection,
) -> FindPage:
    wanted_ids = (ask.version_id,) if ask.version_id else b.effective_ids
    require(
        all(vid in b.effective_ids for vid in wanted_ids)
        and tuple(d.source.version_id for d in docs)
        == tuple(x.source.version_id for x in bound)
        == wanted_ids
    )
    labels = {(r.version_id, r.ordinal): r for r in (*b.references, *b.excluded)}
    quoted = {k for c in b.claims for k in c.quotes}
    if getattr(b, "study_proof", None) is not None:
        quoted.update(r.label for r in b.references)
    quoted.update(p.proposal_heading.label for d in b.documents for p in d.points if p.proposal_heading)
    quoted.update(k for d in b.documents if d.grid for k in d.grid.labels())
    literal = None if isinstance(ask, FindTogether) else _literal(b, ask)
    together = SameBlock.from_turn(b) if isinstance(ask, FindTogether) else None
    selected: dict[tuple[UUID, int], str] = {}
    positions = []
    matched = excerpted = total = blocks = 0
    joined = isinstance(ask, FindRequest)
    if joined:
        docs = tuple(d.with_paragraphs() for d in docs)
    for doc in docs:
        v = doc.source.version_id
        title = _section_position(b, doc) if isinstance(ask, FindSection) else None
        for units in _groups(doc, joined):
            row = units[0]
            if not row.eligible or not row.text.strip() or (together and not together.can_read(row)):
                continue
            blocks += 1
            if isinstance(ask, FindSection) and row.pos != title:
                continue
            found = _locate(units, literal, together)
            if found is None:
                continue
            prior = labels.get((v, found.pos))
            shown = prior is not None and prior.label in quoted
            matched += 1
            excerpted += int(shown)
            if ask.not_excerpted and shown:
                continue
            if ask.offset <= total < ask.offset + PAGE_SIZE:
                for u in units:
                    selected[v, u.pos] = lookup_label(b, v, u)
                positions.append((v, found, prior, shown))
            total += 1
    table, originals = _validated(db, bound, docs, selected)
    results: list[TextHit] = []
    for v, found, prior, shown in positions:
        ref = table[v][found.pos]
        rows = originals[v]
        first, *tail = found.checked(table[v], rows)
        if prior:
            require(prior.model_copy(update={"label": ref.label}) == ref, "reading_match_changed")
        value = "".join(rows[p].text[lo:hi] for p, lo, hi in found.marks)
        if literal:
            require(literal.first(value) == 0, "reading_match_changed")
        else:
            assert together is not None
            require(together.locate(rows[found.pos].text) == found.facets, "reading_match_changed")
        last = tail[-1] if tail else first
        end_text = rows[last.ordinal].text
        hit = TextHit(
            source=ref,
            location=first,
            label=prior.label if prior else None,
            excerpted=shown,
            before=rows[first.ordinal].text[max(0, first.start - 34) : first.start],
            match=value[:120],
            after=end_text[last.end : last.end + 42],
            more=len(end_text) > last.end + 42,
        )
        if tail:
            hit = ContinuedHit(**hit.model_dump(), continuation=tuple(tail))
        elif found.facets:
            hit = FacetHit(**hit.model_dump(), spans=found.facets)
        results.append(hit)
    return FindPage(
        hits=tuple(results),
        blocks=blocks,
        gaps=sum(d.source.gaps for d in docs),
        matched=matched,
        excerpted=excerpted,
        total=total,
        previous_offset=max(0, ask.offset - PAGE_SIZE) if ask.offset else None,
        next_offset=ask.offset + PAGE_SIZE if ask.offset + PAGE_SIZE < total else None,
    )


def open_hit(
    db: Session, b: Reading, binding: Binding, doc: Document, ask: FindOpen | OpenTogether | OpenSection
) -> ReadWindow:
    target = ask.location
    v = target.version_id
    if (
        v not in b.effective_ids
        or binding.source.version_id != v
        or doc.source.version_id != v
        or target.ordinal >= len(doc.units)
    ):
        raise HTTPException(404, "reading_match_not_found")
    joined = isinstance(ask, FindOpen)
    if joined:
        doc = doc.with_paragraphs()
    row = doc.units[target.ordinal]
    if isinstance(ask, OpenSection):
        require(_section_position(b, doc) == row.pos, "reading_match_changed")
    if not row.eligible:
        raise HTTPException(404, "reading_match_not_found")
    if isinstance(ask, OpenTogether):
        literal = None
        together = SameBlock.from_turn(b)
    else:
        literal = _literal(b, ask)
        together = None
    units = (row,)
    if joined and doc.runs:
        for start, parts in doc.runs:
            if start <= row.pos < start + len(parts):
                units = doc.units[start : start + len(parts)]
                break
    found = _locate(units, literal, together)
    if found is None:
        if together:
            raise HTTPException(409, "reading_match_changed")
        raise HTTPException(404, "reading_match_not_found")
    if isinstance(ask, OpenTogether):
        require(found.facets == ask.spans, "reading_match_changed")
    selected = {(v, u.pos): lookup_label(b, v, u) for u in units}
    table, originals = _validated(db, (binding,), (doc,), selected)
    points = found.checked(table[v], originals[v])
    continuation = ask.continuation if isinstance(ask, FindOpen) else ()
    require((target, *continuation) == points, "reading_match_changed")
    ref = table[v][row.pos]
    block = originals[v][row.pos]
    if ref.cell and (cells := located_cells(doc, ref, ask.center)):
        return cells
    boxes = page_coordinates(doc, ref, block)
    if boxes and block.char_boxes:
        boxes = boxes[target.start : target.end]
    view = window(doc, ref, ask.center, boxes=boxes)
    return whole_paragraphs(doc, view) if joined and doc.runs else view
