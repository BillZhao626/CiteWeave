"""Literal lookup over a selected physical table, separate from paragraph ranking."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException

from .compose import BriefPlan
from .contract import (
    CellAddress,
    NearbyBlock,
    ReadGrid,
    Reading,
    ReadingFocus,
    ReadRequest,
    ReadWindow,
    Reference,
    SourceBrief,
)
from .focus import returning, table_query
from .sources import Document, Unit, require

# Limit the displayed crop, not source discovery. Never truncate a named set.
_VIEW_ROWS = 20
_VIEW_COLUMNS = 10


def _normal(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


@dataclass(frozen=True)
class Frame:
    key: str
    head: dict[int, Unit]
    rows: dict[int, dict[int, Unit]]
    name: str

    @property
    def first(self) -> int:
        return next(iter(self.head))


def frames(doc: Document) -> tuple[Frame, ...]:
    """Conservative header inference. Never slide a sparse value into a neighboring column."""
    slots: dict[str, dict[int, dict[int, Unit]]] = defaultdict(dict)
    ambiguous = set()
    for unit in doc.units:
        a = unit.cell
        if not a or not unit.eligible or not unit.text.strip():
            continue
        row = slots[a.frame].setdefault(a.row, {})
        if a.column in row:
            ambiguous.add(a.frame)
        row[a.column] = unit
    output = []
    for key, group in slots.items():
        if key in ambiguous or len(group) < 2:
            continue
        ids = sorted(group)
        # A one-cell title above a Word/Excel table is not a column heading.
        if len(group[ids[0]]) == 1 and len(ids) > 2:
            ids = ids[1:]
        head = dict(sorted(group[ids[0]].items()))
        labels = {_normal(v.text) for v in head.values()}
        if (
            len(head) < 2
            or len(labels) != len(head)
            or not all(len(x) <= 120 and any(c.isalpha() for c in x) for x in labels)
        ):
            continue
        first = next(iter(head))
        rows = {i: group[i] for i in ids[1:]}
        if any(first not in row or not row.keys() <= head.keys() for row in rows.values()):
            continue
        names = {_normal(row[first].text) for row in rows.values()}
        if len(names) != len(rows) or names & labels or any(len(x) > 160 for x in names):
            continue
        output.append(
            Frame(
                key,
                head,
                rows,
                head[first].location.rsplit(" · ", 1)[0]
                if doc.source.format == "XLSX"
                else head[first].location.split(" · ", 1)[0],
            )
        )
    return tuple(output)


def _physical(refs: dict[str, Reference], label: str) -> CellAddress:
    addr = refs[label].cell
    if addr is None:
        raise ValueError("reading_grid_not_a_cell")
    return addr


def check_grid(doc: Document, grid: ReadGrid, refs: tuple[Reference, ...]) -> Frame:
    """Bind header and row roles to the same authorized table on reopen, not just the JSON."""
    by = {r.label: r for r in refs}
    grid.verify(by)
    frame_key = _physical(by, grid.headers[0]).frame
    frame = next((f for f in frames(doc) if f.key == frame_key), None)
    if frame is None:
        raise ValueError("reading_table_changed")
    columns = tuple(_physical(by, h).column for h in grid.headers)
    require(
        columns[0] == frame.first
        and grid.available_columns == len(frame.head)
        and grid.available_rows == len(frame.rows),
        "reading_grid_header_mismatch",
    )

    def same(label: str | None, unit: Unit | None):
        if label is None or unit is None:
            return label is None and unit is None
        r = by[label]
        return (
            r.version_id == doc.source.version_id
            and unit.cell == r.cell
            and unit.pos == r.ordinal
            and unit.block_id == r.block_id
            and unit.location == r.location
            and unit.eligible
        )

    for label, c in zip(grid.headers, columns, strict=True):
        require(same(label, frame.head.get(c)), "reading_grid_header_mismatch")
    for row in grid.rows:
        assert row[0] is not None  # structural contract checked above
        actual = frame.rows[_physical(by, row[0]).row]
        for field, c in zip(row, columns, strict=True):
            require(same(field, actual.get(c)), "reading_grid_value_mismatch")

    return frame


def grid_window(
    doc: Document, grid: ReadGrid, refs: tuple[Reference, ...], ref: Reference, center: int | None
) -> ReadWindow:
    """Keep the authored headings and key column visible when paging through source rows."""
    frame = check_grid(doc, grid, refs)
    if ref not in refs or not ref.cell or ref.label not in grid.labels():
        raise ValueError("reading_grid_not_a_cell")
    return _frame_window(doc, frame, ref, center)


def located_cells(doc: Document, ref: Reference, center: int | None) -> ReadWindow | None:
    """An ad-hoc lookup can land outside the answer's original crop."""
    a = ref.cell
    if not a or ref.version_id != doc.source.version_id:
        return None
    frame = next((f for f in frames(doc) if f.key == a.frame), None)
    if not frame:
        return None
    # A worksheet title, orphan or unparsable header is still readable
    # as an individual cell but cannot authorize column assignments.
    row = frame.rows.get(a.row, frame.head)
    current = row.get(a.column)
    if not current or current.pos != ref.ordinal or current.cell != a or current.block_id != ref.block_id:
        return None
    return _frame_window(doc, frame, ref, center)


