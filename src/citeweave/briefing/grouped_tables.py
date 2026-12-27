"""An optional read of two-tier Word headers on top of a verified body.

Columns of a merged heading are never promoted to ordinary data cells. The
table representation contains *only* the existing, authorized block numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree.ElementTree import Element

from citeweave.office_parsing import W

from .sources import Document

_W = "{" + W + "}"
_SAFE = frozenset(
    _W + x
    for x in (
        "tbl",
        "tblPr",
        "tblGrid",
        "gridCol",
        "tr",
        "tc",
        "tcPr",
        "gridSpan",
        "vMerge",
        "p",
        "pPr",
        "pStyle",
        "r",
        "t",
        "rPr",
        "b",
        "i",
        "tblW",
        "tcW",
        "jc",
        "spacing",
        "sz",
        "rFonts",
        "szCs",
        "lang",
        "vAlign",
        "ind",
        "u",
        "bCs",
    )
)


@dataclass(frozen=True, slots=True)
class HeaderTable:
    caption: int
    key: int
    # (family heading, field heading), one pair per data column.
    columns: tuple[tuple[int, int], ...]
    # Native row-key and value positions. None preserves an empty or merged value.
    rows: tuple[tuple[int | None, ...], ...]


def _matrix(table: Element, frame: str, index: dict, doc: Document, caption: int) -> HeaderTable | None:
    grids = table.findall(_W + "tblGrid")
    rows = table.findall(_W + "tr")
    if len(grids) != 1 or not 4 <= len(rows) <= 512:
        return None
    width = len(grids[0].findall(_W + "gridCol"))
    if not 3 <= width <= 64 or table.find(".//" + _W + "gridSpan") is None:
        return None
    if any(n.tag not in _SAFE or n.tag == _W + "tbl" and n is not table for n in table.iter()):
        return None
    if any(s.get(_W + "val") not in ("Normal", "正文") for s in table.iter(_W + "pStyle")):
        return None
    data = []
    previous = caption
    for i, row in enumerate(rows):
        line = []
        for physical, c in enumerate(row.findall(_W + "tc"), 1):
            p = c.findall(_W + "p")
            properties = c.findall(_W + "tcPr")
            if len(p) != 1 or len(properties) > 1:
                return None
            spans = c.findall(_W + "tcPr/" + _W + "gridSpan")
            merges = c.findall(_W + "tcPr/" + _W + "vMerge")
            if len(spans) > 1 or len(merges) > 1:
                return None
            span = spans[0].get(_W + "val", "") if spans else "1"
            merge = merges[0].get(_W + "val", "continue") if merges else None
            if not span.isascii() or not span.isdigit() or len(span) > 3 or not 1 <= int(span) <= width:
                return None
            size = int(span)
            if i and size != 1 or i == 0 and not line and size != 1 or len(line) + size > width:
                return None
            raw = "".join(n.text or "" for n in p[0].iter(_W + "t")).strip()
            if not line:
                if merge != ("restart" if i == 0 else "continue" if i == 1 else None):
                    return None
                if bool(raw) == (i == 1):
                    return None
            elif i < 2 and (merge or not raw):
                return None
            path = f"{frame}/tr[{i + 1}]/tc[{physical}]/p[1]"
            entry = index.get(path)
            if raw:
                if not entry:
                    return None
                pos, loc = entry
                u = doc.units[pos]
                if (
                    pos != previous + 1
                    or not u.table
                    or not u.eligible
                    or u.text.strip() != raw
                    or (
                        loc.get("row_index"),
                        loc.get("column_index"),
                        loc.get("grid_span"),
                        loc.get("vertical_merge"),
                    )
                    != (i, len(line), size, merge)
                ):
                    return None
                previous = pos
            else:
                if entry:
                    return None
                pos = None
            line.extend([pos if not merge or i == 0 else None] * size)
        if len(line) != width:
            return None
        data.append(tuple(line))
    columns = tuple(zip(data[0][1:], data[1][1:], strict=True))
    return HeaderTable(caption, data[0][0], columns, tuple(data[2:]))


def header_tables(body: Element, locators: dict, doc: Document) -> tuple[HeaderTable, ...]:
    """No search through display addresses. A missing cell or hidden row invalidates the layout."""
    index = {}
    for unit in doc.units:
        hint = locators.get(unit.block_id)
        if not hint:
            return ()
        loc = hint["native_locator"]
        path = loc["path"]
        if loc.get("role") not in ("BODY", None):
            continue
        index[path] = (unit.pos, loc) if path not in index else None
    results = []
    paragraph = frame = 0
    prior = None
    for child in body:
        if child.tag == _W + "p":
            paragraph += 1
            prior = index.get(f"/document/body/p[{paragraph}]")
            continue
        if child.tag == _W + "tbl":
            frame += 1
            if prior:
                pos, loc = prior
                if doc.units[pos].eligible and not loc.get("segmented"):
                    item = _matrix(child, f"/document/body/tbl[{frame}]", index, doc, pos)
                    if item:
                        results.append(item)
        prior = None
    return tuple(results)
