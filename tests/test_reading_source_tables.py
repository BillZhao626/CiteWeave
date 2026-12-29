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