def _frame_window(doc: Document, frame: Frame, ref: Reference, center: int | None) -> ReadWindow:
    if not ref.cell or ref.cell.frame != frame.key:
        raise ValueError("reading_grid_not_a_cell")
    ids = list(frame.rows)
    row = ref.cell.row
    if center is not None:
        if not 0 <= center < len(doc.units):
            raise HTTPException(422, "invalid_reading_position")
        cell = doc.units[center].cell
        if not cell or cell.frame != frame.key or cell.row not in frame.rows:
            raise HTTPException(422, "invalid_reading_position")
        row = cell.row
    # Page by actual rows, not neighboring block offsets. Each page has
    # at most six rows including headings, and at most eight columns.
    start = ids.index(row) // 5 * 5 if row in frame.rows else 0
    columns = tuple(frame.head)
    at = columns.index(ref.cell.column)
    lo = min(max(0, at - 3), max(0, len(columns) - 7))
    keep = tuple(dict.fromkeys((frame.first, *columns[lo : lo + 7])))
    selected = [frame.head, *(frame.rows[k] for k in ids[start : start + 5])]
    blocks = tuple(
        NearbyBlock(
            ordinal=u.pos,
            location=u.location,
            text=u.text,
            selected=u.pos == ref.ordinal,
            heading=raw is frame.head,
            cell=u.cell,
        )
        for raw in selected
        for c in keep
        if (u := raw.get(c)) is not None
    )
    return ReadWindow(
        reference=ref,
        blocks=blocks,
        skipped=len(selected) * len(keep) - len(blocks),
        previous=frame.rows[ids[start - 5]][frame.first].pos if start else None,
        next=frame.rows[ids[start + 5]][frame.first].pos if start + 5 < len(ids) else None,
    )


def _row_matches(view: Frame, question: str) -> tuple[tuple[int, ...], str]:
    """Match maximal, nonoverlapping source labels; short tokens need boundaries."""
    hits = []
    for index, row in view.rows.items():
        name = _normal(row[view.first].text)
        if name not in question:
            continue
        prefix = r"(?<![a-z0-9_-])" if re.match("[a-z0-9]", name) else ""
        suffix = r"(?![a-z0-9_-])" if re.search("[a-z0-9]$", name) else ""
        if name.isdecimal() and not re.search(
            re.escape(_normal(view.head[view.first].text)) + r"\s*[为:=#]?\s*" + re.escape(name) + r"(?!\d)",
            question,
        ):
            continue
        for match in re.finditer(prefix + re.escape(name) + suffix, question):
            hits.append((-len(name), match.start(), match.end(), index))
    used = set()
    chars = list(question)
    for _, start, end, index in sorted(hits):
        if not any(c == "\0" for c in chars[start:end]):
            used.add(index)
            chars[start:end] = ["\0"] * (end - start)
    return tuple(k for k in view.rows if k in used), "".join(chars).replace("\0", " ")


_UNIT = re.compile(r"[\[(]([^][]+?)[\])]\s*$")
_LOOKUP = re.compile(
    r"表格|这张表|整表|全表|整个表|表中|表里|电子表|整张表|工作表|第\s*\d+\s*列|\b(?:table|sheet|spreadsheet|worksheet)\b"
)
_ALL = re.compile(
    r"全部|整张|一览|全表|整个|所有|各项|哪些|各自|每(?:种|项|个)|概览|总览|总结|\b(?:all|each|entire|list|overview|summary)\b"
)
_ALL_FIELDS = re.compile(r"全部列|各列|全列|详细信息|整行|所有列|\b(?:all columns|entire row)\b")
_NO_INFERENCE = re.compile(
    r"推算|预测|预估|推测|求和|求平均|帮我算|算出|相加|计算出|猜测|\b(?:predict|estimate|forecast|calculate|sum of|average of)\b"
)


