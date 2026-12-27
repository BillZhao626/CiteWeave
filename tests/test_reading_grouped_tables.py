"""Original two-level table. No derived address is a business reference."""

from dataclasses import replace
from xml.etree import ElementTree

import pytest
from test_reading_desk import doc

from citeweave.briefing.grouped_tables import header_tables
from citeweave.briefing.guide_quantities import compare_cells, quantities
from citeweave.office_parsing import W


def matrix_markup():
    def cell(v, attr=""):
        return f"<w:tc><w:tcPr>{attr}</w:tcPr><w:p><w:r><w:t>{v}</w:t></w:r></w:p></w:tc>"

    def row(*c):
        return "<w:tr>" + "".join(c) + "</w:tr>"

    return (
        "<w:p><w:r><w:t>Sensor report (s in km)</w:t></w:r></w:p>"
        "<w:tbl><w:tblPr/><w:tblGrid><w:gridCol/><w:gridCol/><w:gridCol/></w:tblGrid>"
        + row(cell("s", '<w:vMerge w:val="restart"/>'), cell("Latency (ms)", '<w:gridSpan w:val="2"/>'))
        + row(cell("", '<w:vMerge w:val="continue"/>'), cell("Ash"), cell("Elm"))
        + row(cell("4"), cell("8.5"), cell("20"))
        + row(cell("4.0"), cell("8.50"), cell("24"))
        + row(cell("15"), cell("11.4"), cell("27"))
        + "</w:tbl>"
    )


Q = "4 km 和 15 km 的 Ash 时延哪个更高？"


def projected(markup=None):
    rows = ["Sensor report (s in km)"]
    locators = {"p-0": {"native_locator": {"path": "/document/body/p[1]"}}}
    for i, row in enumerate(
        (
            ("s", "Latency (ms)"),
            ("", "Ash", "Elm"),
            ("4", "8.5", "20"),
            ("4.0", "8.50", "24"),
            ("15", "11.4", "27"),
        )
    ):
        for j, v in enumerate(row):
            if not v:
                continue
            locators[f"p-{len(rows)}"] = {
                "native_locator": dict(
                    path=f"/document/body/tbl[1]/tr[{i + 1}]/tc[{j + 1}]/p[1]",
                    column_index=j,
                    row_index=i,
                    grid_span=2 if (i, j) == (0, 1) else 1,
                    vertical_merge="restart" if not i and not j else None,
                )
            }
            rows.append((v, {"table": True}))
    d = doc(rows, "UNCLASSIFIED")
    body = ElementTree.fromstring(f'<w:body xmlns:w="{W}">{markup or matrix_markup()}</w:body>')
    return d, locators, body


def test_exact_original_columns_do_not_enter_ordinary_grid():
    d, index, body = projected()
    tables = header_tables(body, index, d)
    assert len(tables) == 1 and all(u.cell is None for u in d.units)
    assert tables[0].columns == ((2, 3), (2, 4))
    g = compare_cells(d, tables, (), Q, ("km", "Ash"))
    assert g and g.terms == ("4 km", "15 km") and "15 km 高于 4 km" in g.title
    points = g.groups[0]
    assert [p.members for p in points] == [(0,), (1,), (2,), (3,), (5, 6), (8, 9), (11, 12)]
    assert not compare_cells(d, tables, (), Q.replace("Ash", "Elm"), ("km", "Elm"))
    assert not compare_cells(d, tables, (), Q.replace("Ash", ""), ("km",))
    assert not compare_cells(d, tables, (), Q.replace("时延", "功耗"), ("km", "Ash"))
    assert not compare_cells(d, tables, (), Q.replace("km", "m"), ("m", "Ash"))
    assert not compare_cells(d, tables * 2, (), Q, ("km", "Ash"))


@pytest.mark.parametrize(
    "bad",
    [
        ('w:val="2"', 'w:val="3"'),
        ('w:val="restart"', 'w:val="continue"'),
        ("<w:tblPr/>", "<w:tblPr><w:tblPrChange/></w:tblPr>"),
        ("<w:tcPr></w:tcPr>", "<w:tcPr><w:hidden/></w:tcPr>"),
        ("<w:t>Ash", "<w:vanish/><w:t>Ash"),
        ("<w:t>8.50", "<w:t>9.50"),
        ("<w:t>4.0", "<w:t>"),
        ("<w:t>Elm", "<w:t>El"),
        ("<w:tbl>", "<w:p/><w:tbl>"),
    ],
)
def test_never_fill_a_gap_or_recover_a_changed_or_hidden_header(bad):
    before, after = bad
    assert before in matrix_markup()
    d, index, body = projected(matrix_markup().replace(before, after, 1))
    assert not header_tables(body, index, d)


def test_stale_locators_and_ineligible_units_reject_the_comparison():
    d, index, body = projected()
    a = list(d.units)
    a[2] = replace(a[2], eligible=False)
    assert not header_tables(body, index, replace(d, units=tuple(a)))
    index["p-2"]["native_locator"]["column_index"] = 2
    assert not header_tables(body, index, d)


@pytest.mark.parametrize(
    "q",
    [
        "哪一个更大，12 ms 还是 12.00 ms？",
        "4 km 到 15 m 哪个高？",
        "1.5 km、4 km 和 15 km 哪个更高？",
        "4 km 和 15 km 的实测平均时延哪个更高？",
        "2 km 和 5 km 的时延方差哪个高？",
        "4 km 和 15 km 的结果是什么？",
        "要是取 4 km 到 15 km 的区间，哪个更高？",
        "哪边更高，-7 m 还是 10 m？",
    ],
)
def test_decline_a_non_equivalent_pair(q):
    assert quantities(q) == ()
