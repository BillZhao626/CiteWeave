"""Navigation is a view of exact, already saveable groups, including omissions."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_desk import sample

from citeweave.briefing import sources
from citeweave.briefing.research_browse import LIST_SIZE, browse_body
from citeweave.briefing.research_sections import restore
from citeweave.briefing.sources import Document, Unit


def example(monkeypatch, lines):
    source = sample()
    units = []
    section = None
    for i, (num, text) in enumerate(lines):
        title = text.startswith("#")
        if title:
            section = i
        units.append(
            Unit(
                i,
                f"word/document.xml:/document/body/p[{num}]",
                text,
                f"P{num}",
                level=int(title),
                section=section,
                table=text.startswith("|"),
            )
        )
    doc = Document(source, tuple(units))
    keys = {u.block_id: (uuid4(),) for u in units}
    calls = []

    def chunks(db, version, group):
        assert version == source.version_id
        calls.append([u.pos for u in group])
        return keys

    monkeypatch.setattr(sources, "_chunks", chunks)
    turn = SimpleNamespace(
        id=uuid4(),
        kb_id=uuid4(),
        title="Compare",
        effective_ids=(source.version_id,),
        request=SimpleNamespace(version_ids=(source.version_id,), question="What limits this comparison?"),
    )
    return doc, turn, calls


def test_heads_are_navigation_only_non_contiguous_parts_do_not_merge(monkeypatch):
    doc, turn, calls = example(
        monkeypatch,
        [
            (1, "Before the heading"),
            (3, "Same page but not adjacent"),
            (4, "# Setup"),
            (5, "Measure"),
            (6, "|Cell"),
            (7, "Only in this setup"),
            (8, "# Setup"),
            (9, "Another group"),
            (10, "x" * 5401),
            (11, "Valid, after an omission"),
        ],
    )
    index = browse_body(None, turn, doc, 0, None)
    assert not calls and not index.excerpts
    assert (index.paragraphs, index.omitted) == (6, 1)
    assert [(r.heading, r.first, r.last) for r in index.entries] == [
        (None, "P1", "P3"),
        ("# Setup", "P5", "P7"),
        ("# Setup", "P9", "P11"),
    ]
    got = browse_body(None, turn, doc, 0, 1)
    assert calls == [[3, 5]]
    assert [(p.span.first, p.span.last) for p in got.excerpts] == [(3, 3), (5, 5)]
    for piece in got.excerpts:
        assert restore(None, turn, doc, piece.span) == piece.material


def test_long_or_unheaded_body_is_bounded_in_two_dimensions(monkeypatch):
    doc, turn, _ = example(monkeypatch, list(enumerate(["x" * 2700] * 3 + ["s"] * 36, 1)))
    page = browse_body(None, turn, doc, 0, 0)
    assert [r.paragraphs for r in page.entries] == [2, 18, 18, 1]
    assert [r.continuation for r in page.entries] == [False, True, True, True]
    assert page.excerpts[0].span.last == 1
    with pytest.raises(HTTPException):
        browse_body(None, turn, doc, 0, 4)
    turn.request.version_ids += (uuid4(),)
    with pytest.raises(HTTPException):
        browse_body(None, turn, doc, 0, 0)


def test_directory_beyond_one_list_and_empty_body(monkeypatch):
    doc, turn, calls = example(monkeypatch, [(1, "# heading only"), (2, "|Only a table")])
    page = browse_body(None, turn, doc, 0, None)
    assert page.total == page.paragraphs == 0 and not calls
    with pytest.raises(HTTPException):
        browse_body(None, turn, doc, 0, 0)
    doc, turn, _ = example(monkeypatch, list(enumerate(["# Read", "Evidence"] * (LIST_SIZE + 1), 1)))
    first = browse_body(None, turn, doc, 0, None)
    assert len(first.entries) == LIST_SIZE < first.total
    last = browse_body(None, turn, doc, LIST_SIZE, LIST_SIZE)
    assert len(last.entries) == 1 and last.excerpts[0].span.first == LIST_SIZE * 2 + 1
    for offset, opened in [(0, LIST_SIZE), (1, 1), (-1, 0), (0, -1), (2 * LIST_SIZE, None)]:
        with pytest.raises(HTTPException):
            browse_body(None, turn, doc, offset, opened)


def test_saved_heading_keeps_its_physical_identity(monkeypatch):
    from dataclasses import replace

    from citeweave.briefing.research_api import _section_reference

    doc, _, calls = example(
        monkeypatch, [(1, "Preamble"), (2, "# Power"), (3, "500"), (4, "# Power"), (5, "600"), (6, "|Cell")]
    )
    version = doc.source.version_id
    rows = sources.references(None, (doc,), {(version, i): f"X{i}" for i in range(6)})
    for i in (0, 1, 3, 5):
        assert _section_reference(None, doc, rows[i]) is None
    first = _section_reference(None, doc, rows[2])
    last = _section_reference(None, doc, rows[4])
    assert first.section == last.section == "# Power"
    assert (first.ordinal, last.ordinal) == (1, 3)
    assert first.evidence_ids != last.evidence_ids and calls[-2:] == [[1], [3]]
    for change in (dict(section="Another"), dict(version_id=uuid4())):
        with pytest.raises(HTTPException):
            _section_reference(None, doc, rows[4].model_copy(update=change))
    for patch in [dict(section=None), dict(section=4)]:
        units = list(doc.units)
        units[4] = replace(units[4], **patch)
        with pytest.raises(HTTPException):
            _section_reference(None, replace(doc, units=tuple(units)), rows[4])
