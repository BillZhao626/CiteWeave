"""Clicking a structural sample never guesses what the answer is or changes history."""

from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_section_browse import example

from citeweave.briefing.research_browse import LIST_SIZE, browse_body, skim_body


def test_same_title_and_second_directory_preserve_exact_origin(monkeypatch):
    lines = ["# same", "a", "b", "c" * 22] * (LIST_SIZE + 2)
    doc, turn, seen = example(monkeypatch, list(enumerate(lines, 1)))
    skim = skim_body(None, turn, doc)
    assert len(seen) == 1
    assert skim.page_size == LIST_SIZE
    assert skim.sections == LIST_SIZE + 2
    assert [r.entry for r in skim.rows] == [0, 0, 40, 40, 41, 41]
    assert [r.offset for r in skim.rows] == [0, 0, 40, 40, 40, 40]
    assert [r.pieces[0].ref.ordinal for r in skim.rows] == [1, 2, 161, 162, 165, 166]
    for row in skim.rows:
        opened = browse_body(None, turn, doc, row.offset, row.entry)
        assert all(t in opened.excerpts[0].material.originals for t in row.pieces)
    turn.request.version_ids = (uuid4(),)
    with pytest.raises(HTTPException):
        skim_body(None, turn, doc)


def test_skipped_lead_never_silently_replaced(monkeypatch):
    lines = [
        "# C",
        "y" * 5401,
        "or",
        "# B",
        "setup",
        "|column",
        "limit",
        "b" * 200,
        "# C",
        "outcome",
        "z" * 230,
    ]
    doc, turn, _ = example(monkeypatch, list(enumerate(lines, 1)))
    view = skim_body(None, turn, doc)
    assert view.omitted == 1
    assert [q.text for p in view.rows for q in p.pieces] == ["setup", "limit", "outcome"]
    assert view.rows[0].entry == view.rows[1].entry
    assert view.rows[1].pieces[0].ref.ordinal == 6


def test_long_continuations_are_one_section_and_no_prefix_lottery(monkeypatch):
    doc, turn, _ = example(
        monkeypatch,
        list(enumerate(["A" * 4500, "a" * 1200] + ["middle" * 200] * 13 + ["# B", "Z" * 1300, "after"], 1)),
    )
    v = skim_body(None, turn, doc)
    assert v.sections == 2 and [r.pieces[0].text[:1] for r in v.rows] == ["A"]
    assert sum(len(q.text) for r in v.rows for q in r.pieces) <= 5400


def test_unheaded_document_short_body_and_empty(monkeypatch):
    for texts in [["# Only a title", "|column"], ["Tiny"]]:
        doc, turn, seen = example(monkeypatch, list(enumerate(texts, 1)))
        assert skim_body(None, turn, doc).rows == () and not seen
    doc, turn, _ = example(monkeypatch, list(enumerate(["p"] * 50, 1)))
    v = skim_body(None, turn, doc)
    assert v.sections == 1 and len(v.rows) == 2


def test_one_turn_per_section_before_second_paragraphs(monkeypatch):
    doc, turn, _ = example(
        monkeypatch,
        list(
            enumerate(["# 1", "a" * 30, "b" * 35, "# 2", "c" * 30, "z" * 130, "# 3", "e" * 30, "f" * 130], 1)
        ),
    )
    v = skim_body(None, turn, doc)
    assert [r.pieces[0].text[:1] for r in v.rows] == ["a", "c", "e"]
