"""Stable PDF labels and a single reader-selected comparison. No source lookup by title or letter."""

from uuid import UUID

from .research_contract import PageLabel, PageNavigation, PdfArea, Pin, SetPageComparison
from .sources import require

INVALID = "research_history_invalid"


def checked_navigation(guide: PageNavigation, pins: tuple[Pin, ...]) -> PageNavigation:
    require(tuple(label.pin_id for label in guide.labels) == tuple(p.id for p in pins), INVALID)
    numbers: dict[PdfArea, int] = {}
    by_id = {}
    for pin, label in zip(pins, guide.labels, strict=True):
        require(pin.area is not None and label.number <= guide.issued, INVALID)
        assert pin.area is not None
        require(numbers.setdefault(pin.area, label.number) == label.number, INVALID)
        by_id[pin.id] = label.number
    # An area shared by two questions has one letter. Two different physical
    # regions must never share a letter, including on the same page.
    require(len(numbers) == len(set(numbers.values())), INVALID)
    require(not guide.interrupted or not guide.comparison, INVALID)
    require(_valid(guide.comparison, by_id), INVALID)
    return guide


def _valid(comparison: tuple[UUID, ...], labels: dict[UUID, int]) -> bool:
    return not comparison or (
        2 <= len(comparison) <= 4
        and set(comparison) <= labels.keys()
        and len({labels[k] for k in comparison}) == len(comparison)
    )


def advance(
    prior: PageNavigation | None,
    pins: tuple[Pin, ...],
    action: SetPageComparison | None = None,
) -> PageNavigation:
    previous = {label.pin_id: label.number for label in prior.labels} if prior else {}
    # Only surviving IDs can carry a label forward. Re-selecting the same
    # coordinates after removing the last reference gets a new number.
    grouped = {p.area: previous[p.id] for p in pins if p.id in previous}
    last = prior.issued if prior else 0
    by_id: dict[UUID, int] = {}
    for p in pins:
        require(p.area is not None, "research_page_topic_required")
        if p.area not in grouped:
            last += 1
            grouped[p.area] = last
        by_id[p.id] = grouped[p.area]
    ids = prior.comparison if prior else ()
    interrupted = prior.interrupted if prior else False
    if action is not None:
        ids = action.pin_ids
        require(_valid(ids, by_id), "research_selection_changed")
        interrupted = False
    elif not set(ids) <= by_id.keys():
        # Show neither a partial comparison nor a substitute from the same page.
        ids, interrupted = (), True
    return checked_navigation(
        PageNavigation(
            labels=tuple(PageLabel(pin_id=k, number=v) for k, v in by_id.items()),
            issued=last,
            comparison=ids,
            interrupted=interrupted,
        ),
        pins,
    )
