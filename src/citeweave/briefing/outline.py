"""Map an authored document in one pass. Size is for navigation, not importance."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from .sources import Document, Unit


@dataclass(frozen=True, slots=True)
class Area:
    heading: Unit
    end: int
    body: int
    unique: bool
    parent: int | None

    def contains(self, pos: int) -> bool:
        return self.heading.pos < pos < self.end


def authored(doc: Document) -> tuple[Area, ...]:
    stack: list[tuple[Unit, int, int | None]] = []
    sections: list[tuple[Unit, int, int, int | None]] = []
    labels: Counter[str] = Counter()
    size = 0

    def end(at: int):
        u, before, parent = stack.pop()
        if size > before:
            sections.append((u, at, size - before, parent))

    for u in doc.units:
        if not u.level:
            if u.eligible and u.text.strip() and not u.table:
                size += 1
            continue
        while stack and stack[-1][0].level >= u.level:
            end(u.pos)
        if u.eligible and u.text.strip() and not u.table:
            labels[u.text.strip().casefold()] += 1
            stack.append((u, size, stack[-1][0].pos if stack else None))
    while stack:
        end(len(doc.units))
    return tuple(
        Area(u, after, n, labels[u.text.strip().casefold()] == 1, parent)
        for u, after, n, parent in sorted(sections, key=lambda it: it[0].pos)
    )


def chapters(doc: Document, limit: int = 4) -> tuple[Area, ...]:
    """Keep the biggest non-overlapping authored sections. If one dominates,
    show its immediate subsections too. Never add nested sizes to parents.
    """
    groups: dict[int | None, list[Area]] = defaultdict(list)
    for s in authored(doc):
        groups[s.parent].append(s)
    roots = groups[None]
    while len(roots) == 1 and groups[roots[0].heading.pos]:
        roots = groups[roots[0].heading.pos]
    if len(roots) < 2:
        return ()
    roots.sort(key=lambda s: (-s.body, s.heading.pos))
    top = roots[:limit]
    largest = roots[0]
    children = groups[largest.heading.pos]
    if largest.body * 2 > sum(s.body for s in roots) and len(children) >= 2:
        top += sorted(children, key=lambda s: (-s.body, s.heading.pos))[: min(limit, 3)]
    return tuple(top)


def belongs(areas: tuple[Area, ...], pos: int) -> Area | None:
    return next((s for s in reversed(areas) if s.contains(pos)), None)
