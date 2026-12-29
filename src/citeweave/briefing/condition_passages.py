"""Recover authored paragraphs for explicit measurement questions in ordinary Word readings.

This is a source comparison. A shared literal is not permission to state a
relationship, a decision, the result of a calculation or a change over time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from citeweave.blobs import LocalBlobStore
from citeweave.document_profiles import content_hash, native_source
from citeweave.omml_source import REPRESENTATION
from citeweave.settings import settings

from .contract import ConditionGroup, ConditionLine, ConditionPassages, Reading, ReadRequest, condition_digest
from .extract import _FORWARD, _MARK, _NOTE, _REFERENCES
from .focus import pattern
from .guide_units import paragraphs
from .quantity import Mention, asked_value, criterion, matches
from .research_notation import replay_notation
from .research_sections import BLOCK_LIMIT, BODY, CHAR_LIMIT
from .sources import (
    Binding,
    Document,
    ProjectionCache,
    Unit,
    _cache_key,
    project,
    references,
    require,
    resolved_blocks,
)

_BODY = re.compile(r"word/document\.xml:/document/body/p\[([0-9]+)\]")
_TERMINAL = re.compile(r"[.?!。？！][\])”’\"']?$")


def _text(u: Unit) -> str:
    # Do not flatten a superscript into another digit of a written number.
    if u.notation:
        return "".join(p.value if p.kind in {"symbol", "text"} else "□" for p in u.notation)
    return u.text


def _body(u: Unit) -> int | None:
    if (
        u.eligible
        and not (u.table or u.level or u.boundary or u.verbatim_only)
        and u.text.strip()
        and (m := _BODY.fullmatch(u.block_id))
    ):
        return int(m[1])
    return None


@dataclass(frozen=True, slots=True)
class Group:
    anchor: int
    positions: tuple[int, ...]
    declared: bool
    length: int
    mark: tuple[int, int] | None = None


def _group(doc: Document, lead: Unit, prior_end: int | None) -> Group | None:
    """Keep a detached caption, its numbered answer and dependent notes.

    Require two independent adjacencies. Ordinals alone may jump over a
    dropped native paragraph. Numbering alone can restart in another list.
    """
    number = _body(lead)
    if not number or lead.numbering:
        return None
    text = _text(lead).strip()
    declared = bool(_MARK.match(text))
    first = lead.pos
    if not declared and lead.pos:
        prior = doc.units[lead.pos - 1]
        if (
            prior.section == lead.section
            and _body(prior) == number - 1
            and _MARK.fullmatch(_text(prior).strip())
        ):
            first -= 1
            declared = True
    end = lead.pos
    needs_body = bool(_FORWARD.search(text)) or not _TERMINAL.search(text)
    sequence = None
    floor = 0
    in_notes = False
    for j in range(end + 1, min(len(doc.units), first + BLOCK_LIMIT + 1)):
        row = doc.units[j]
        if row.section != lead.section:
            break
        if _body(row) != number + j - lead.pos:
            # An unreadable member is an omission, not the end of the list.
            if sequence is not None and row.numbering and row.numbering[0] == sequence:
                return None
            break
        raw = _text(row).strip()
        if _MARK.match(raw) or _REFERENCES.match(raw):
            break
        if _NOTE.match(raw) and not row.numbering:
            in_notes = True
        elif in_notes or not row.numbering or not needs_body:
            break
        else:
            series, level = row.numbering
            if sequence is None:
                floor = level
            # A deeper item may begin a new definition. Never merge a sibling
            # reset at the same level merely because it follows on the page.
            elif level < floor or (series != sequence and level <= floor):
                # An existing quoted list can be presented to exactly its
                # verified end. Do not open a new, ambiguous list fragment.
                if prior_end != end:
                    return None
                break
            sequence = series
        end = j
    if (needs_body and sequence is None) or (prior_end is not None and end < prior_end):
        return None
    if end - first >= BLOCK_LIMIT:
        return None
    length = sum(len(_text(r)) for r in doc.units[first : end + 1])
    if length > CHAR_LIMIT:
        return None
    return Group(lead.pos, tuple(range(first, end + 1)), declared, length)


def _shown(reading: Reading, source: UUID) -> dict[int, int]:
    refs = {r.label: r.ordinal for r in reading.references if r.version_id == source}
    shown: dict[int, int] = {}
    for c in reading.claims:
        positions = [refs[label] for label in c.quotes if label in refs]
        if positions:
            shown[positions[0]] = max(max(positions), shown.get(positions[0], -1))
    return shown


def groups(doc: Document, reading: Reading, need: Mention) -> tuple[Group, ...]:
    topic = pattern(reading.focus.terms)
    shown = _shown(reading, doc.source.version_id)
    found = []
    for u in doc.units:
        if u.eligible and not (u.level or u.table or u.numbering) and matches(_text(u), topic, need.quantity):
            if section := _group(doc, u, shown.get(u.pos)):
                found.append(section)
    # Prefer passages in the original reading. Also keep labelled counter-
    # evidence even when another matching statement was originally selected.
    authored = [s for s in found if s.anchor in shown or s.declared]
    selected = []
    used: set[int] = set()
    length = 0
    for piece in sorted(authored or found, key=lambda g: (g.anchor not in shown, g.anchor)):
        if used.intersection(piece.positions):
            continue
        if len(used) + len(piece.positions) > BLOCK_LIMIT or length + piece.length > CHAR_LIMIT:
            break
        used.update(piece.positions)
        selected.append(piece)
        length += piece.length
    return tuple(sorted(selected, key=lambda g: g.anchor))


def _applicable(bound: tuple[Binding, ...], request: ReadRequest) -> bool:
    return not (
        request.reply_to
        or request.header_checks
        or request.study
        or request.revision_columns
        or criterion(request.question) is None
        or not bound
        or any(
            b.source.kind != "UNCLASSIFIED" or b.source.format != "DOCX" or not native_source(b.profile)
            for b in bound
        )
    )


def source_documents(
    db: Session, bound: tuple[Binding, ...], request: ReadRequest, cache: ProjectionCache | None
) -> tuple[Document, ...]:
    if not _applicable(bound, request):
        return ()
    return tuple(project(db, b, cache, with_notation=True) for b in bound)


def _eligible(reading: Reading) -> bool:
    return bool(
        reading.focus.terms
        and reading.focus.origin == "explicit"
        and not (
            reading.choice
            or reading.focus.target
            or reading.focus.category
            or reading.excluded
            or reading.compared
            or reading.calculation
            or reading.record_order
            or reading.condition_check
            or reading.focus.amount_terms
            or reading.focus.aspects
            or any(
                d.grid or d.chapters or any(p.note or "另列条款" in p.qualifications for p in d.points)
                for d in reading.documents
            )
        )
    )


def _restore(doc: Document, reading: Reading, need: Mention, proof: ConditionPassages) -> tuple[Group, ...]:
    # A historical view has fixed anchors. Never search/rank new material in it.
    topic = pattern(reading.focus.terms)
    shown = _shown(reading, doc.source.version_id)
    kept = []
    for saved in proof.groups:
        if saved.references[0].version_id != doc.source.version_id:
            continue
        u = doc.units[saved.anchor]
        piece = _group(doc, u, shown.get(u.pos))
        if not piece or not matches(_text(u), topic, need.quantity):
            raise ValueError("condition_anchor_changed")
        kept.append(piece)
    return tuple(kept)


def _verified_projection_stamp(
    db: Session, bound: tuple[Binding, ...], docs: tuple[Document, ...], cache: ProjectionCache | None
) -> str | None:
    """Pin only the exact rich objects already verified against these node versions."""
    if cache is None:
        return None
    marks = []
    for b, doc in zip(bound, docs, strict=True):
        mark = _cache_key(db, b)
        if not any(
            (item := cache.get(prefix + mark)) is not None and item.units is doc.units
            for prefix in ("notation-v1:", "notation-tables-v1:")
        ):
            return None
        marks.append(mark)
    return content_hash(marks)


def _stamp(
    db: Session,
    bound: tuple[Binding, ...],
    reading: Reading,
    proof: ConditionPassages,
    marker: str | None = None,
) -> str:
    signature = marker or content_hash([_cache_key(db, b) for b in bound])
    return content_hash(
        [signature, reading.request.model_dump(mode="json"), reading.focus.terms, proof.view_sha256]
    )


def reopen(
    db: Session, bound: tuple[Binding, ...], reading: Reading, cache: ProjectionCache | None
) -> tuple[ConditionLine, ...]:
    """Reopen fixed positions, without reselecting them or reparsing every file."""
    proof = reading.condition_passages
    if not proof:
        return ()
    if proof.method == "value-locations-v1":
        return locations(db, bound, reading, tuple(project(db, b, cache) for b in bound))[1]
    if not proof.projection_stamp or proof.projection_stamp != _stamp(db, bound, reading, proof):
        # Also covers pre-optimization receipts and a physical DB restore.
        docs = source_documents(db, bound, reading.request, cache)
        return verified(db, bound, reading, docs)[1]
    require(
        _eligible(reading)
        and _applicable(bound, reading.request)
        and tuple(b.source.version_id for b in bound) == reading.effective_ids == reading.request.version_ids,
        "condition_scope_changed",
    )
    store = LocalBlobStore(settings().blob_root)
    for b in bound:
        require(len(store.get(b.source.canonical_sha256)) == b.size)
        store.get(b.source.source_sha256)
    refs = proof.links()
    blocks = resolved_blocks(db, bound, refs)
    lines = tuple(
        ConditionLine(label=r.label, text=b.text, notation=replay_notation(b.text))
        for r, b in zip(refs, blocks, strict=True)
    )
    require(
        condition_digest(
            proof.expression, proof.groups, lines, reading if proof.method == "quantity-context-v2" else None
        )
        == proof.view_sha256,
        "condition_view_changed",
    )
    return lines


def verified(
    db: Session,
    bound: tuple[Binding, ...],
    reading: Reading,
    docs: tuple[Document, ...],
    cache: ProjectionCache | None = None,
) -> tuple[ConditionPassages | None, tuple[ConditionLine, ...]]:
    saved = reading.condition_passages
    need = criterion(reading.request.question)
    if not (need and docs and _eligible(reading)):
        require(not saved, "condition_scope_changed")
        return None, ()
    require(
        tuple(d.source.version_id for d in docs) == reading.request.version_ids == reading.effective_ids,
        "condition_scope_changed",
    )
    candidates = tuple(
        _restore(doc, reading, need, saved) if saved else groups(doc, reading, need) for doc in docs
    )
    return _bind(db, bound, reading, docs, cache, need.raw, candidates)


def locations(
    db: Session, bound: tuple[Binding, ...], reading: Reading, docs: tuple[Document, ...]
) -> tuple[ConditionPassages | None, tuple[ConditionLine, ...]]:
    """Locate a single value within whole paragraphs. Never assert scope or comparability."""
    request = reading.request
    saved = reading.condition_passages
    need = asked_value(request.question)
    if (
        not need
        or request.reply_to
        or request.expected_head
        or request.header_checks
        or request.study
        or request.revision_columns
        or len(bound) != 1
        or len(docs) != 1
        or not _eligible(reading)
        or bound[0].source.kind != "UNCLASSIFIED"
        or bound[0].source.format != "DOCX"
        or not native_source(bound[0].profile)
    ):
        require(not saved, "condition_scope_changed")
        return None, ()
    doc = docs[0].with_paragraphs()
    version = doc.source.version_id
    require(
        (bound[0].source.version_id,) == (version,) == request.version_ids == reading.effective_ids,
        "condition_scope_changed",
    )
    # On reopen, only authenticate the original fixed anchors. The historic count
    # is part of the stored receipt. Never substitute the next occurrence.
    fixed = {g.anchor for g in saved.groups} if saved else None
    selected: list[Group] = []
    count = size = width = 0
    for row in paragraphs(doc):
        if fixed is not None and row.start not in fixed:
            continue
        if row.heading or not BODY.fullmatch(doc.units[row.start].block_id):
            continue
        if (mark := need.location(row.text)) is None:
            continue
        count += 1
        if width + len(row.at) > BLOCK_LIMIT or size + len(row.text) > CHAR_LIMIT:
            continue
        selected.append(Group(row.start, row.at, False, len(row.text), mark))
        size += len(row.text)
        width += len(row.at)
    return _bind(
        db,
        bound,
        reading,
        (doc,),
        None,
        need.expression,
        (tuple(selected),),
        saved.matched_paragraphs if saved else count,
    )


def _bind(
    db: Session,
    bound: tuple[Binding, ...],
    reading: Reading,
    docs: tuple[Document, ...],
    cache: ProjectionCache | None,
    expression: str,
    by_source: tuple[tuple[Group, ...], ...],
    matched: int | None = None,
) -> tuple[ConditionPassages | None, tuple[ConditionLine, ...]]:
    saved = reading.condition_passages
    spans = []
    wanted: dict[tuple[UUID, int], str] = {}
    for doc, selected in zip(docs, by_source, strict=True):
        version = doc.source.version_id
        require(
            sum(len(g.positions) for g in selected) <= BLOCK_LIMIT
            and sum(g.length for g in selected) <= CHAR_LIMIT,
            "condition_overflow",
        )
        for g in selected:
            spans.append(g)
            for i in g.positions:
                wanted[version, i] = f"Q{len(wanted) + 1}"
    if not wanted:
        require(not saved, "condition_view_lost")
        return None, ()
    refs = references(db, docs, wanted)
    require(len(refs) == len(wanted), "condition_source_incomplete")
    blocks = resolved_blocks(db, bound, refs)
    index = {d.source.version_id: d for d in docs}
    lines = tuple(
        ConditionLine(label=r.label, text=b.text, notation=index[r.version_id].units[r.ordinal].notation)
        for r, b in zip(refs, blocks, strict=True)
    )
    cursor = 0
    parts = []
    for g in spans:
        end = cursor + len(g.positions)
        parts.append(ConditionGroup(anchor=g.anchor, references=refs[cursor:end], match_span=g.mark))
        cursor = end
    method = saved.method if saved else "value-locations-v1" if matched is not None else "quantity-context-v2"
    proof = ConditionPassages(
        method=method,
        expression=expression,
        matched_paragraphs=matched,
        groups=tuple(parts),
        view_sha256=condition_digest(
            expression, tuple(parts), lines, reading if method != "quantity-context-v1" else None, matched
        ),
    )
    pin = saved.projection_stamp if saved else None
    if not saved and all(REPRESENTATION not in line.text or line.notation for line in lines):
        if marker := _verified_projection_stamp(db, bound, docs, cache):
            pin = _stamp(db, bound, reading, proof, marker)
    proof = proof.model_copy(update={"projection_stamp": pin})
    require(saved is None or proof == saved, "condition_view_changed")
    return proof, lines
