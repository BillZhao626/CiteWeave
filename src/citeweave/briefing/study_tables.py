"""Map a verified Word layout to its existing paragraph positions.

No fill-down heuristic. A continuation shares the origin of an exact
vMerge rectangle or the layout is ineligible. Formatting that could alter
meaning prevents reading the affected value, not its well-formed neighbours.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree.ElementTree import Element

from citeweave.office_parsing import W

from .sources import Document
from .study_contract import StudyFrame

_W = "{" + W + "}"
# Unsupported row layout can change every subsequent address. Unknown inline
# content instead invalidates just that cell. In particular a symbol, strike,
# exponent or field must never collapse into an apparently ordinary number.
_LAYOUT = frozenset(
    _W + s
    for s in (
        "gridBefore",
        "gridAfter",
        "hMerge",
        "tblPrChange",
        "tblGridChange",
        "tcPrChange",
        "cellIns",
        "cellDel",
        "cellMerge",
        "trPrChange",
        "hidden",
        "ins",
        "del",
        "moveFrom",
        "moveTo",
        "bidiVisual",
    )
)
_TEXT = frozenset(
    _W + s
    for s in (
        "p",
        "pPr",
        "pStyle",
        "r",
        "rPr",
        "t",
        "rFonts",
        "sz",
        "szCs",
        "lang",
        "b",
        "bCs",
        "i",
        "iCs",
        "u",
        "noProof",
        "spacing",
        "ind",
        "jc",
        "color",
        "kern",
        "tabs",
        "widowControl",
        "snapToGrid",
        "overflowPunct",
        "lastRenderedPageBreak",
        "shd",
    )
)
_MAX_SLOTS = 2048
_MAX_LENGTH = 640


@dataclass(frozen=True, slots=True)
class Cell:
    row: int
    col: int
    span: int
    blocks: tuple[int, ...]
    held: bool = False


@dataclass(frozen=True, slots=True)
class Table:
    number: int
    rows: tuple[tuple[Cell, ...], ...]
    leading: tuple[int, ...] = ()

    @property
    def width(self) -> int:
        return len(self.rows[0])

    def preview(self, doc: Document) -> StudyFrame:
        def text(cell: Cell) -> str:
            if cell.held:
                return "需核原件"
            return " / ".join(doc.units[p].text.strip() for p in cell.blocks)[:100]

        return StudyFrame(
            version_id=doc.source.version_id,
            table=self.number,
            height=len(self.rows),
            above=tuple(doc.units[p].text for p in self.leading),
            width=self.width,
            preview=tuple(tuple(text(cell) for cell in row) for row in self.rows),
            held=len({cell for row in self.rows for cell in row if cell.held}),
        )


_BREAK = frozenset((_W + "br", _W + "cr"))


def _line_breaks(p: Element) -> set[Element]:
    # Only ordinary text wrapping in a run. Never flatten a page or column
    # boundary, nested object, extended attribute or layout instruction.
    return {
        x
        for run in p.findall(_W + "r")
        for x in run
        if x.tag in _BREAK
        and not len(x)
        and not x.text
        and (not x.attrib or (x.tag == _W + "br" and x.attrib == {_W + "type": "textWrapping"}))
    }


def _plain(p: Element, *, caption: bool = False, line_breaks: bool = False) -> bool:
    accepted = _line_breaks(p) if line_breaks else set()
    for node in p.iter():
        if node.tag == _W + "tab" and _W + "val" in node.attrib:
            # A paragraph layout tab stop is not an inline tab character.
            continue
        if caption and node.tag == _W + "adjustRightInd":
            continue
        if node.tag not in _TEXT and node not in accepted:
            return False
    return not any(r.find(_W + "tab") is not None for r in p.iter(_W + "r"))


def _read(
    c: Element,
    prefix: str,
    i: int,
    j: int,
    span: int,
    merge: str | None,
    index: dict,
    doc: Document,
    *,
    line_breaks: bool = False,
) -> Cell:
    blocked = Cell(i, j, span, (), True)
    paragraphs = c.findall(_W + "p")
    if any(k.tag not in {_W + "p", _W + "tcPr"} for k in c) or not 1 <= len(paragraphs) <= 8:
        return blocked
    blocks = []
    length = 0
    for n, p in enumerate(paragraphs, 1):
        if not _plain(p, line_breaks=line_breaks):
            return blocked
        # Use the same separator as the office parser, never glue digits.
        text = "".join(
            "\n" if part.tag in _BREAK else part.text or ""
            for part in p.iter()
            if part.tag == _W + "t" or part.tag in _BREAK
        ).strip()
        path = f"{prefix}/p[{n}]"
        if not text and path not in index:
            continue
        if not text or not (item := index.get(path)):
            return blocked
        pos, loc = item
        u = doc.units[pos]
        length += len(u.text)
        if (
            not u.table
            or not u.eligible
            or u.boundary
            or u.text.strip() != text
            or length > _MAX_LENGTH
            or loc.get("table_path") != prefix.split("/tr[", 1)[0]
            or (
                loc.get("row_index"),
                loc.get("column_index"),
                loc.get("grid_span"),
                loc.get("vertical_merge"),
            )
            != (i - 1, j - 1, span, merge)
        ):
            return blocked
        blocks.append(pos)
    return Cell(i, j, span, tuple(blocks))


def _table(t: Element, number: int, index: dict, doc: Document, *, line_breaks: bool = False) -> Table | None:
    grids = t.findall(_W + "tblGrid")
    rows = t.findall(_W + "tr")
    if len(grids) != 1 or not 2 <= len(rows) <= 128:
        return None
    width = len(grids[0].findall(_W + "gridCol"))
    if not 2 <= width <= 64 or width * len(rows) > _MAX_SLOTS:
        return None
    if any(child.tag not in {_W + "tblPr", _W + "tblGrid", _W + "tr"} for child in t):
        return None
    if any(n.tag in _LAYOUT or (n is not t and n.tag == _W + "tbl") for n in t.iter()):
        return None
    matrix = []
    previous: dict[tuple[int, int], Cell] = {}
    for i, row in enumerate(rows, 1):
        if any(child.tag not in {_W + "trPr", _W + "tc", _W + "tblPrEx"} for child in row):
            return None
        current: dict[tuple[int, int], Cell] = {}
        line: list[Cell] = []
        for n, c in enumerate(row.findall(_W + "tc"), 1):
            spans = c.findall(_W + "tcPr/" + _W + "gridSpan")
            merges = c.findall(_W + "tcPr/" + _W + "vMerge")
            if len(c.findall(_W + "tcPr")) > 1 or len(spans) > 1 or len(merges) > 1:
                return None
            size = spans[0].get(_W + "val", "") if spans else "1"
            merge = merges[0].get(_W + "val", "continue") if merges else None
            if (
                not size.isascii()
                or not size.isdigit()
                or len(size) > 3
                or not 1 <= int(size) <= width - len(line)
                or merge not in (None, "restart", "continue")
            ):
                return None
            span = int(size)
            j = len(line) + 1
            prefix = f"/document/body/tbl[{number}]/tr[{i}]/tc[{n}]"
            cell = _read(c, prefix, i, j, span, merge, index, doc, line_breaks=line_breaks)
            if merge == "continue":
                if cell.held or cell.blocks or (j, span) not in previous:
                    return None
                cell = previous[j, span]
            if merge:
                current[j, span] = cell
            line.extend([cell] * span)
        if len(line) != width:
            return None
        matrix.append(tuple(line))
        previous = current
    if not any(c.blocks for row in matrix for c in row):
        return None
    return Table(number, tuple(matrix))


# A nearby paragraph has no implicit relation to a measurement. Recognise
# only an explicit table number and preserve the exact separate text blocks.
# Do not evaluate field codes, guess labels from position, or scan past gaps.
_LABEL = (
    r"(?:[Tt][Aa][Bb][Ll][Ee]|[Tt][Aa][Bb][.]|表)\s*(?:[A-Za-z]?[0-9]{1,5}(?:[.-][0-9]{1,5})*|[IVXLCDM]{1,8})"
)
_END = r"[.：:．]?"
_SUBTITLE = r"(?:[.:：．]\s*|[ \t]+[–—-][ \t]+)\S.+"
_NUMBERED = re.compile(_LABEL + _END)
_INLINE = re.compile(_LABEL + _SUBTITLE)


def caption_label(line: str) -> str | None:
    """Extract a printed label from an already verified Word table lead."""
    match = re.match(_LABEL, line)
    if match:
        # Consume the entire label first. Backtracking through a failed
        # suffix could link "Table 3.1a" to "Table 3".
        tail = line[match.end() :]
        if re.fullmatch(_END, tail) or (not re.match(r"[.．]\d", tail) and re.fullmatch(_SUBTITLE, tail)):
            return match[0]
    return None


def _leading(lines: list[tuple[int, str]], first: int) -> tuple[int, ...]:
    if not lines or lines[-1][0] != first - 1:
        return ()
    pos, text = lines[-1]
    if _INLINE.fullmatch(text):
        return (pos,)
    if (
        len(lines) >= 2
        and lines[-2][0] == pos - 1
        and _NUMBERED.fullmatch(lines[-2][1])
        and not _NUMBERED.fullmatch(text)
    ):
        return (pos - 1, pos)
    return ()


def _position(p: Element, n: int, paragraphs: dict, doc: Document) -> tuple[int, str] | None:
    item = paragraphs.get(f"/document/body/p[{n}]")
    if not item or not _plain(p, caption=True):
        return None
    pos, loc = item
    u = doc.units[pos]
    if (
        not u.eligible
        or u.table
        or u.boundary
        or u.level
        or u.numbering
        or loc.get("segmented")
        or loc.get("math_count")
    ):
        return None
    text = u.text.strip()
    raw = "".join(k.text or "" for k in p.iter(_W + "t")).strip()
    if not text or text != raw or len(u.text) > _MAX_LENGTH:
        return None
    return pos, text


def parse(body: Element, locators: dict, doc: Document, *, line_breaks: bool = False) -> tuple[Table, ...]:
    index = {}
    paragraphs = {}
    # Use physical table membership for adjacency. The first paragraph may
    # contain a line break or a symbol, so a usable value can come later.
    starts: dict[str, int] = {}
    for u in doc.units:
        if u.block_id not in locators:
            if u.table:
                return ()
            continue
        loc = locators[u.block_id]["native_locator"]
        if loc.get("role") not in ("BODY", None):
            continue
        path = loc["path"]
        if u.table and (table := loc.get("table_path")) and path.startswith(table + "/tr["):
            starts.setdefault(table, u.pos)
        dest = index if u.table else paragraphs
        dest[path] = (u.pos, loc) if path not in dest else None
    tables = []
    recent: list[tuple[int, str]] = []
    paragraph = number = 0
    for element in body:
        if element.tag == _W + "p":
            paragraph += 1
            item = _position(element, paragraph, paragraphs, doc)
            recent = [*recent[-1:], item] if item else []
            continue
        if element.tag == _W + "tbl":
            number += 1
            if t := _table(element, number, index, doc, line_breaks=line_breaks):
                first = starts.get(f"/document/body/tbl[{number}]", -1)
                tables.append(Table(t.number, t.rows, _leading(recent, first)))
        recent = []
    return tuple(tables)
