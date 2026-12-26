"""Compare complete, same-heading source sections, without inferring chronology."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .arithmetic import chapter_calculation
from .contract import (
    PROSE_FORMATS,
    ComparedSection,
    Excerpt,
    Reading,
    ReadingFocus,
    ReadPoint,
    Reference,
    SourceBrief,
)
from .extract import Item, Selection, candidates, identity
from .outline import Area, authored
from .sources import Document

# Display limits for one quick comparison, applied only to complete sections.
# No new calls to search, embeddings or a language model.
_MAX_SECTIONS = 6
_MAX_PARAGRAPHS = 6
_SIDE_CHARACTERS = 3200


@dataclass(frozen=True)
class Aligned:
    sides: tuple[tuple[tuple[Area, ...], Selection], ...]
    total: tuple[int, int]


def _sections(doc: Document, focus: ReadingFocus) -> tuple[dict[str, tuple[Area, tuple[Item, ...]]], int]:
    areas = tuple(a for a in authored(doc) if a.parent is None)
    available: dict[str, tuple[Area, tuple[Item, ...]]] = {}
    if not areas:
        return available, 0
    items = {i.body.pos: i for i in candidates(doc, focus)[0]}
    for a in areas:
        start = a.heading.pos
        name = a.heading.text.strip()
        if not a.unique or not 1 < len(name) <= 96 or a.body > _MAX_PARAGRAPHS:
            continue
        members = []
        # Do not mix a subheading, hidden object, table or incomplete body
        # with its parent. Keep each original paragraph and its own status.
        for u in doc.units[start + 1 : a.end]:
            if not u.eligible or u.level or u.table or u.boundary:
                break
            if not u.text.strip():
                continue
            if u.section != start or len(u.text) > 820:
                break
            p = items.get(u.pos)
            if p is None:
                # Retain short authored clauses (a brief "closed" can govern
                # an entire section), without assigning an inferred status.
                p = Item("mention", u, (a.heading,))
            if (
                p.body.section != start
                or not p.anchors
                or p.anchors[0].pos != start
                or any(v.section != start or v.pos < start or v.pos > u.pos for v in p.anchors)
            ):
                break
            members.append(p)
        else:
            if len(members) == a.body:
                available[name] = (a, tuple(members))
    return available, len(areas)


def align(documents: tuple[Document, ...], focus: ReadingFocus) -> Aligned | None:
    """An unscoped two-source comparison is a section task, not two top hits."""
    if (
        len(documents) != 2
        or focus.target != "passage"
        or focus.purpose != "compare"
        or focus.terms
        or focus.refinements
        or focus.category
        or focus.aspects
        or any(d.source.kind != "UNCLASSIFIED" or d.source.format not in PROSE_FORMATS for d in documents)
    ):
        return None
    (left, n), (right, m) = (_sections(d, focus) for d in documents)
    common = [k for k in left if k in right]
    # A changed paragraph is evidence of different wording, not proof of
    # changed policy. Prioritize such sections but keep identical controls.
    common.sort(
        key=lambda k: tuple(i.body.text for i in left[k][1]) == tuple(i.body.text for i in right[k][1])
    )
    chosen: list[str] = []
    length = [0, 0]
    for name in common:
        if len(chosen) >= _MAX_SECTIONS:
            break
        costs = [sum(len(i.body.text) for i in group[name][1]) for group in (left, right)]
        if any(length[j] + costs[j] > _SIDE_CHARACTERS for j in range(2)):
            continue
        chosen.append(name)
        length = [length[j] + costs[j] for j in range(2)]
    if not chosen:
        return None

    sides = []
    for d, groups in zip(documents, (left, right), strict=True):
        sections = tuple(groups[k][0] for k in chosen)
        rows = tuple(i for k in chosen for i in groups[k][1])
        label, lead = identity(d)
        sides.append(
            (sections, Selection(label, lead, 0, rows, dict(Counter(i.kind for i in rows)), len(rows)))
        )
    return Aligned(tuple(sides), (n, m))


def _side(
    d: SourceBrief, heading: str, texts: dict[str, str], refs: dict[str, Reference]
) -> tuple[ReadPoint, ...]:
    points = tuple(p for p in d.points if p.chapter == heading)
    seen = refs[heading].ordinal
    expected = texts[heading].strip()
    if not points or len(points) > _MAX_PARAGRAPHS or not expected or len(expected) > 96:
        raise ValueError("reading_pair_without_body")
    for p in points:
        row = refs[p.target]
        if (
            p.target == heading
            or p.continuation
            or heading not in p.labels
            or row.ordinal <= seen
            or row.section != expected
            or any(
                refs[k].section != expected or not refs[heading].ordinal <= refs[k].ordinal <= row.ordinal
                for k in p.labels
            )
        ):
            raise ValueError("reading_pair_wrong_heading")
        seen = row.ordinal
    return points


def is_comparison(b: Reading) -> bool:
    return (
        b.focus.target == "passage"
        and b.focus.purpose == "compare"
        and len(b.documents) == 2
        and all(d.chapters for d in b.documents)
    )


def paired_sections(b: Reading, excerpts: tuple[Excerpt, ...]) -> tuple[ComparedSection, ...]:
    """Recompute the visible structure and any arithmetic from bound originals."""
    if not is_comparison(b):
        return ()
    left, right = b.documents
    texts = {e.label: e.text for e in excerpts}
    refs = {r.label: r for r in b.references}
    if (
        len(left.chapters) > _MAX_SECTIONS
        or len(left.chapters) != len(right.chapters)
        or b.focus.terms
        or b.focus.refinements
        or b.focus.category
        or b.focus.aspects
        or any(
            d.source.kind != "UNCLASSIFIED"
            or d.grid
            or d.source.identity
            or any(p.chapter is None for p in d.points)
            for d in b.documents
        )
    ):
        raise ValueError("reading_pair_wrong_scope")
    seen = set()
    expected: list[tuple[str, tuple[str, ...]]] = []
    pairs = []
    for a, z in zip(left.chapters, right.chapters, strict=True):
        name = texts[a.label].strip()
        if name in seen or name != texts[z.label].strip() or a.parent or z.parent:
            raise ValueError("reading_pair_ambiguous")
        seen.add(name)
        x = _side(left, a.label, texts, refs)
        y = _side(right, z.label, texts, refs)
        if (len(x), len(y)) != (a.body_blocks, z.body_blocks):
            raise ValueError("reading_pair_incomplete")
        same = tuple(texts[p.target] for p in x) == tuple(texts[p.target] for p in y)
        for key, rows in ((a.label, x), (z.label, y)):
            expected.extend((p.target, tuple(dict.fromkeys((key, *p.labels)))) for p in rows)
        pairs.append(
            ComparedSection(
                headings=(a.label, z.label),
                same_wording=same,
                calculation=None if same else chapter_calculation(name, x, y, texts),
            )
        )
    if b.claims and (
        len(b.claims) != len(expected)
        or any(
            claim.quotes != (t,) or claim.labels != labels
            for claim, (t, labels) in zip(b.claims, expected, strict=True)
        )
    ):
        raise ValueError("reading_pair_reference_mismatch")
    return tuple(pairs)
