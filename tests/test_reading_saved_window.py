"""Historical paragraph anchors survive upgrades. No selector is needed."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_desk import doc

from citeweave.briefing.research_contract import Pin, QuestionWindow, SpanChoice, WindowSpan
from citeweave.briefing.research_sections import readable_rows, runs
from citeweave.briefing.research_windows import focus, reconstruct, sections


def material(rows, *, missing=0):
    view = doc(rows)
    return replace(
        view,
        units=tuple(
            replace(
                u, block_id=f"word/document.xml:/document/body/p[{u.pos + 1 + int(0 < missing <= u.pos)}]"
            )
            for u in view.units
        ),
    )


def layout(view):
    return sections(view, runs(view, readable_rows(view)))


def test_continuous_native_headings_and_bodies_are_not_joined_over_a_break():
    lines = [
        ("Intake", {"level": 1}),
        ("Road tests", {"level": 2}),
        "North",
        "South",
        ("Costs", {"level": 1}),
        "Budget",
    ]
    view = material(lines)
    assert [p.positions for p in layout(view)] == [(0, 1, 2, 3), (4, 5)]
    assert [p.positions for p in layout(material(lines, missing=2))] == [(2, 3), (4, 5)]
    assert [p.positions for p in layout(material([("A", {"level": 2}), ("B", {"level": 2}), "C"]))] == [
        (1, 2)
    ]
    assert [p.positions for p in layout(material(["A", ("B", {"table": True}), "C"]))] == [(0,), (2,)]
    assert [p.positions for p in layout(material([("Y", {"level": 1}), "d" * 5400]))] == [(1,)]


def test_two_hits_keep_their_bridge_and_reopen_without_inference():
    view = material([("Work", {"level": 1}), "prelude", "before", "left", "bridge", "right", "after", "next"])
    part = focus(layout(view)[0], (5, 3))
    span = WindowSpan(
        version_id=view.source.version_id,
        first=2,
        last=6,
        window=QuestionWindow(layout="research-question-v1", starts=(5, 3)),
    )
    assert part.positions == (2, 3, 4, 5, 6) and span.window.starts == (5, 3)
    assert reconstruct(view, span) == part
    assert focus(layout(view)[0], (0, 7)).positions == tuple(range(8))
    for wrong in (
        {"version_id": uuid4()},
        {"last": 7},
        {"window": None},
        *(
            {"window": QuestionWindow(layout="research-question-v1", starts=bad)}
            for bad in [(5, 5), (4,), (2, 7), (5, 8)]
        ),
    ):
        with pytest.raises(HTTPException):
            reconstruct(view, span.model_copy(update=wrong))
    with pytest.raises(HTTPException):
        reconstruct(replace(view, units=material([str(i) for i in range(8)], missing=4).units), span)


def test_stored_window_is_not_a_client_option():
    span = dict(
        version_id=uuid4(), first=0, last=2, window={"layout": "research-question-v1", "starts": [0, 1]}
    )
    raw = dict(
        id=uuid4(),
        kb_id=uuid4(),
        reading_id=uuid4(),
        slots=["article"],
        reading_hash="1" * 64,
        evidence_hash="2" * 64,
        span=span,
    )
    pin = Pin.model_validate(raw)
    assert isinstance(pin.span, WindowSpan)
    assert Pin.model_validate_json(pin.model_dump_json()) == pin
    with pytest.raises(ValidationError, match="extra_forbidden"):
        SpanChoice.model_validate(span)
    with pytest.raises(ValidationError):
        Pin.model_validate({**raw, "span": {**span, "window": {"layout": "future", "starts": [0, 1]}}})
    normal = Pin.model_validate({**raw, "span": {k: v for k, v in span.items() if k != "window"}})
    assert "window" not in normal.model_dump_json()
