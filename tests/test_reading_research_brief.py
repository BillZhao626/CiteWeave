"""Progress compares authorized study revisions, never raw text similarity."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_research import example

from citeweave.briefing.research_brief import summarize
from citeweave.briefing.research_contract import (
    Anchor,
    ChosenRow,
    MarkProgress,
    NewVersion,
    SavedFinding,
)


def papers():
    # All three have the same local slot name.
    first, v1 = example()
    second, v2 = example()
    third, v3 = example()
    pins = first.pins + second.pins + third.pins
    a, b, c = (Anchor(pin_id=x.id, slot="sheet") for x in pins)
    one = SavedFinding(origin=a, role="measurement", checked=True, text="First trial", relates=(b, c))
    two = SavedFinding(origin=b, role="reading", checked=True, text="Second trial")
    now = first.model_copy(update={"pins": pins, "findings": (one, two)})
    return now, v1.entries + v2.entries + v3.entries


def compare(now, entries, then):
    return summarize(now, entries, uuid4(), (uuid4(), datetime.now(UTC), then))


def test_same_head_can_have_different_progress_and_no_progress_on_first_read():
    snap, entries = papers()
    head = uuid4()
    viewed = datetime.now(UTC)
    start = summarize(snap, entries, head, None)
    assert start.marked_at is None and not start.marked_here
    assert all(i.change is i.hold is None for i in start.items)
    point = summarize(snap, entries, head, (head, viewed, snap))
    assert point.marked_here and point.marked_at == viewed and point.items == start.items
    initial = snap.model_copy(update={"findings": snap.findings[:1]})
    newer = summarize(snap, entries, head, (uuid4(), viewed, initial))
    assert [x.change for x in newer.items] == [None, "added"]
    assert newer.sources_added == newer.removed == 0
    assert not newer.marked_here and newer.marked_at == viewed
    # A bookmark moves independently of interpretations.
    moved = snap.model_copy(update={"marker": snap.marker.model_copy(update={"label": "T1"})})
    assert compare(moved, entries, snap).items == start.items


@pytest.mark.parametrize(
    ("patch", "change", "reason"),
    [
        ({"role": "condition"}, "edited", None),
        ({"text": "Replacement"}, "edited", None),
        ({"relates": ()}, "edited", None),
        ({"checked": False}, "revisit", "unchecked"),
        ({"checked": False, "review": True}, "revisit", "review"),
        ({"checked": False, "review": True, "text": "Updated"}, "edited", "review"),
    ],
)
def test_a_change_does_not_imply_permission_to_reuse(patch, change, reason):
    snap, entries = papers()
    a, b = snap.findings
    newer = snap.model_copy(update={"findings": (b, a.model_copy(update=patch))})
    first, second = compare(newer, entries, snap).items
    assert first.change is first.hold is None and first.origin == b.origin
    assert (second.change, second.hold) == (change, reason)


def test_link_reordering_and_checking_are_separate_from_an_edit():
    snap, entries = papers()
    a, b = snap.findings
    then = snap.model_copy(
        update={
            "findings": (
                a.model_copy(update={"relates": a.relates[::-1]}),
                b.model_copy(update={"review": True, "checked": False}),
            )
        }
    )
    result = compare(snap, entries, then)
    assert [(x.change, x.hold) for x in result.items] == [(None, None), ("checked", None)]


def test_a_withdrawn_finding_cannot_leak_via_progress_or_a_broad_note():
    snap, entries = papers()
    a, b = snap.findings
    current = snap.model_copy(update={"findings": (a.model_copy(update={"review": True, "checked": False}),)})
    result = compare(current, entries, snap)
    assert result.removed == 1 and result.sources_removed == 0
    assert result.items[0].hold == "review" and len(result.items) == 1
    assert b.text not in result.model_dump_json() and a.text not in result.model_dump_json()


def test_version_change_with_no_revision_still_holds_the_direct_and_linked_findings():
    snap, entries = papers()
    head = uuid4()
    old = entries[1].material.groups[0].source
    update = NewVersion(version_id=old.version_id, sequence=1, latest_sequence=2)
    new_entries = (entries[0], entries[1].model_copy(update={"updates": (update,)}), entries[2])
    report = summarize(snap, new_entries, head, (head, datetime.now(UTC), snap))
    assert report.marked_here
    assert [(x.change, x.hold) for x in report.items] == [(None, "related"), (None, "version")]
    # One additional association does not make a relation recursively invalid.
    a, b = snap.findings
    on_c = SavedFinding(
        origin=a.relates[-1], role="record", text="A separate fact", checked=True, relates=(a.origin,)
    )
    extended = snap.model_copy(update={"findings": (*snap.findings, on_c)})
    assert compare(extended, new_entries, snap).items[-1].hold is None


def test_source_and_comparison_changes_do_not_manufacture_new_findings():
    snap, entries = papers()
    pin = snap.pins[0]
    chosen = pin.model_copy(update={"roles": (ChosenRow(label="T2", kind="condition"),)})
    earlier = snap.model_copy(update={"pins": (chosen, snap.pins[1]), "findings": (snap.findings[1],)})
    current = snap.model_copy(update={"findings": earlier.findings})
    forward = compare(current, entries, earlier)
    assert (forward.sources_added, forward.sources_removed, forward.basis_changed) == (1, 0, 1)
    assert forward.items[0].change is None
    assert compare(earlier, entries[:2], current).sources_removed == 1
    with pytest.raises(HTTPException, match="research_history_invalid"):
        compare(snap, entries[:1], earlier)


def test_progress_only_accepts_a_revision_id():
    with pytest.raises(ValidationError):
        MarkProgress.model_validate({"revision_id": str(uuid4()), "checked": True})
