"""Reopen a small Word grid together with explicitly separate neighbours.

Only the immutable document determines membership. Ranking can change the
shortlist, never the evidence bound to a reader's choice. No inferred units,
headers, equivalences or claims, even for adjacent paragraphs.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from xml.etree.ElementTree import Element

from fastapi import HTTPException
from sqlalchemy.orm import Session

from citeweave.office_parsing import W

from .contract import Reading
from .research_contract import (
    EvidenceGroup,
    NativeCell,
    ResearchMaterial,
    RowHint,
    SourceTable,
    SourceTables,
    TableChoice,
    TableMatch,
)
from .research_evidence import MAX_CELLS, selection_hash
from .research_sections import BODY, CHAR_LIMIT, HAN, RESULT_LIMIT, originals, readable_rows, runs
from .sources import Document, require
from .study_tables import Table, parse
from .table_discussion import directory
from .table_discussion import discussion as linked_paragraphs

_W = "{" + W + "}"
# Alphanumeric IDs may start with digits. Do not make "4A" evidence for "4".
_WORD = re.compile(r"[a-z0-9]+(?:\.\d+)?|[\u3400-\u9fff]+|[^\W\d_]+")


@dataclass(frozen=True, slots=True)
class Frame:
    grid: Table
    before: tuple[int, ...]
    inside: tuple[int, ...]
    after: tuple[int, ...]
    list_items: tuple[int, ...] = ()

    @property
    def positions(self):
        return self.before + self.inside + self.after


@dataclass(frozen=True, slots=True)
class TableIndex:
    total: int
    frames: tuple[Frame, ...]
    guides: tuple[Table, ...] | None = None

    @property
    def charge(self) -> int:
        # Indexes refer back to verified units, no retained XML or token sets.
        linked = sum(1024 + 512 * t.width * len(t.rows) for t in self.guides or ())
        return (
            512
            + linked
            + sum(1024 + 512 * f.grid.width * len(f.grid.rows) + 128 * len(f.positions) for f in self.frames)
        )


def _empty(element: Element) -> bool:
    return (
        element.tag == _W + "p"
        and all(child.tag == _W + "pPr" for child in element)
        and not any(
            n.tag in {_W + k for k in ("sectPr", "numPr", "pageBreakBefore", "pPrChange")}
            for n in element.iter()
        )
    )


def _inside(table: Table) -> tuple[int, ...]:
    return tuple(sorted({p for row in table.rows for c in row for p in c.blocks}))


def _fits(doc: Document, points: tuple[int, ...]) -> bool:
    return len(points) <= MAX_CELLS and sum(len(doc.units[p].text) for p in points) <= CHAR_LIMIT


def build_index(body: Element, locators: dict, doc: Document, *, discussion: bool = False) -> TableIndex:
    """Use physical paragraph paths AND contiguous canonical offsets.

    A blank formatting paragraph may separate the grid and prose. Do not
    look through a figure, tracked edit, structural break or skipped block.
    """
    grids = {t.number: t for t in parse(body, locators, doc) if t.width * len(t.rows) <= MAX_CELLS}
    bounds: dict[str, list[int]] = {}
    for u in doc.units:
        if u.table and (info := locators.get(u.block_id)):
            native = info["native_locator"]
            if native.get("role") in ("BODY", None) and (path := native.get("table_path")):
                bounds.setdefault(path, []).append(u.pos)
    rows = readable_rows(doc)
    prior = {p.at[-1]: p for p in rows if not p.heading}
    next_run = {r.positions[0]: r for r in runs(doc, rows) if not r.rows[0].heading}

    def beside(i, step, number, pos):
        j = i + step
        while 0 <= j < len(body) and _empty(body[j]):
            j += step
            number += step
        if not (0 <= j < len(body) and body[j].tag == _W + "p"):
            return ()
        if step < 0:
            paragraph = prior.get(pos)
            if not paragraph or body[j].find(".//" + _W + "sectPr") is not None:
                return ()
            candidates = (paragraph,)
        else:
            part = next_run.get(pos)
            if not part:
                return ()
            candidates = part.rows
        positions: list[int] = []
        for offset, row in enumerate(candidates):
            index = j + offset
            head = doc.units[row.start]
            m = BODY.fullmatch(head.block_id)
            if (
                index >= len(body)
                or body[index].tag != _W + "p"
                or not m
                or int(m[1]) != number + offset
                or any(doc.units[k].boundary for k in row.at)
            ):
                break
            positions.extend(row.at)
            if body[index].find(".//" + _W + "sectPr") is not None:
                break
        return tuple(positions)

    group: list[Frame] = []
    count = n = 0
    for i, element in enumerate(body):
        if element.tag == _W + "p":
            n += 1
        if element.tag != _W + "tbl":
            continue
        count += 1
        table = grids.get(count)
        physical = bounds.get(f"/document/body/tbl[{count}]")
        if not table or not physical:
            continue
        inside = _inside(table)
        if not inside or not _fits(doc, inside):
            continue
        before = table.leading or beside(i, -1, n, physical[0] - 1)
        after = beside(i, 1, n + 1, physical[-1] + 1)
        if not _fits(doc, before + inside):
            before = ()
        if not _fits(doc, before + inside + after):
            after = ()
        # Keep each list paragraph separate and flag that numbering is
        # outside the citable text. Never infer a role from the list level.
        items = tuple(k for k in before + after if doc.units[k].numbering)
        group.append(Frame(table, before, inside, after, items))
    if not discussion:
        return TableIndex(count, tuple(group))

    # Preserve every strict frame, its ranking and its historical digest.
    # In a separately selected layout we also allow the existing reader's
    # verified Word text-wrapping breaks. Do not expose more table numbers.
    upgraded = {}
    if any(c.held for f in group for row in f.grid.rows for c in row):
        upgraded = {t.number: t for t in parse(body, locators, doc, line_breaks=True) if t.number in grids}
    guides = []
    for frame in group:
        grid = upgraded.get(frame.grid.number, frame.grid)
        if _fits(doc, grid.leading + _inside(grid)):
            guides.append(grid)
    return TableIndex(count, tuple(group), tuple(guides))


def words(text: str) -> frozenset[str]:
    tokens: set[str] = set()
    for m in _WORD.finditer(unicodedata.normalize("NFKC", text).casefold()):
        word = m[0]
        if HAN.fullmatch(word):
            tokens.update(word[i : i + 2] for i in range(len(word) - 1))
        elif (len(word) > 1 or word.isdecimal()) and len(word) <= 80:
            tokens.add(word)
    return frozenset(tokens)


def _index(reading: Reading, doc: Document) -> TableIndex:
    require(
        reading.request.version_ids == reading.effective_ids == (doc.source.version_id,),
        "research_scope_changed",
    )
    if doc.table_index is None:
        raise HTTPException(409, "research_table_source_required")
    return doc.table_index


def layout(frame: Frame) -> SourceTable:
    grid = frame.grid

    def labels(positions):
        return tuple(f"T{p}" for p in positions)

    def origins(row, line):
        for col, c in enumerate(line, 1):
            if (row, col) != (c.row, c.col):
                continue
            height = 1
            while row + height <= len(grid.rows) and grid.rows[row + height - 1][col - 1] == c:
                height += 1
            yield NativeCell(
                column=col,
                colspan=c.span,
                rowspan=height,
                held=c.held,
                labels=labels(c.blocks),
            )

    return SourceTable(
        number=grid.number,
        width=grid.width,
        caption=bool(grid.leading and frame.before),
        list_items=labels(frame.list_items),
        before=labels(frame.before),
        after=labels(frame.after),
        rows=tuple(tuple(origins(i, row)) for i, row in enumerate(grid.rows, 1)),
    )


def _material(
    db: Session, reading: Reading, doc: Document, frame: Frame, *, guided: bool = False
) -> ResearchMaterial:
    version = doc.source.version_id
    grid = layout(frame)
    points = frame.positions
    mode = "table-v1"
    if guided:
        annotation, extra = linked_paragraphs(
            doc, frame.grid, MAX_CELLS - len(points), sum(len(doc.units[p].text) for p in points)
        )
        grid = grid.model_copy(update={"discussion": annotation})
        points += extra
        mode = "table-discussion-v1"
    require(_fits(doc, points) and len(set(points)) == len(points), "research_selection_changed")
    quotes = originals(db, doc, points, "T")
    group = EvidenceGroup(
        key=f"{mode}-{version}-{grid.number}",
        title=f"文内第 {grid.number} 张表 · {len(grid.rows)} 行 × {grid.width} 列",
        role="source_table",
        source=doc.source,
        labels=tuple(item.ref.label for item in quotes),
        source_table=grid,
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


def restore_table(db: Session, reading: Reading, doc: Document, choice: TableChoice) -> ResearchMaterial:
    require(choice.version_id == doc.source.version_id, "research_scope_changed")
    index = _index(reading, doc)
    if choice.layout == "discussion-v1":
        for grid in index.guides or ():
            if grid.number == choice.number:
                # The reader specifically chose the caption and its literal
                # mentions. Nearby prose is available in context-v1 only.
                return _material(db, reading, doc, Frame(grid, grid.leading, _inside(grid), ()), guided=True)
        raise HTTPException(409, "research_selection_changed")
    for frame in index.frames:
        if frame.grid.number == choice.number:
            return _material(db, reading, doc, frame)
    raise HTTPException(409, "research_selection_changed")


def _row_keys(doc: Document, grid: Table):
    """Yield literal first-column coordinates in the same unmerged grid.

    Only the directory is searched. Do not assign a semantic role to a
    column, or let a visible fragment of a split/unsupported cell match.
    """
    if len(grid.rows) < 2 or grid.width < 2:
        return
    if any(
        (cell.row, cell.col, cell.span) != (i, j, 1)
        for i, line in enumerate(grid.rows, 1)
        for j, cell in enumerate(line, 1)
    ):
        return

    def key(i: int):
        cell = grid.rows[i][0]
        if not cell.held and len(cell.blocks) == 1:
            unit = doc.units[cell.blocks[0]]
            if unit.text.strip() and not unit.notation and not unit.numbering:
                return unit.text
        return None

    top = key(0)
    if top:
        for i in range(1, len(grid.rows)):
            if name := key(i):
                yield (top, name), f"T{grid.rows[i][0].blocks[0]}"


def _row_hints(
    doc: Document, index: TableIndex, shown: tuple[Table, ...], listed: set[int]
) -> tuple[RowHint, ...]:
    """Directory addresses only. No new evidence in the matched list."""
    budget = RESULT_LIMIT - len(shown)
    if budget <= 0:
        return ()
    sources: dict[tuple[str, str], list[str]] = {}
    for grid in shown:
        for pair, label in _row_keys(doc, grid):
            sources.setdefault(pair, []).append(label)
    if not sources:
        return ()
    others = listed.difference(t.number for t in shown)
    hints = []
    for table in index.guides or ():
        if table.number not in others:
            continue
        labels = dict.fromkeys(label for pair, _ in _row_keys(doc, table) for label in sources.get(pair, ()))
        if labels:
            hints.append(RowHint(number=table.number, anchors=tuple(labels)))
            if len(hints) == budget:
                break
    return tuple(hints)


def find_tables(db: Session, reading: Reading, doc: Document, *, rows: bool = False) -> SourceTables:
    index = _index(reading, doc)
    question = reading.request.question
    need = words(question)

    def matches(positions):
        def display(p):
            u = doc.units[p]
            return "".join(t.value for t in u.notation) if u.notation else u.text

        return need & words(" ".join(display(p) for p in positions))

    pool = []
    for frame in index.frames:
        inside = matches(frame.inside)
        above = matches(frame.before)
        if inside or above:
            pool.append((frame, inside, above))
    # Prefer terms corroborated at both boundaries, then distinct query
    # terms. Ties keep physical order. Never rank by text after the table.
    pool.sort(key=lambda x: (-len(x[1] & x[2]), -len(x[1] | x[2])))
    catalogue = directory(doc, index.guides) if index.guides is not None else None
    hints = None
    if rows and catalogue is not None:
        shown = tuple(f.grid for f, _, _ in pool[:RESULT_LIMIT])
        hints = _row_hints(doc, index, shown, {entry.number for entry in catalogue.entries})
    return SourceTables(
        version=doc.source,
        question=question,
        total=index.total,
        available=len(index.frames),
        directory=catalogue,
        row_hints=hints,
        matched=len(pool),
        candidates=tuple(
            TableMatch(
                choice=TableChoice(
                    version_id=doc.source.version_id, number=f.grid.number, layout="context-v1"
                ),
                material=_material(db, reading, doc, f),
                in_cells=tuple(sorted(cells)),
                above=tuple(sorted(lead)),
            )
            for f, cells, lead in pool[:RESULT_LIMIT]
        ),
    )
