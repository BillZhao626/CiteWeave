"""An exact chapter bounds classification only. It cannot renumber the original."""

from uuid import uuid4

import pytest
from test_reading_desk import doc
from test_reading_proceedings import later, minutes

from citeweave.briefing import extract, proceedings
from citeweave.briefing.contract import ReadingFocus


def focus(name="Packaging"):
    return ReadingFocus(topic=name, terms=(name,), origin="explicit", turn_id=uuid4(), purpose="status")


@pytest.mark.parametrize("closing_level", [1, 2, 3])
@pytest.mark.parametrize(
    "middle",
    [
        "Sticker layout",
        "Packaging",
        "Packaging for deliveries",
    ],
)
@pytest.mark.parametrize("gap", [False, True])
def test_anchor_equivalence_before_and_after_equal_nested_or_missing_boundaries(middle, closing_level, gap):
    d = doc(
        [
            ("Packaging elsewhere", {"level": 1}),
            "Decision: Send every unit directly to the outlet.",
            "Decision:",
            ("Packaging", {"level": 2}),
            "Agreement:",
            "Use reusable containers for dispatch except for chilled orders.",
            ("Custom orders", {"level": 3}),
            "FFS: delivery deadlines.",
            (middle, {"level": 3}),
            "Agreement:",
            ("Use unmarked cartons for the following orders.", {"boundary": gap, "eligible": not gap}),
            ("For wholesale orders.", {"numbering": (2, 0)}),
            ("", {"boundary": True, "eligible": False}),
            ("Only if the stock is available.", {"numbering": (2, 0)}),
            "Decision:",
            ("Another item", {"level": closing_level}),
            "Decision: Collect all empty containers every Friday.",
            ("Packaging", {"level": 2}),
            "Agreement: Offer free returns to retail customers.",
        ]
    )
    q = focus()
    items, hits = extract.candidates(d, q)
    assert hits >= 3
    for pos in (3, 17):
        head = d.units[pos]

        def anchored(rows):
            return [i for i in rows if i.anchors and i.anchors[0].pos == head.pos]

        window = extract.chapter_candidates(d, q, head)
        assert anchored(window) == anchored(items)
        assert anchored(window)
        assert all(x.body is d.units[x.body.pos] for x in window)
    # Duplicate exact headings cannot resolve the public request.
    assert proceedings._exact(d, q.terms) is None


@pytest.mark.parametrize("factory", [minutes, later])
def test_prose_tables_rosters_and_qualifications_keep_the_original_anchors(factory, monkeypatch):
    d = factory()
    q = focus()
    expected = proceedings._records(d, q, d.units[1])
    assert expected
    monkeypatch.setattr(
        proceedings, "chapter_candidates", lambda source, query, _: extract.candidates(source, query)[0]
    )
    assert proceedings._records(d, q, d.units[1]) == expected


@pytest.mark.parametrize(
    "kind,query",
    [("RESEARCH_PROPOSAL", "Packaging"), ("MEETING_RECORD", "Pack"), ("MEETING_RECORD", "Boxes")],
)
def test_no_scope_shortcut_for_a_title_or_unrelated_heading(kind, query):
    d = doc(
        [
            "Title: Packaging",
            ("Packaging", {"level": 1}),
            "Agreement: Collect all returned boxes.",
            ("Returns", {"level": 1}),
            "Decision: Keep damaged boxes apart.",
        ],
        kind,
    )
    q = focus(query)
    assert extract.chapter_candidates(d, q, d.units[1]) == extract.candidates(d, q)[0]


def test_exact_chapter_reduces_classification_without_truncating_the_original(monkeypatch):
    rows = [("Service", {"level": 1})] + ["Decision: Send a return envelope."] * 200
    d = doc([*rows, ("Packaging", {"level": 1}), "Agreement: Empty each carton first.", *rows])
    original = extract._membership
    seen = []

    def record(owner, query, units):
        assert owner is d and len(owner.units) == 404
        seen.append([u.pos for u in units])
        return original(owner, query, units)

    monkeypatch.setattr(extract, "_membership", record)
    results = extract.chapter_candidates(d, focus(), d.units[201])
    assert seen == [[201, 202]]
    assert [item.body.pos for item in results] == [202]