def _columns(view: Frame, q: str) -> tuple[int, ...]:
    if _ALL_FIELDS.search(q):
        return tuple(view.head)
    matches = []
    for col, head in view.head.items():
        label = _normal(head.text)
        body = _UNIT.sub("", label).strip()
        unit = _UNIT.search(label)
        exact = bool(
            body
            and (
                body in q
                if not body.isascii()
                else re.search(r"(?<!\w)" + re.escape(body) + r"(?!\w)", q, re.ASCII)
            )
        )
        # A two-character term is meaningful in a short Chinese heading. A
        # unit alone is used only in a quantity question. Preserve ties.
        matched = exact or bool(
            unit and re.search(r"(?:几|多少|多长|how many)\s*" + re.escape(unit[1].strip()), q)
        )
        if col != view.first:
            matched |= any(
                any(word[i : i + 2] in q for i in range(len(word) - 1))
                for word in re.findall(r"[\u3400-\u9fff]{2,}", body)
            )
            matched |= any(
                re.search(r"\b" + re.escape(w) + r"\b", q, re.ASCII) is not None
                for w in re.findall(r"[a-z]{4,}", body)
            )
        if matched:
            matches.append(col)
    return tuple(matches)


def selected_rows(prior: Reading | None) -> tuple[str, tuple[int, ...]] | None:
    if not prior or prior.focus.target != "table" or len(prior.documents) != 1:
        return None
    grid = prior.documents[0].grid
    if not grid or not grid.selected:
        return None
    by = {r.label: r for r in prior.references}
    return _physical(by, grid.headers[0]).frame, tuple(
        _physical(by, row[0]).row for row in grid.rows if row[0]
    )


def _crop(doc: Document, view: Frame, ids: tuple[int, ...], fields: tuple[int, ...]) -> BriefPlan:
    specific = bool(ids)
    rows = ids or tuple(view.rows)[:_VIEW_ROWS]
    cols = tuple(dict.fromkeys((view.first, *(fields or view.head))))[:_VIEW_COLUMNS]
    wanted: dict[tuple[UUID, int], str] = {}

    def cite(u: Unit) -> str:
        label = f"E{len(wanted) + 1}"
        wanted[doc.source.version_id, u.pos] = label
        return label

    headers = tuple(cite(view.head[c]) for c in cols)
    cells = tuple(tuple(cite(view.rows[i][c]) if c in view.rows[i] else None for c in cols) for i in rows)
    grid = ReadGrid(
        headers=headers,
        rows=cells,
        available_rows=len(view.rows),
        available_columns=len(view.head),
        selected=specific,
    )
    card = SourceBrief(
        source=doc.source.model_copy(update={"label": doc.source.filename, "matched": len(wanted)}),
        points=(),
        grid=grid,
    )
    tips = []
    if not fields and specific:
        tips.append("已定位所选行，列出原表字段供核对。")
    if len(rows) < len(view.rows) and not specific:
        tips.append(f"仅展示前 {len(rows)} 行，可输入行名精确查找。")
    if len(cols) < len(view.head) and not fields:
        tips.append(f"仅显示前 {len(cols)} 列，请指定其他列名。")
    if any(None in row for row in cells):
        tips.append("未核实的格子可能为空、含公式或使用特殊格式，不能按零计算。")
    if not tips:
        tips.append("点击任一格，核对它的行名、表头和原文位置。")
    suggestions = ("展开这几项的全部列", "取消限定，查看整张表") if specific else ()
    return BriefPlan("表格对照" if len(rows) > 1 else "表格查阅", "".join(tips), (card,), suggestions, wanted)


def linked_rows(doc: Document, view: Frame, rows: tuple[int, ...], columns: set[int]) -> BriefPlan:
    """Reserve all relationship fields and never truncate a linked set."""
    keep = columns | {view.first}
    require(
        0 < len(rows) <= _VIEW_ROWS and len(keep) <= _VIEW_COLUMNS and keep <= view.head.keys(),
        "reading_revision_capacity",
    )
    extra = [i for i in view.head if i not in keep][: _VIEW_COLUMNS - len(keep)]
    return _crop(doc, view, rows, tuple(sorted(keep.union(extra))))


