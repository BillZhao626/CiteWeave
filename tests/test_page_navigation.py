"""The reader may update an issue repeatedly. Text is never parsed for label names."""

from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from citeweave.briefing.page_navigation import advance, checked_navigation
from citeweave.briefing.research_contract import PageLabel, PdfArea, Pin, SetPageComparison


def pin(area: PdfArea | None = None) -> Pin:
    return Pin(
        id=uuid4(),
        kb_id=uuid4(),
        reading_id=uuid4(),
        slots=("box",),
        reading_hash="0" * 64,
        evidence_hash="1" * 64,
        area=area
        or PdfArea(
            version_id=uuid4(), source_sha256="a" * 64, page=8, left=100, right=5000, top=300, bottom=6000
        ),
    )


def choose(*pins: Pin) -> SetPageComparison:
    return SetPageComparison(kind="page_comparison", pin_ids=tuple(p.id for p in pins))


@pytest.mark.parametrize("drop", range(7))
def test_removal_leaves_a_hole_not_another_illustration(drop):
    originals = tuple(pin() for _ in range(7))
    prior = advance(None, originals, choose(originals[0], originals[-1]))
    pins = tuple(p for i, p in enumerate(originals) if i != drop)
    after = advance(prior, pins)
    assert after.labels == tuple(b for i, b in enumerate(prior.labels) if i != drop)
    assert after.interrupted == (drop in (0, 6))
    assert after.comparison == (() if after.interrupted else prior.comparison)
    later = advance(after, (*pins, pin(originals[drop].area)))
    assert later.labels[-1].number == 8
    assert later.interrupted == after.interrupted
    assert later.comparison == after.comparison


def test_shared_region_can_outlive_a_question_but_never_impersonate_it():
    a, b = pin(), pin()
    again = pin(a.area)
    before = advance(None, (a, b, again), choose(a, b))
    assert [x.number for x in before.labels] == [1, 2, 1]
    after = advance(before, (b, again))
    assert [x.number for x in after.labels] == [2, 1]
    assert after.interrupted and not after.comparison
    explicit = advance(after, (b, again), choose(again, b))
    assert not explicit.interrupted and explicit.comparison == (again.id, b.id)
    cleared = advance(explicit, (b, again), choose())
    assert not cleared.interrupted and not cleared.comparison


def test_same_page_does_not_let_overlapping_regions_or_revisions_share_letters():
    first = pin()
    a = first.area
    assert a is not None
    near = pin(a.model_copy(update={"top": a.top + 1}))
    edition = pin(a.model_copy(update={"version_id": uuid4()}))
    result = advance(None, (first, near, edition))
    assert [x.number for x in result.labels] == [1, 2, 3]
    duplicate = PageLabel(pin_id=near.id, number=1)
    with pytest.raises(HTTPException):
        checked_navigation(
            result.model_copy(update={"labels": (result.labels[0], duplicate, result.labels[2])}),
            (first, near, edition),
        )


def test_reject_same_region_in_comparison_unknown_and_duplicate_ids():
    a, b = pin(), pin()
    shared = pin(a.area)
    assert a.id != b.id
    for request in (choose(a, b), choose(a, shared)):
        with pytest.raises(HTTPException):
            advance(None, (a, shared), request)
    for repeated in ((a,), (a, a), (a, b, pin(), pin(), pin())):
        with pytest.raises(ValidationError):
            choose(*repeated)
    with pytest.raises(HTTPException):
        advance(None, (a.model_copy(update={"area": None}), b), choose(a, b))
