"""Synthetic table controls. No external models or mutable Office sessions."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_office_parsing import archive, docx_parts, scope, xlsx_parts
from test_reading_desk import sample

from citeweave.briefing.contract import CellAddress, Reading, ReadRequest, Reference
from citeweave.briefing.focus import route
from citeweave.briefing.grid_native import simple_word_tables, visible_cells
from citeweave.briefing.grids import check_grid, frames, grid_window, table_plan
from citeweave.briefing.numbering import word_body
from citeweave.briefing.sources import Document, Unit, window
from citeweave.office_parsing import OfficeLimits, Package, parse_xlsx

BASE = [
    ["站点", "车位数", "停车费（元）", "服务时间"],
    ["北站", "6", "0", "09:00–22:00"],
    ["城北站", "12", "8", "09:00–20:00"],
    ["南门", "4", None, "09:30–19:00"],
]


def source(rows=None, key="b", kind="XLSX", name="车站"):
    units = []
    for i, row in enumerate(rows or BASE, 1):
        for j, t in enumerate(row, 1):
            if t is None:
                continue
            pos = len(units)
            units.append(
                Unit(
                    pos,
                    f"b-{pos}",
                    t,
                    f"{name} · {chr(64 + j)}{i}",
                    table=True,
                    cell=CellAddress(frame=key * 64, row=i, column=j),
                )
            )
    meta = sample("UNCLASSIFIED").model_copy(update={"format": kind, "filename": "example." + kind.lower()})
    return Document(meta, tuple(units))


def lookup(q, doc, prior=None, earlier=None):
    tid = uuid4()
    request = ReadRequest(question=q, version_ids=[doc.source.version_id])
    focus, _ = route(request, tid, prior, earlier)
    plan = table_plan((doc,), request, tid, prior, earlier, focus)
    if not plan:
        return None
    new, output = plan
    refs = tuple(
        Reference(
            label=label,
            version_id=vid,
            ordinal=idx,
            block_id=doc.units[idx].block_id,
            section="",
            location=doc.units[idx].location,
            evidence_ids=[uuid4()],
            text_sha256=sha256(doc.units[idx].text.encode()).hexdigest(),
            cell=doc.units[idx].cell,
        )
        for (vid, idx), label in output.wanted.items()
    )
    reading = Reading(
        id=tid,
        thread_id=tid,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=request,
        focus=new,
        title=output.title,
        guidance=output.guidance,
        claims=(),
        documents=output.documents,
        references=refs,
        suggestions=output.suggestions,
    )
    if grid := reading.documents[0].grid:
        check_grid(doc, grid, refs)
    return reading


def positions(reading):
    return [r.location.split()[-1] for r in reading.references]


def test_tie_rows_near_labels_and_origins_are_unambiguous():
    s = source()
    one = lookup("城北站一共有多少车位？", s)
    assert positions(one) == ["A1", "B1", "A3", "B3"]
    two = lookup("那停车费呢？", s, one)
    assert positions(two) == ["A1", "C1", "A3", "C3"]
    assert two.focus.turn_id == one.id and two.focus.origin == "continued"
    corrected = lookup("不看城北站，改看北站的停车费。", s, two)
    assert corrected.focus.origin == "matched" and positions(corrected)[-1] == "C2"
    assert s.units[corrected.references[-1].ordinal].text == "0"
    extra = lookup("它的服务时间呢？", s, corrected)
    assert positions(extra)[-1] == "D2"
    assert not extra.focus.terms and extra.focus.topic == ""
    assert not lookup("新桥的停车费呢？", s, extra).references
    assert not lookup("换成西码头，停车费呢？", s, extra).references
    assert not lookup("推算停车费", s, extra).references
    assert lookup("删除我的个人设置。", s, extra) is None


def test_explicit_table_return_requires_same_version_and_stops_at_clear():
    s = source()
    old = lookup("北站和南门各有多少车位？", s)
    another = lookup("城北站的车位数", source())
    back = lookup("回到刚才那张表，它们的停车费呢？", s, another, old)
    assert back.focus.origin == "returned" and back.focus.turn_id == old.id
    assert positions(back) == ["A1", "C1", "A2", "C2", "A4"]
    assert back.documents[0].grid.rows[1][-1] is None
    assert not lookup("它的停车费呢？", source(), old).references
    cleared = lookup("取消筛选，查看整张表。", s, back)
    assert cleared.focus.origin == "cleared" and not cleared.documents[0].grid.selected
    assert not lookup("回到刚才那张表，它们的停车费呢？", s, cleared, None).references
    assert not lookup("它的停车费呢？", s, cleared).references


def test_display_bounds_do_not_bound_named_row_or_column_discovery():
    rows = [["Style", "Color"]] + [[f"Model-{i}", f"Tint-{i}"] for i in range(100)]
    s = source(rows)
    x = lookup("Overview of the table", s)
    assert len(x.documents[0].grid.rows) == 20 and x.documents[0].grid.available_rows == 100
    assert positions(lookup("What is the color of Model-99?", s)) == ["A1", "B1", "A101", "B101"]
    assert positions(lookup("What is the color of Model-999?", s)) == []
    assert not lookup("Compare " + ", ".join(x[0] for x in rows[1:23]), s).references


def test_row_numbers_require_explicit_key_and_version():
    s = source([["批次", "数量"], ["1", "100"], ["2", "10"]])
    assert positions(lookup("批次 1 的数量是多少？", s)) == ["A1", "B1", "A2", "B2"]
    assert not lookup("1 个月后数量呢？", s).references


@pytest.mark.parametrize(
    "rows",
    [
        [["类型", "上限"], ["A", "0"], ["a", "1"]],
        [["地址", "状态", "状态"], ["机场", "开", "关"]],
        [["类型", "上限"], [None, "0"], ["乙", "1"]],
        [["类型", "上限"], ["乙", "1", "未解释"]],
        [["类型", "上限"]],
    ],
)
def test_ambiguous_shapes_do_not_publish_a_grid(rows):
    s = source(rows)
    assert not frames(s)
    assert not lookup("查看整张表", s).references


def test_display_rejects_mixed_axes_moved_roles_or_reused_values():
    doc = source()
    a = lookup("北站和城北站的停车费、车位数分别是多少？", doc)
    refs = list(a.references)
    grid = a.documents[0].grid
    assert len(refs) == 9
    for change in ({"row": 43}, {"column": 2}, {"frame": "e" * 64}):
        ref = refs[-1]
        replacement = ref.model_copy(update={"cell": ref.cell.model_copy(update=change)})
        with pytest.raises(ValueError, match="grid_cell_mismatch"):
            check_grid(doc, grid, (*refs[:-1], replacement))
    with pytest.raises(HTTPException):
        check_grid(doc, grid, (*refs[:-1], refs[-1].model_copy(update={"ordinal": 1})))
    missing = grid.model_copy(update={"rows": (grid.rows[0], (*grid.rows[1][:2], None))})
    with pytest.raises(HTTPException):
        check_grid(doc, missing, refs)
    with pytest.raises(HTTPException):
        window(doc, refs[-1].model_copy(update={"cell": refs[-2].cell}), None)


def test_ordinary_prose_is_not_rerouted_by_an_unrelated_table():
    d = source(kind="DOCX")
    combo = Document(d.source, (*d.units, Unit(len(d.units), "extra", "公共服务项目观察结果", "正文")))
    assert lookup("总结这份报告的主要发现。", combo) is None
    assert positions(lookup("表格里城北站的车位数是多少？", combo))[-1] == "B3"


def test_two_tables_with_same_subject_need_source_disambiguation():
    a = source()
    b = source(key="e", name="配套")
    doc = Document(a.source, (*a.units, *b.units))
    assert not lookup("北站的停车费", doc).references
    assert positions(lookup("车站表格中北站的停车费", doc)) == ["A1", "C1", "A2", "C2"]


def test_visibility_does_not_disclose_caches_formulas_hidden_rows_or_scaled_numbers():
    parts = xlsx_parts()
    parts["xl/workbook.xml"] = parts["xl/workbook.xml"].replace('state="hidden"', 'state="visible"')
    part = "xl/worksheets/sheet1.xml"
    parts[part] = (
        parts[part].split("<sheetData>")[0]
        + """
    <sheetData>
     <row r="1"><c r="A1" t="str"><v>ID</v></c><c r="B1" t="str"><v>Count</v></c></row>
     <row r="2" hidden="1"><c r="B2"><v>7</v></c></row>
     <row r="3"><c r="A3" t="str"><v>Room</v></c><c r="B3"><f>2+2</f><v>0</v></c></row>
     <row r="4"><c r="A4" t="str"><v>Lobby</v></c><c r="B4" s="5"><v>45200</v></c></row>
     <row r="5"><c r="A5" t="str"><v>Roof</v></c><c r="B5"><v>0</v></c></row>
    </sheetData></worksheet>"""
    )

    def coords():
        data = archive(parts)
        package = Package(data, OfficeLimits())
        try:
            info = parse_xlsx(package, scope())
            return [
                x[-1]
                for x in visible_cells(
                    data, {"native_metadata": info.metadata, "native_locators": info.hints}
                )
            ]
        finally:
            package.archive.close()

    assert coords() == ["A1", "B1", "A3", "A4", "A5", "B5"]
    parts[part] = parts[part].replace(
        "<sheetData>", '<cols><col min="1" max="2" hidden="1"/></cols><sheetData>'
    )
    assert not coords()
    parts[part] = (
        parts[part]
        .replace('hidden="1"', 'hidden="0"')
        .replace("</worksheet>", '<mergeCells><mergeCell ref="A1:B1"/></mergeCells></worksheet>')
    )
    assert not coords()


def test_cannot_silently_shift_a_word_row():
    for extra in (
        "<w:gridBefore w:val='1'/>",
        "<w:vMerge/>",
        "<w:hMerge/>",
        "<w:gridSpan w:val='2'/>",
        "<w:vanish/>",
    ):
        rows = "<w:tr><w:tc><w:p/></w:tc><w:tc><w:p/></w:tc></w:tr>"
        body = f"<w:tbl>{rows}<w:tr><w:tc><w:tcPr>{extra}</w:tcPr><w:p/></w:tc><w:tc><w:p/></w:tc></w:tr></w:tbl>"
        raw = archive(docx_parts(body))
        p = Package(raw, OfficeLimits())
        try:
            assert not simple_word_tables(word_body(raw, p.part_hashes))
        finally:
            p.archive.close()


def test_window_keeps_anchors_and_pages_only_the_current_table():
    data = [["Item"] + ["Group" + str(n) for n in range(20)]]
    data.extend([[f"Unit-{x}"] + [str(y) for y in range(20)] for x in range(11)])
    s = source(data)
    reading = lookup("查 Unit-7 的 Group17", s)
    grid = reading.documents[0].grid
    refs = reading.references

    def inspect(center=None):
        return grid_window(s, grid, refs, refs[-1], center)

    main = inspect()
    assert len(main.blocks) <= 48
    assert {x.cell.row for x in main.blocks} == {1, 7, 8, 9, 10, 11}
    assert {x.cell.column for x in main.blocks} == {1, 15, 16, 17, 18, 19, 20, 21}
    assert [x.text for x in main.blocks if x.selected] == ["17"]
    assert any(x.text == "Unit-7" for x in main.blocks)
    assert any(x.heading and x.text == "Group17" for x in main.blocks)
    prev = inspect(main.previous)
    nxt = inspect(main.next)
    assert prev.previous is None and nxt.next is None
    assert inspect(prev.next) == main == inspect(nxt.previous)
    assert not any(x.selected for x in (*prev.blocks, *nxt.blocks))
    with pytest.raises(HTTPException):
        inspect(len(s.units))
