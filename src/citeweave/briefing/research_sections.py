"""Whole, bounded passages from a selected version. Search never creates a claim."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .contract import Reading, ReadWindow
from .guide_units import Paragraph, paragraphs
from .research_contract import (
    EvidenceGroup,
    ExcerptResults,
    Original,
    PreviewExcerpt,
    QuestionFocus,
    ResearchMaterial,
    Seek,
    SourceExcerpt,
    SpanChoice,
    SuggestedExcerpt,
    WindowSpan,
)
from .research_evidence import selection_hash
from .sources import Document, references, require

# The UI shows complete paragraphs. Never cross an omission to fill a window.
BODY = re.compile(r"word/document\.xml:/document/body/p\[(\d+)\](?:#representation\[\d+:\d+\])?")
BLOCK_LIMIT = 18
CHAR_LIMIT = 5400
RESULT_LIMIT = 6
TOKENS = re.compile(r"[a-z]+(?:\d+[a-z][a-z0-9]*|\d+)?|\d+(?:\.\d+)?|[\u3400-\u9fff]+|[^\W\d_]+")
HAN = re.compile(r"[\u3400-\u9fff]+")


def _tokens(value: str) -> Iterator[str]:
    # Keep identifier boundaries and numeric endpoints, including attached units.
    for m in TOKENS.finditer(unicodedata.normalize("NFKC", value).casefold()):
        t = m[0]
        if HAN.fullmatch(t):
            for i in range(len(t) - 1):
                yield t[i : i + 2]
        elif (len(t) > 1 or t.isdecimal()) and len(t) <= 80:
            yield t


def terms(value: str) -> frozenset[str]:
    return frozenset(_tokens(value))


def readable_rows(doc: Document) -> tuple[Paragraph, ...]:
    # XML attributes and style definitions must never act as search terms.
    return tuple(
        replace(r, text="".join(t.value for t in doc.units[r.start].notation))
        if doc.units[r.start].notation
        else r
        for r in paragraphs(doc)
    )


def _number(doc: Document, row: Paragraph) -> int | None:
    match = BODY.fullmatch(doc.units[row.start].block_id)
    return int(match[1]) if match else None


@dataclass(frozen=True, slots=True)
class Run:
    rows: tuple[Paragraph, ...]

    @property
    def positions(self) -> tuple[int, ...]:
        return tuple(p for r in self.rows for p in r.at)

    def extent(self, version: UUID) -> SpanChoice:
        return SpanChoice(version_id=version, first=self.rows[0].start, last=self.rows[-1].at[-1])


def runs(doc: Document, rows: tuple[Paragraph, ...]) -> tuple[Run, ...]:
    result = []
    part: list[Paragraph] = []
    last = None
    blocks = size = 0
    for row in rows:
        number = _number(doc, row)
        more = len(row.at)
        stop = (
            not part
            or number is None
            or last is None
            or number != last + 1
            or not row.follows(part[-1])
            or row.heading
            or part[-1].heading
            or part[-1].section != row.section
        )
        if stop or blocks + more > BLOCK_LIMIT or size + len(row.text) > CHAR_LIMIT:
            if part:
                result.append(Run(tuple(part)))
            part = []
            blocks = size = 0
        if more <= BLOCK_LIMIT and len(row.text) <= CHAR_LIMIT:
            part.append(row)
            blocks += more
            size += len(row.text)
        last = number
    if part:
        result.append(Run(tuple(part)))
    return tuple(result)


@dataclass(frozen=True, slots=True)
class Match:
    run: Run
    query: tuple[str, ...]
    context: tuple[str, ...]
    scores: tuple[float, float]
    shared: tuple[str, ...] = ()


def rank(
    parts: tuple[Run, ...], query: str, context: str = "", *, focus: frozenset[str] = frozenset()
) -> list[Match]:
    """Distinct lexical witnesses. Earlier evidence breaks ties, never overrides the specified question."""
    need = terms(query)
    previous = terms(context) - need
    wanted = need | previous
    if not wanted:
        return []
    freq: Counter[str] = Counter()
    matches = []
    for part in parts:
        found = set()
        for row in part.rows:
            found.update(terms(row.text) & wanted)
        freq.update(found)
        if found:
            matches.append((part, found))
    # Preserve the entire existing order when the current query has a
    # lexical match, including ties between similarly named objects.
    if need.intersection(freq):
        focus = frozenset()
    weights = {k: math.log((len(parts) + 1) / (f + 0.5)) for k, f in freq.items()}

    def ordered(keys):
        return tuple(sorted(keys, key=lambda k: (-weights[k], k)))

    def score(keys):
        return math.fsum(weights[k] for k in keys)

    ranked = []
    for part, found in matches:
        literal = ordered(found & need)
        carried = ordered(found & previous)
        shared = tuple(t for t in carried if t in focus)
        ranked.append(Match(part, literal, carried, (score(literal), score(carried)), shared))
    # This can only reorder ties on the explicit query. A question term which
    # never appeared in the selected original cannot introduce a new hit.
    return sorted(ranked, key=lambda x: (x.scores[0], score(x.shared), x.scores[1]), reverse=True)


def originals(db: Session, doc: Document, positions: tuple[int, ...], prefix: str) -> tuple[Original, ...]:
    keys = {(doc.source.version_id, p): f"{prefix}{p}" for p in positions}
    refs = references(db, (doc,), keys)
    require(len(refs) == len(positions), "research_source_incomplete")
    return tuple(
        Original(ref=r, text=doc.units[r.ordinal].text, notation=doc.units[r.ordinal].notation) for r in refs
    )


def _material(db: Session, reading: Reading, doc: Document, part: Run) -> ResearchMaterial:
    return assemble_passage(reading, doc, part, originals(db, doc, part.positions, "X"))


def assemble_passage(
    reading: Reading, doc: Document, part: Run, quotes: tuple[Original, ...]
) -> ResearchMaterial:
    version = doc.source.version_id
    require(
        tuple(o.ref.ordinal for o in quotes) == part.positions
        and all(o.ref.version_id == version for o in quotes),
        "research_source_incomplete",
    )
    span = part.extent(version)
    group = EvidenceGroup(
        key=f"excerpt-{version}-{span.first}-{span.last}",
        title=part.rows[0].clean[:180],
        role="passage",
        source=doc.source,
        labels=tuple(r.ref.label for r in quotes),
    )
    return ResearchMaterial(
        kb_id=reading.kb_id,
        reading_id=reading.id,
        question=reading.request.question,
        title=reading.title,
        groups=(group,),
        originals=quotes,
        evidence_digest=selection_hash(reading.id, (group,), quotes),
    )


def capture_starts(doc: Document, page: ReadWindow) -> tuple[int, ...]:
    """Offer only visible body starts, never a cell, heading or a split tail."""
    if doc.source.format != "DOCX":
        return ()
    tails = {p for span in page.paragraphs for p in range(span.first + 1, span.first + span.count)}
    return tuple(
        b.ordinal
        for b in page.blocks
        if b.ordinal not in tails
        and not b.cell
        and not b.heading
        and not doc.units[b.ordinal].table
        and BODY.fullmatch(doc.units[b.ordinal].block_id)
    )


def capture(
    db: Session, reading: Reading, doc: Document, page: ReadWindow, choice: PreviewExcerpt
) -> SourceExcerpt:
    """Reader picks an observed paragraph. Expand with the existing save contract."""
    invalid = "research_selection_changed"
    require(
        page.reference.version_id == doc.source.version_id == choice.version_id
        and choice.version_id in reading.effective_ids
        and choice.ordinal in capture_starts(doc, page),
        invalid,
    )
    visible = {b.ordinal: b for b in page.blocks}
    for part in runs(doc, readable_rows(doc)):
        row = next((r for r in part.rows if r.start == choice.ordinal), None)
        if row is None:
            continue
        # Hash canonical physical text, not the optional mathematical presentation.
        require(
            all(
                p in visible
                and visible[p].location == doc.units[p].location
                and visible[p].text == doc.units[p].text
                for p in row.at
            )
            and sha256("".join(visible[p].text for p in row.at).encode()).hexdigest() == choice.text_sha256,
            invalid,
        )
        return SourceExcerpt(span=part.extent(choice.version_id), material=_material(db, reading, doc, part))
    raise HTTPException(409, "research_excerpt_unavailable")


def restore(db: Session, reading: Reading, doc: Document, span: SpanChoice) -> ResearchMaterial:
    require(
        doc.source.version_id == span.version_id and span.version_id in reading.effective_ids,
        "research_scope_changed",
    )
    if isinstance(span, WindowSpan):
        from .research_windows import reconstruct

        return _material(db, reading, doc, reconstruct(doc, span))
    for piece in runs(doc, readable_rows(doc)):
        if piece.rows[0].start == span.first and piece.rows[-1].at[-1] == span.last:
            return _material(db, reading, doc, piece)
    require(False, "research_excerpt_changed")
    raise AssertionError


def scoped_rank(
    parts: tuple[Run, ...], query: str, context: str, *, earlier: str | None, reading: str
) -> tuple[list[Match], QuestionFocus | None]:
    if earlier is None:
        return rank(parts, query, context), None
    # Keep the two user questions separate so the reader can inspect
    # which terms each one contributed. No text from a topic title or note.
    evidence = terms(context) - terms(query)
    # Show terms in reading order, independent of their weight in the sort.
    before = tuple(dict.fromkeys(t for t in _tokens(earlier) if t in evidence))
    current = tuple(dict.fromkeys(t for t in _tokens(reading) if t in evidence))
    shared = frozenset((*before, *current))
    matches = rank(parts, query, context, focus=shared)
    if any(m.query for m in matches):
        return matches, QuestionFocus(direct=True, earlier=(), reading=(), missing=())
    missing = set(shared)
    for m in matches:
        missing.difference_update(m.shared)
    return matches, QuestionFocus(
        direct=False,
        earlier=before,
        reading=current,
        missing=tuple(t for t in dict.fromkeys((*before, *current)) if t in missing),
    )


def seek(
    db: Session, reading: Reading, doc: Document, body: Seek, context: str, *, earlier: str | None = None
) -> ExcerptResults:
    require(
        doc.source.version_id == body.version_id and body.version_id in reading.effective_ids,
        "research_scope_changed",
    )
    rows = readable_rows(doc)
    parts = runs(doc, rows)
    require((earlier is not None) == bool(body.follow and body.follow.focus), "research_scope_changed")
    ranked, focus = scoped_rank(parts, body.query, context, earlier=earlier, reading=reading.request.question)
    candidates = tuple(
        SuggestedExcerpt(
            span=m.run.extent(body.version_id),
            material=_material(db, reading, doc, m.run),
            terms=m.query[:24],
            from_source=m.context[:24],
            shared=m.shared[:24],
        )
        for m in ranked[:RESULT_LIMIT]
    )
    # A version with a shared subject can still have no occurrence of a supplied number.
    # Scope the negative observation to the actual search, never to the original file.
    explicit = {t for t in terms(body.query) if t.isascii() and any(c.isdigit() for c in t)}
    for match in ranked:
        explicit.difference_update(match.query)
    return ExcerptResults(
        missing_literals=tuple(sorted(explicit)),
        focus=focus,
        request=body,
        version=doc.source,
        paragraphs=len(rows),
        groups=len(parts),
        matched=len(ranked),
        omitted=len(rows) - sum(len(p.rows) for p in parts),
        candidates=candidates,
    )
