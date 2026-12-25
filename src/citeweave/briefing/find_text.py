"""Read-only literal discovery in a committed turn's effective scope.

No search index, no new citation, no corrected history. Match within a
single authorized block and prove its original coordinate before showing
text. Only keep page-sized locations, even on a very common search.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, field_validator
from sqlalchemy.orm import Session

from .contract import Fixed, Reading, ReadWindow, Reference
from .grids import located_cells
from .sources import (
    Binding,
    Document,
    Unit,
    page_coordinates,
    references,
    require,
    resolved_blocks,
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
    location: TextLocation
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


class FindPage(Fixed):
    hits: tuple[TextHit, ...] = Field(max_length=PAGE_SIZE)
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


def _mark(b: Reading, version: UUID, u: Unit) -> str:
    return f"F{b.request.version_ids.index(version) + 1}-{u.pos + 1}"


def _point(ref: Reference, start: int, end: int) -> TextLocation:
    return TextLocation(
        version_id=ref.version_id, ordinal=ref.ordinal, text_sha256=ref.text_sha256, start=start, end=end
    )


def find(
    db: Session, b: Reading, bound: tuple[Binding, ...], docs: tuple[Document, ...], ask: FindRequest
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
    quoted.update(k for d in b.documents if d.grid for k in d.grid.labels())
    literal = Literal.for_query(ask)
    selected: dict[tuple[UUID, int], str] = {}
    positions = []
    matched = excerpted = total = blocks = 0
    for doc in docs:
        v = doc.source.version_id
        for row in doc.units:
            if not row.eligible or not row.text.strip():
                continue
            blocks += 1
            at = literal.first(row.text)
            if at < 0:
                continue
            prior = labels.get((v, row.pos))
            shown = prior is not None and prior.label in quoted
            matched += 1
            excerpted += int(shown)
            if ask.not_excerpted and shown:
                continue
            if ask.offset <= total < ask.offset + PAGE_SIZE:
                selected[v, row.pos] = _mark(b, v, row)
                positions.append((literal.original(row.text, at), prior, shown))
            total += 1
    refs = references(db, docs, selected)
    chunks = resolved_blocks(db, bound, refs)
    results = []
    for ref, block, ((start, end), prior, shown) in zip(refs, chunks, positions, strict=True):
        if prior:
            require(prior.model_copy(update={"label": ref.label}) == ref, "reading_match_changed")
        value = block.text
        require(literal.first(value[start:end]) == 0, "reading_match_changed")
        results.append(
            TextHit(
                source=ref,
                location=_point(ref, start, end),
                label=prior.label if prior else None,
                excerpted=shown,
                before=value[max(0, start - 34) : start],
                match=value[start : min(end, start + 120)],
                after=value[end : end + 42],
                more=len(value) > end + 42,
            )
        )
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


def open_hit(db: Session, b: Reading, binding: Binding, doc: Document, ask: FindOpen) -> ReadWindow:
    target = ask.location
    v = target.version_id
    if (
        v not in b.effective_ids
        or binding.source.version_id != v
        or doc.source.version_id != v
        or target.ordinal >= len(doc.units)
    ):
        raise HTTPException(404, "reading_match_not_found")
    row = doc.units[target.ordinal]
    literal = Literal.for_query(ask)
    index = literal.first(row.text) if row.eligible else -1
    if index < 0:
        raise HTTPException(404, "reading_match_not_found")
    (ref,) = references(db, (doc,), {(v, row.pos): _mark(b, v, row)})
    require(target == _point(ref, *literal.original(row.text, index)), "reading_match_changed")
    (block,) = resolved_blocks(db, (binding,), (ref,))
    if ref.cell and (cells := located_cells(doc, ref, ask.center)):
        return cells
    boxes = page_coordinates(doc, ref, block)
    if boxes and block.char_boxes:
        boxes = boxes[target.start : target.end]
    return window(doc, ref, ask.center, boxes=boxes)