def table_plan(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    earlier: Reading | None,
    focus: ReadingFocus,
) -> tuple[ReadingFocus, BriefPlan] | None:
    query = table_query(request.question)
    if query is None or len(docs) != 1:
        return None
    doc = docs[0]
    sheet = doc.source.format == "XLSX"
    if not sheet and (doc.source.format != "DOCX" or not any(u.cell for u in doc.units)):
        return None
    q = _normal(query)
    cleared = focus.origin == "cleared"
    go_back = returning(request.question) and not cleared
    active = earlier if go_back else prior
    prior_rows = selected_rows(active) if active and active.effective_ids == request.version_ids else None
    explicit = bool(_LOOKUP.search(q))
    only_table = sheet or not any(
        u.eligible and not u.table and not u.level and u.text.strip() for u in doc.units
    )
    if not (only_table or explicit or prior_rows) and doc.source.kind in {
        "VENDOR_CONTRIBUTION",
        "RESEARCH_PROPOSAL",
        "MEETING_RECORD",
    }:
        return None

    def abstain(message: str):
        reason = ReadingFocus(
            topic="",
            terms=(),
            turn_id=None,
            origin="cleared" if cleared else "none",
            target="table",
            purpose="clarify",
        )
        empty = SourceBrief(source=doc.source.model_copy(update={"label": doc.source.filename}), points=())
        return reason, BriefPlan("需要核对表格范围", message, (empty,), (), {})

    views = frames(doc)
    if not views:
        if sheet:
            return abstain("没有可安全对齐的简单表格。请检查是否有合并区域、重复行名、隐藏内容或多层表头。")
        return None

    if _NO_INFERENCE.search(q) and (only_table or explicit):
        return abstain("表格只能核对已有内容，无法据此推算。请给出想查看的行名或列名。")
    identified = [v for v in views if _normal(v.name) and _normal(v.name) in q]
    choices = identified or list(views)
    if len(choices) > 1:
        named = [v for v in choices if _row_matches(v, q)[0]]
        if not (named or explicit or only_table or prior_rows):
            return None
        choices = named or [v for v in choices if prior_rows and prior_rows[0] == v.key]
        if len(choices) != 1:
            return abstain("多张表可能符合条件，请指定工作表名称和行名。")
    table = choices[0]
    ids, rest = _row_matches(table, q)
    fields = _columns(table, rest)
    contextual = bool(fields and _continues(rest, table, fields, request.question))
    all_rows = bool(cleared or _ALL.search(_ALL_FIELDS.sub("", rest)) and not (prior_rows and contextual))
    if not (only_table or explicit or ids and fields or prior_rows and fields):
        return None
    if _NO_INFERENCE.search(q):
        return abstain("这里只核对原表数值。如需计算，请打开原件确认公式和适用范围。")

    origin = focus.origin if cleared else "matched" if ids else "none"
    parent = turn if ids else None
    if not ids and not all_rows:
        # Restrict implicit propagation to a short, referential field question.
        if (
            prior_rows
            and prior_rows[0] == table.key
            and active
            and (contextual or go_back and not re.sub(r"[\W_]|之前|刚才|还是|那项|那个|那几项", "", rest))
        ):
            ids = prior_rows[1]
            require(all(i in table.rows for i in ids), "reading_grid_key_changed")
            origin = "returned" if go_back else "continued"
            parent = active.id
        elif go_back or not fields or not _only_field(rest, table, fields):
            if not (only_table or explicit):
                return None
            return abstain("没能确定表中的对象或字段。请写出第一列中的名称，或说“查看整张表”。")
    if not ids and all_rows and not (explicit or cleared or fields or focus.purpose == "overview"):
        return abstain("没有匹配到表格的行名或列名，请使用原表中的名称。")
    if len(ids) > _VIEW_ROWS or len(set((table.first, *fields))) > _VIEW_COLUMNS:
        return abstain(f"请缩小范围。一次可核对 {_VIEW_ROWS} 行、{_VIEW_COLUMNS} 列，包含行名。")
    out = ReadingFocus(topic="", terms=(), origin=origin, turn_id=parent, purpose="find", target="table")
    return out, _crop(doc, table, ids, fields)


def _only_field(q: str, view: Frame, fields: tuple[int, ...]) -> bool:
    for c in fields:
        q = q.replace(_UNIT.sub("", _normal(view.head[c].text)).strip(), "")
    return not re.sub(
        r"[\W_]|那|呢|是|的|有|么|多少|什么|帮我|查看|只看|请问|再看|\b(?:what|about|and|the|is|are|how many)\b",
        "",
        q,
    )


def _continues(q: str, view: Frame, fields: tuple[int, ...], original: str) -> bool:
    if re.search(r"换|改|纠正|不对|更正|切到|另一个|instead|switch", original, re.I):
        return False
    return bool(
        _only_field(q, view, fields)
        or re.search(
            r"它|这几项|前面那|上面那|刚才的|这两|上述|其中|同一|\b(?:these|their|it|those|its|same)\b", q
        )
    )
