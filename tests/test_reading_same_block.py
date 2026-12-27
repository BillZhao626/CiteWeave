"""One local source, one visible paragraph, no synthetic citations."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_desk import doc

from citeweave.briefing import find_text as lookup
from citeweave.briefing import sources
from citeweave.briefing.contract import SearchFacet
from citeweave.briefing.find_text import PAGE_SIZE, FindTogether, OpenTogether, SameBlock


def reading():
    facets = (
        SearchFacet(name="PK7", alternatives=("PK7",)),
        SearchFacet(name="成本", alternatives=("成本", "unit cost")),
    )
    return SimpleNamespace(focus=SimpleNamespace(target="submissions", facets=facets))


def test_first_occurrence_per_group_keeps_original_order():
    term = SameBlock.from_turn(reading())
    text = "📗 Unit  cost of pk7 decreased, PK7 appeared later."
    spans = term.locate(text)
    assert [text[i.start : i.end] for i in spans] == ["pk7", "Unit  cost"]
    assert not term.locate("cost for PK7")
    assert not term.locate("unit cost for PK70.")
    assert not term.locate("PK7 and another unit; cost")
    assert not term.locate("PK7_unit cost")
    assert not term.locate("unit costs for PK7")
    assert not term.locate("unit cost for pkg PK7.1")
    assert not term.locate("成本")


def test_only_saved_groups_allowed_and_matching_spans_disjoint():
    b = reading()
    b.focus.target = "originals"
    with pytest.raises(HTTPException):
        SameBlock.from_turn(b)
    b = reading()
    b.focus.facets = (b.focus.facets[0],)
    with pytest.raises(HTTPException):
        SameBlock.from_turn(b)
    b.focus.facets = (b.focus.facets[0],) * 2
    assert not SameBlock.from_turn(b).locate("PK7")
    for bad in [
        {"query": "abc"},
        {"all_facets": False},
        {"offset": 400001},
        {"terms": ["PK7"]},
        {"version_id": None},
    ]:
        with pytest.raises(ValidationError):
            FindTogether.model_validate({"all_facets": True, "version_id": uuid4(), **bad})


def test_authorized_prose_only_pages_and_each_bound_ordinal(monkeypatch):
    d = doc(
        [
            "PK7 only",
            "unit cost",
            ("PK7 unit cost", dict(eligible=False)),
            ("unit cost: PK7", dict(level=1)),
            ("PK7 unit cost", dict(boundary=True)),
            ("PK7 unit cost", dict(table=True)),
        ]
        + ["📗 PK7 unit cost"] * (PAGE_SIZE + 1)
    )
    v = d.source.version_id
    q = FindTogether(all_facets=True, version_id=v)
    b = reading()
    b.request = SimpleNamespace(version_ids=(v,))
    b.effective_ids = (v,)
    b.references = b.claims = b.documents = b.excluded = ()
    called = []

    def chunks(db, version, selected):
        called.append(len(selected))
        return {u.block_id: (uuid4(),) for u in selected}

    monkeypatch.setattr(sources, "_chunks", chunks)
    monkeypatch.setattr(
        lookup, "resolved_blocks", lambda db, bound, refs: tuple(d.units[r.ordinal] for r in refs)
    )
    got = lookup.find(None, b, (d,), (d,), q)
    assert called == [PAGE_SIZE] and got.blocks == PAGE_SIZE + 3
    assert got.matched == got.total == PAGE_SIZE + 1 and got.next_offset == PAGE_SIZE
    assert not got.excerpted
    first = got.hits[0]
    assert first.source.ordinal == 6 and first.source.label == "F1-7" and not first.label
    assert first.match == "PK7" and len(first.spans) == 2
    assert [d.units[6].text[s.start : s.end] for s in first.spans] == ["PK7", "unit cost"]
    assert lookup.FindPage.model_validate_json(got.model_dump_json()) == got
    tail = lookup.find(None, b, (d,), (d,), q.model_copy(update={"offset": PAGE_SIZE}))
    assert len(tail.hits) == 1 and not tail.next_offset
    ask = OpenTogether(location=first.location, spans=first.spans[::-1])
    with pytest.raises(HTTPException):
        lookup.open_hit(None, b, d, d, ask)
    bad = ask.model_copy(update={"location": first.location.model_copy(update={"version_id": uuid4()})})
    with pytest.raises(HTTPException):
        lookup.open_hit(None, b, d, d, bad)
    with pytest.raises(HTTPException):
        lookup.find(None, b, (d,), (d,), q.model_copy(update={"version_id": uuid4()}))
    monkeypatch.setattr(
        lookup, "resolved_blocks", lambda db, bound, refs: tuple(SimpleNamespace(text="PK7") for r in refs)
    )
    with pytest.raises(HTTPException):
        lookup.find(None, b, (d,), (d,), q)
