"""Small invented reports. The store is real only in integration tests."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4
from xml.etree import ElementTree

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_research import example
from test_reading_study import captioned

from citeweave.briefing import research_tables as rt
from citeweave.briefing import sources
from citeweave.briefing.research_contract import Anchor, Collected, Pin, TableChoice, UpdateTopic
from citeweave.briefing.research_findings import quoted
from citeweave.briefing.sources import Unit
from citeweave.office_parsing import W


def example_doc(*, lead="Scenario B7", gap="", tail="The value is a forecast", block=False):
    d, loc, b = captioned(lead, after=gap, block=block)
    head = replace(d.units[0], block_id="word/document.xml:/document/body/p[1]")
    loc[head.block_id] = loc.pop(d.units[0].block_id)
    end = Unit(len(d.units), "word/document.xml:/document/body/p[2]", tail, "para-2", numbering=(1, 0))
    loc[end.block_id] = {"native_locator": {"path": "/document/body/p[2]"}}
    b.append(ElementTree.fromstring(f'<w:p xmlns:w="{W}"><w:r><w:t>{tail}</w:t></w:r></w:p>'))
    d = replace(d, units=(head, *d.units[1:], end))
    return d, loc, b


def indexed(monkeypatch, **opts):
    d, loc, b = example_doc(**opts)
    ids = {x.block_id: (uuid4(),) for x in d.units}
    monkeypatch.setattr(sources, "_chunks", lambda *_: ids)
    d = replace(d, table_index=rt.build_index(b, loc, d))
    versions = (d.source.version_id,)
    r = SimpleNamespace(
        kb_id=uuid4(),
        id=uuid4(),
        title="Summary",
        request=SimpleNamespace(version_ids=versions, question="B7 中 Ash 的 latency 呢？"),
        effective_ids=versions,
    )
    return r, d


def test_one_physical_cell_one_origin_and_no_promotion_of_neighbours(monkeypatch):
    r, d = indexed(monkeypatch)
    result = rt.find_tables(None, r, d)
    assert result.total == result.available == result.matched == 1
    (x,) = result.candidates
    assert x.above == ("b7",) and x.in_cells == ("ash", "latency")
    m = x.material
    g = m.groups[0]
    grid = g.source_table
    assert not grid.caption and grid.before == ("T0",)
    assert grid.after == grid.list_items == (f"T{len(d.units) - 1}",)
    assert grid.rows[0][0].rowspan == 2 and grid.rows[0][1].colspan == 2
    assert grid.rows[1][0].column == 2
    assert len(set(g.labels)) == len(d.units) == len(m.originals)
    assert tuple(q.text for q in m.originals) == tuple(u.text for u in d.units)
    assert rt.restore_table(None, r, d, x.choice) == m
    pin = uuid4()
    v = SimpleNamespace(entries=(Collected(id=pin, material=m, roles=(), updates=()),))
    terms = quoted(v, Anchor(pin_id=pin, slot=g.key))
    assert "Ash" in terms and "B7" not in terms and "forecast" not in terms
    r.request.question = "forecast"
    assert not rt.find_tables(None, r, d).candidates


@pytest.mark.parametrize(
    "gap",
    [
        "<w:p><w:r><w:drawing/></w:r></w:p>",
        "<w:p><w:pPr><w:sectPr/></w:pPr></w:p>",
        "<w:p><w:pPr><w:numPr/></w:pPr></w:p>",
        "<w:del/>",
        "<w:p><w:r><w:t>unavailable</w:t></w:r></w:p>",
    ],
)
def test_no_bridge_across_an_intervening_element(monkeypatch, gap):
    r, d = indexed(monkeypatch, gap=gap)
    (x,) = rt.find_tables(None, r, d).candidates
    assert not x.above and not x.material.groups[0].source_table.before


def test_unrenderable_values_do_not_become_empty_cells_or_shift_others(monkeypatch):
    r, d = indexed(monkeypatch, lead="Table 42: B7", block=True)
    (match,) = rt.find_tables(None, r, d).candidates
    grid = match.material.groups[0].source_table
    assert grid.caption and grid.number == 1
    merged = grid.rows[0][0]
    assert merged.held and merged.rowspan == 2 and not merged.labels
    assert len(match.material.originals) == len(d.units) - 1
    assert "T1" not in match.material.groups[0].labels


def test_only_a_selected_version_and_the_same_citable_blocks_may_reopen(monkeypatch):
    r, d = indexed(monkeypatch)
    (x,) = rt.find_tables(None, r, d).candidates
    for patch in [{"version_id": uuid4()}, {"number": 2}]:
        with pytest.raises(HTTPException):
            rt.restore_table(None, r, d, x.choice.model_copy(update=patch))
    original = r.request.version_ids
    r.request.version_ids += (uuid4(),)
    with pytest.raises(HTTPException):
        rt.find_tables(None, r, d)
    r.request.version_ids = original
    r.effective_ids = (uuid4(),)
    with pytest.raises(HTTPException):
        rt.restore_table(None, r, d, x.choice)
    r.effective_ids = original
    monkeypatch.setattr(sources, "_chunks", lambda *_: {})
    with pytest.raises(HTTPException):
        rt.restore_table(None, r, d, x.choice)


def test_opaque_identifiers_and_explicit_numeric_endpoints():
    assert rt.words("4B Ｔ３ H2O 温度计 2.5") == {"4b", "t3", "h2o", "温度", "度计", "2.5"}
    assert not rt.words("4B") & rt.words("4")


def test_original_choice_digest_format_preserved_and_conflicting_positions_rejected():
    old, _ = example()
    (pin,) = old.pins
    base = pin.model_dump(mode="json")
    assert "table" not in base and "span" not in base
    t = TableChoice(version_id=uuid4(), number=2, layout="context-v1")
    with pytest.raises(ValidationError):
        Pin.model_validate(dict(base, table=t, span=dict(version_id=t.version_id, first=2, last=6)))
    x = dict(
        kind="source_table",
        table=t,
        kb_id=pin.kb_id,
        reading_id=pin.reading_id,
        slots=["grid"],
        evidence_digest=pin.evidence_hash,
        title="Measure",
    )
    UpdateTopic(operation_id=uuid4(), change=x)
    with pytest.raises(ValidationError):
        UpdateTopic(operation_id=uuid4(), change={**x, "rows": ["forged"]})
    with pytest.raises(ValidationError):
        TableChoice(version_id=uuid4(), number=True, layout="context-v1")


def compare_layouts(
    monkeypatch, *, caption="Table 37: B7", tail="As shown in Table 37, note the limit.", **kwargs
):
    d, loc, body = example_doc(lead=caption, tail=tail, **kwargs)
    d = replace(d, units=(*d.units[:-1], replace(d.units[-1], numbering=None)))
    ids = {x.block_id: (uuid4(),) for x in d.units}
    monkeypatch.setattr(sources, "_chunks", lambda *_: ids)
    versions = (d.source.version_id,)
    r = SimpleNamespace(
        kb_id=uuid4(),
        id=uuid4(),
        title="Review",
        request=SimpleNamespace(version_ids=versions, question="Ash latency"),
        effective_ids=versions,
    )
    legacy = replace(d, table_index=rt.build_index(body, loc, d))
    rich = replace(d, table_index=rt.build_index(body, loc, d, discussion=True))
    choice = TableChoice(version_id=versions[0], number=1, layout="discussion-v1")
    return r, legacy, rich, choice


def test_new_view_preserves_old_table_identity_and_does_not_expand_finding_search(monkeypatch):
    r, legacy, d, choice = compare_layouts(
        monkeypatch, tail="🛠 See Table 37. Accuracy requires coupling.", block=True
    )
    old = rt.find_tables(None, r, legacy)
    new = rt.find_tables(None, r, d)
    assert "directory" not in old.model_dump() and old.candidates == new.candidates
    assert new.directory.count == 1 and new.directory.entries[0].caption == "Table 37: B7"
    (v,) = new.candidates
    assert v.material == rt.restore_table(None, r, d, v.choice)
    with pytest.raises(HTTPException):
        rt.restore_table(None, r, legacy, choice)
    guided = rt.restore_table(None, r, d, choice)
    (g,) = guided.groups
    assert guided.evidence_digest != v.material.evidence_digest
    assert g.source_table.after == () and g.source_table.before == ("T0",)
    assert v.material.groups[0].source_table.rows[0][0].held
    info = g.source_table.discussion
    assert info.status == "single" and info.marker == "Table 37" and info.matches == 1
    assert info.paragraphs[0].start == 6 and info.paragraphs[0].labels == (f"T{len(d.units) - 1}",)
    pin = uuid4()
    topic = SimpleNamespace(entries=(Collected(id=pin, material=guided, roles=(), updates=()),))
    terms = quoted(topic, Anchor(pin_id=pin, slot=g.key))
    assert "Ash" in terms and "coupling" not in terms and "B7" not in terms
    r.request.question = "这份报告怎么理解？"
    assert not rt.find_tables(None, r, d).candidates
    assert rt.find_tables(None, r, d).directory == new.directory
    with pytest.raises(HTTPException):
        rt.restore_table(None, r, d, choice.model_copy(update={"version_id": uuid4()}))
    with pytest.raises(HTTPException):
        rt.restore_table(None, r, d, choice.model_copy(update={"number": 37}))
    monkeypatch.setattr(sources, "_chunks", lambda *_: {})
    with pytest.raises(HTTPException):
        rt.restore_table(None, r, d, choice)


@pytest.mark.parametrize(
    "title,body,status,n",
    [
        ("Table 1: Limit", "See Table 10, Table 1.2, Table 1a or Table 1–3.", "single", 0),
        ("Table 1: Limit", "Table 1: A different panel", "ambiguous", 0),
        ("Table 1: Limit", "TABLE  1. A repeated caption", "ambiguous", 0),
        ("Table 1.1a: Limit", "See Table 1.1.", "unlabelled", 0),
        ("Table 1.2: Limit", "See Table 1.2.", "single", 1),
        ("Table IV: Test", "See Table IVa and Table IV-2.", "single", 0),
        ("Forecast", "See Table 1.", "unlabelled", 0),
        ("表3：实测条件", "参考表3中的温度。", "single", 1),
        ("表3：实测条件", "参考表31中的频率。", "single", 0),
    ],
)
def test_requires_an_unambiguous_printed_label(monkeypatch, title, body, status, n):
    r, _, d, choice = compare_layouts(monkeypatch, caption=title, tail=body)
    material = rt.restore_table(None, r, d, choice)
    grid = material.groups[0].source_table
    assert grid.discussion.status == status and grid.discussion.matches == n
    assert (body in (q.text for q in material.originals)) == bool(n)


def test_show_omission_instead_of_shortening_a_mention_or_guessing_across_a_gap(monkeypatch):
    from citeweave.briefing import table_discussion as td

    r, _, d, choice = compare_layouts(monkeypatch)
    table = d.table_index.guides[0]
    for room, used in [(0, 0), (1, rt.CHAR_LIMIT - 4)]:
        info, extra = td.discussion(d, table, room, used)
        assert info.matches == 1 and not info.paragraphs and not extra
    for attrs in [{"numbering": (2, 1)}, {"boundary": True}, {"level": 2}]:
        v = replace(d, units=(*d.units[:-1], replace(d.units[-1], **attrs)))
        assert not td.discussion(v, table, 1, 0)[1]
    monkeypatch.setattr(td, "_DIRECTORY_BYTES", 20)
    listing = td.directory(d, (table,))
    assert listing.count == 1 and not listing.entries
    r, _, d, choice = compare_layouts(monkeypatch, gap="<w:del/>")
    grid = rt.restore_table(None, r, d, choice).groups[0].source_table
    assert not grid.before and grid.discussion.status == "unlabelled"


def test_directory_hints_keep_the_original_search_and_version_gate(monkeypatch):
    r, legacy, doc, _ = compare_layouts(monkeypatch)
    prior = rt.find_tables(None, r, doc)
    assert "row_hints" not in prior.model_dump()
    assert rt.find_tables(None, r, legacy, rows=True).row_hints is None
    offered = rt.find_tables(None, r, doc, rows=True)
    assert offered.row_hints == ()
    assert offered.model_dump(exclude={"row_hints"}) == prior.model_dump()
    r.effective_ids = (uuid4(),)
    with pytest.raises(HTTPException) as e:
        rt.find_tables(None, r, doc, rows=True)
    assert e.value.status_code == 409


def test_directory_hints_are_exact_bounded_addresses_not_a_second_ranker():
    from citeweave.briefing.study_tables import Cell, Table

    units = []

    def make(number, stub, *names):
        rows = []
        for i, value in enumerate((stub, *names), 1):
            p = len(units)
            units.append(Unit(p, str(p), value, ""))
            rows.append((Cell(i, 1, 1, (p,)), Cell(i, 2, 1, ())))
        return Table(number, tuple(rows))

    one = make(1, "Run", "A", "A", "C")
    two = make(2, "Run", "A", "A", "B")
    # Changing any one of heading, spelling or condition must stop a link.
    other = (make(3, "Role", "A"), make(4, "Run", "a"), make(5, "Run", "A (cold)"))
    hidden = make(6, "Run", "A")
    merged = replace(two, number=7, rows=(two.rows[0], two.rows[2]))
    blocked = replace(two.rows[1][0], held=True)
    hole = Table(8, (two.rows[0], (blocked, two.rows[1][1])))
    more = tuple(make(i, "Run", "C") for i in range(9, 18))
    grids = (one, two, *other, hidden, merged, hole, *more)
    doc = SimpleNamespace(units=units)
    index = rt.TableIndex(len(grids), (), grids)
    listed = {g.number for g in grids} - {hidden.number}
    hits = rt._row_hints(doc, index, (one,), listed)
    assert len(hits) + 1 == rt.RESULT_LIMIT
    assert hits[0].number == 2 and hits[0].anchors == ("T1", "T2")
    assert all(h.number >= 9 and h.anchors == ("T3",) for h in hits[1:])
    assert rt._row_hints(doc, index, grids[: rt.RESULT_LIMIT], listed) == ()
    units[0] = replace(units[0], numbering=(1, 0))
    assert not rt._row_hints(doc, index, (one,), listed)
