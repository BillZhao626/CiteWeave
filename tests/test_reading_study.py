"""Original fixtures. Prove source coordinates, control of arithmetic and fail-closed scope."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_desk import doc
from test_reading_grouped_tables import matrix_markup, projected

from citeweave.briefing import study
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.study_contract import StudyChoice, StudyRecord
from citeweave.briefing.study_tables import Cell, Table, parse


def fixture(markup=None):
    d, locators, body = projected(markup)
    for locator in locators.values():
        loc = locator["native_locator"]
        if "column_index" in loc:
            loc["table_path"] = "/document/body/tbl[1]"
    return d, locators, body


def place(d, pos, h=2, axis="row"):
    return StudyRecord(version_id=d.source.version_id, table=1, headers=h, position=pos, axis=axis)


def request(a, b, measures=(), relative=False):
    return ReadRequest(
        question="这两组数据能直接比较吗？",
        version_ids=tuple(dict.fromkeys([a.version_id, b.version_id])),
        study=StudyChoice(subject=a, baseline=b, measures=measures, relative=relative),
    )


def scalar(rows):
    pieces = []
    matrix = []
    for i, rr in enumerate(rows, 1):
        cells = []
        for j, text in enumerate(rr, 1):
            cells.append(Cell(i, j, 1, () if text is None else (len(pieces),)))
            if text is not None:
                pieces.append((text, {"table": True}))
        matrix.append(tuple(cells))
    return doc(pieces, "UNCLASSIFIED"), Table(1, tuple(matrix))


def compare(d, t, req):
    return study.compare((d,), {(d.source.version_id, 1): t}, req, uuid4())


def test_nested_headers_and_byte_exact_support():
    d, loc, xml = fixture()
    (t,) = parse(xml, loc, d)
    assert t.preview(d).preview[1] == ("s", "Ash", "Elm")
    _, plan, proof = compare(d, t, request(place(d, 5), place(d, 3), (2, 3), True))
    assert [r.change for r in proof.rows] == [None, "+2.9", "+7"]
    assert proof.rows[1].percent == "+34.12%"
    assert proof.rows[1].subject.heading.text == "Latency (ms) / Ash"
    assert proof.rows[2].subject.heading.text == "Latency (ms) / Elm"
    assert proof.rows[1].subject.heading.labels[0] == proof.rows[2].subject.heading.labels[0]
    assert len(plan.wanted) == 10
    assert all(d.units[i].eligible and d.units[i].table for _, i in plan.wanted)
    # A different mode that cut the merged heading would leak a heading as data.
    with pytest.raises(HTTPException, match="study_split_header"):
        compare(d, t, request(place(d, 5, 1), place(d, 3, 1)))


@pytest.mark.parametrize(
    ("needle", "new"),
    [
        ('w:val="continue"', 'w:val="restart" w:extra="1"'),
        ("<w:tr>", '<w:tr><w:trPr><w:gridBefore w:val="1"/></w:trPr>'),
        ('w:val="2"', 'w:val="0"'),
        ('w:val="2"', 'w:val="3"'),
        ("<w:tr>", "<w:tr><w:trPr><w:hidden/></w:trPr>"),
        ('w:val="restart"', 'w:val="continue"'),
    ],
)
def test_unsupported_geometry_not_repaired_by_fill_down(needle, new):
    d, loc, xml = fixture(matrix_markup().replace(needle, new, 1))
    frames = parse(xml, loc, d)
    if "w:extra" in new:
        assert frames[0].rows[1][0].blocks == ()
    else:
        assert not frames


@pytest.mark.parametrize(
    "prop", ["strike", "vertAlign", "dstrike", "vanish", "instrText", "fldChar", "sym", "tab"]
)
def test_inline_format_can_never_silently_become_a_number(prop):
    d, loc, xml = fixture(matrix_markup().replace("<w:t>8.5</w:t>", f"<w:{prop}/><w:t>8.5</w:t>"))
    (t,) = parse(xml, loc, d)
    _, plan, proof = compare(d, t, request(place(d, 5), place(d, 3), (2, 3), True))
    assert t.preview(d).held == 1
    assert proof.rows[1].baseline.value.gap == "format" and not proof.rows[1].change
    assert proof.rows[2].change == "+7"
    assert all(d.units[i].text != "8.5" for _, i in plan.wanted)


def test_vertical_merge_is_not_an_empty_neighbour():
    m = matrix_markup().replace(
        "<w:tcPr></w:tcPr><w:p><w:r><w:t>4</w:t>",
        '<w:tcPr><w:vMerge w:val="restart"/></w:tcPr><w:p><w:r><w:t>4</w:t>',
    )
    m = m.replace(
        "<w:tcPr></w:tcPr><w:p><w:r><w:t>4.0</w:t>", "<w:tcPr><w:vMerge/></w:tcPr><w:p><w:r><w:t></w:t>"
    )
    d, loc, xml = fixture(m)
    for item in loc.values():
        c = item["native_locator"]
        if c.get("row_index") == 2 and c["column_index"] == 0:
            c["vertical_merge"] = "restart"
    # Word omits an empty continuation paragraph from the canonical sequence.
    del loc["p-8"]
    kept = [u for u in d.units if u.block_id != "p-8"]
    d = replace(d, units=tuple(replace(u, pos=i) for i, u in enumerate(kept)))
    (t,) = parse(xml, loc, d)
    assert t.rows[3][0] is t.rows[2][0]
    _, _, proof = compare(d, t, request(place(d, 4), place(d, 3), (1,)))
    assert proof.rows[0].subject.value.text == "4" and not proof.rows[0].change
    d, loc, xml = fixture()
    del loc["p-8"]
    assert not parse(xml, loc, d)
    d, loc, xml = fixture()
    loc["p-8"]["native_locator"]["row_index"] = 99
    (t,) = parse(xml, loc, d)
    assert t.rows[3][0].held and not t.rows[3][0].blocks


@pytest.mark.parametrize(
    ("label", "x", "y", "change", "percent"),
    [
        ("energy", "0", "2", "-2", "-100.00%"),
        ("energy", "2", "0", "+2", None),
        ("balance", "-2", "-5", "+3", None),
        ("change (%)", "8.50", "9.0", "-0.5 个百分点", "-5.56%"),
        ("share", "0.1%", "0.2%", "-0.1 个百分点", "-50.00%"),
        ("share", "0.1", "0.2%", None, None),
        ("gain (dB)", "4", "1", "+3", None),
        ("Temp (°C)", "2", "6", "-4", None),
        ("distance", "~20", "<21", None, None),
        ("amount", "2+1", "3", None, None),
        ("margin", "4.8±0.1", "4.9", None, None),
        ("supply", None, "3", None, None),
        ("rate", "5/s", "2/min", None, None),
        ("order", "2e4", "2e2", None, None),
        ("huge", "1" * 13, "2", None, None),
    ],
)
def test_literal_arithmetic_only(label, x, y, change, percent):
    d, t = scalar([(None, "A", "B"), (label, x, y), ("other", "1", "1")])
    _, _, proof = compare(d, t, request(place(d, 2, 1, "col"), place(d, 3, 1, "col"), (2,), True))
    row = proof.rows[0]
    assert (row.change, row.percent) == (change, percent)
    if not percent:
        assert row.reason
    assert proof.rows[1].match == "same" and proof.rows[1].change is None


def test_different_scales_case_repeated_keys_and_one_sided_rows_are_not_matches():
    a, x = scalar(
        [
            ("Pressure", "12"),
            ("Rate (kg)", "12"),
            ("Part", "2"),
            ("Part", "3"),
            ("SYS", "low"),
            ("With fee", "0"),
        ]
    )
    b, y = scalar(
        [("Rate (mg)", "5"), ("Pressure", "12"), ("Part", "3"), ("sys", "low"), ("Without fee", "0")]
    )
    req = request(place(a, 2, 0, "col"), place(b, 2, 0, "col"))
    _, plan, p = study.compare(
        (a, b), {(a.source.version_id, 1): x, (b.source.version_id, 1): y}, req, uuid4()
    )
    assert [r.match for r in p.rows] == ["same"] + ["unpaired"] * 9
    assert len(plan.wanted) == 22 and p.rows[0].baseline.position == 2
    assert set(p.labels_for(req.study, a.source.version_id)).isdisjoint(
        p.labels_for(req.study, b.source.version_id)
    )
    with pytest.raises(ValidationError):
        request(req.study.subject, req.study.baseline, (2,))


def test_no_extra_operands_scope_or_implicit_recency():
    d, loc, xml = fixture()
    a, b = place(d, 4), place(d, 3)
    old = ReadRequest(question="看看表格", version_ids=(d.source.version_id,)).model_dump()
    assert "study" not in old
    for key, value in [
        ("passage_mode", "related"),
        ("version_ids", (uuid4(),)),
        ("baseline", {"text": "99"}),
    ]:
        with pytest.raises(ValidationError):
            ReadRequest.model_validate({**request(a, b).model_dump(), key: value})
    for fields in [(2, 2), (True,), ("2",)]:
        with pytest.raises(ValidationError):
            request(a, b, fields)
    with pytest.raises(ValidationError):
        request(a, a)
    with pytest.raises(ValidationError):
        request(a, place(d, 3, 1))
    with pytest.raises(HTTPException):
        compare(d, parse(xml, loc, d)[0], request(a, b, (10,)))
    with pytest.raises(HTTPException):
        compare(d, parse(xml, loc, d)[0], request(a, place(d, 77)))
    assert parse(xml, loc, replace(d, units=tuple(replace(u, eligible=False) for u in d.units))) == ()


def captioned(title="Table 2: Delay per trial", *, before="", after="", block=False):
    name = "Sensor report (s in km)"
    m = (
        matrix_markup()
        .replace("<w:t>" + name + "</w:t>", before + "<w:t>" + title + "</w:t>")
        .replace("<w:tbl>", after + "<w:tbl>", 1)
    )
    if block:
        m = m.replace("<w:t>s</w:t>", "<w:t>s</w:t><w:br/>", 1)
    d, loc, xml = fixture(m)
    return replace(d, units=(replace(d.units[0], text=title), *d.units[1:])), loc, xml


def test_table_note_is_a_separate_optional_identity_preserving_the_original_cells():
    d, loc, xml = captioned()
    (t,) = parse(xml, loc, d)
    assert t.preview(d).above == (d.units[0].text,)
    a = request(place(d, 5), place(d, 3), (2, 3), True)
    _, old, v1 = compare(d, t, a)
    assert "above" not in v1.model_dump() and "context" not in a.study.model_dump()
    b = a.model_copy(update={"study": a.study.model_copy(update={"context": "numbered"})})
    _, new, v2 = compare(d, t, b)
    assert v1.rows == v2.rows and old.guidance == new.guidance
    assert dict(list(new.wanted.items())[:-1]) == old.wanted
    assert v2.above[0].lines[0].text == d.units[0].text
    assert v2.above[0].lines[0].labels == ("E11",)
    assert v2.labels_for(b.study, d.source.version_id)[-1] == "E11"
    assert not v2.labels_for(b.study, uuid4())
    # The first paragraph is a location boundary even if it cannot be used for math.
    d, loc, xml = captioned(block=True)
    (t,) = parse(xml, loc, d)
    assert t.rows[0][0].held and t.leading == (0,)


@pytest.mark.parametrize(
    "options",
    [
        {"title": "Figure 2: Delay per trial"},
        {"title": "Table 2 shows the worst case."},
        {"title": "Table 3"},
        {"title": "8. Results"},
        {"before": "<w:fldChar/>"},
        {"before": "<w:strike/>"},
        {"after": "<w:p/>"},
        {"after": "<w:del/>"},
        {"after": "<w:p><w:r><w:t>Different paragraph</w:t></w:r></w:p>"},
    ],
)
def test_no_guessed_or_detached_caption(options):
    d, loc, xml = captioned(**options)
    (t,) = parse(xml, loc, d)
    assert not t.leading and "above" not in t.preview(d).model_dump()


def test_explicit_pair_requires_immediate_physical_adjacency():
    from citeweave.briefing.study_tables import _leading

    assert _leading([(2, "表 3-2"), (3, "跨域延迟")], 4) == (2, 3)
    assert _leading([(2, "Table VI"), (3, "Source [2]")], 4) == (2, 3)
    assert not _leading([(1, "Table 3"), (3, "Delay")], 4)
    assert not _leading([(2, "Table 3"), (3, "Delay")], 5)
    assert not _leading([(2, "Table 3"), (3, "Table 4")], 4)
    d, loc, xml = captioned()
    loc["p-0"]["native_locator"]["path"] = "/document/body/p[2]"
    assert not parse(xml, loc, d)[0].leading
    d, loc, xml = captioned()
    d = replace(d, units=(replace(d.units[0], text="Table 3: a fabricated statement"), *d.units[1:]))
    assert not parse(xml, loc, d)[0].leading
