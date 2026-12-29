"""Source identity and reading choices. No network, model or database required."""

from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_desk import sample

from citeweave.briefing.contract import CellAddress, Reference
from citeweave.briefing.research_api import _comparisons, _edit, _marker_ok
from citeweave.briefing.research_contract import (
    Collected,
    Cursor,
    EvidenceGroup,
    Original,
    Pin,
    ResearchMaterial,
    ResearchTopic,
    TopicState,
    UpdateTopic,
)
from citeweave.briefing.research_evidence import rectangle, selection_hash
from citeweave.briefing.sources import Document, Unit


def matrix():
    frame = "f" * 64
    rows = ((None, "Juniper", "Reed"), ("Load", "6", "3"), ("Delay", "22", "21"))
    units = []
    for i, row in enumerate(rows, 1):
        for j, t in enumerate(row, 1):
            if t is not None:
                n = len(units)
                units.append(
                    Unit(
                        n, f"{i}.{j}", t, "sample", table=True, cell=CellAddress(row=i, column=j, frame=frame)
                    )
                )
    return Document(sample(), tuple(units)), frame


def test_empty_corner_keeps_the_three_physical_columns():
    doc, frame = matrix()
    matrix1 = rectangle(doc, frame)
    assert [[x and x.text for x in row] for row in matrix1] == [
        [None, "Juniper", "Reed"],
        ["Load", "6", "3"],
        ["Delay", "22", "21"],
    ]
    assert matrix1[0][1].cell.column == 2
    assert rectangle(replace(doc, units=doc.units[::-1]), frame) == matrix1


@pytest.mark.parametrize(
    "bad", ["column", "row", "numeric", "duplicate", "ineligible", "gap", "overflow", "short", "mixed"]
)
def test_unreadable_matrix_never_gets_a_partial_projection(bad):
    doc, frame = matrix()
    units = list(doc.units)
    if bad == "column":
        units[0] = replace(units[0], text=" REED ")
    if bad == "row":
        units[2] = replace(units[2], text="Ｄｅｌａｙ")
    if bad == "numeric":
        units[0] = replace(units[0], text="10")
    if bad == "duplicate":
        units.append(units[3])
    if bad == "ineligible":
        units[4] = replace(units[4], eligible=False)
    if bad == "gap":
        units.pop(5)
    if bad == "overflow":
        units[-1] = replace(units[-1], cell=CellAddress(frame=frame, row=250, column=2))
    if bad == "short":
        units = units[:-3]
    if bad == "mixed":
        units[-1] = replace(units[-1], cell=CellAddress(frame="3" * 64, row=3, column=3))
    assert rectangle(replace(doc, units=tuple(units)), frame) == ()


def example():
    doc, frame = matrix()
    s = doc.source

    def item(x):
        return Original(
            ref=Reference(
                label="T" + str(x.pos),
                version_id=s.version_id,
                ordinal=x.pos,
                block_id=x.block_id,
                location=x.location,
                section="",
                evidence_ids=(uuid4(),),
                text_sha256=sha256(x.text.encode()).hexdigest(),
                cell=x.cell,
            ),
            text=x.text,
        )

    originals = tuple(map(item, doc.units))
    ids = tuple(x.ref.label for x in originals)
    kb, reading, pin = (uuid4() for _ in range(3))
    g = EvidenceGroup(
        key="sheet",
        title="times",
        role="sheet",
        source=s,
        labels=ids,
        cells=tuple(tuple("T" + str(x.pos) if x else None for x in row) for row in rectangle(doc, frame)),
    )
    code = selection_hash(reading, (g,), originals)
    material = ResearchMaterial(
        kb_id=kb,
        reading_id=reading,
        title="fixture",
        question="Can I compare?",
        groups=(g,),
        originals=originals,
        evidence_digest=code,
    )
    snap = TopicState(
        title="Delays",
        pins=(
            Pin(
                kb_id=kb,
                reading_id=reading,
                id=pin,
                slots=("sheet",),
                reading_hash="1" * 64,
                evidence_hash=code,
            ),
        ),
        marker=Cursor(pin_id=pin, label="T5"),
    )
    view = ResearchTopic(
        topic_id=pin,
        revision_id=pin,
        title=snap.title,
        pins=1,
        updated=datetime.now(UTC),
        entries=(Collected(id=pin, roles=(), material=material, updates=()),),
        note=None,
        marker=snap.marker,
        changed=False,
    )
    return snap, view


def edit(s, v, **data):
    action = UpdateTopic.model_validate(
        dict(operation_id=uuid4(), expected=v.revision_id, change=data)
    ).change
    return _edit(s, action, v)


def test_note_binds_fields_but_bookmark_does_not_change_a_conclusion():
    s, v = example()
    old = edit(s, v, kind="note", checked=True, text="My own conclusion.")
    new = edit(old, v, kind="bookmark", pin_id=v.topic_id, label="T3")
    assert new.note == old.note and new.marker != old.marker
    assert _marker_ok(new.marker, list(v.entries)) and _comparisons(new.pins) == old.note.comparison_hash
    new = edit(new, v, kind="row", pin_id=v.topic_id, label="T2", role="condition")
    assert _comparisons(new.pins) != old.note.comparison_hash
    assert new.note == old.note
    again = edit(new, v, kind="row", pin_id=v.topic_id, label="T2", role=None)
    assert _comparisons(again.pins) == old.note.comparison_hash
    assert edit(again, v, kind="clear_note").note is None


@pytest.mark.parametrize("label", ["T0", "T7", "T3", "T9"])
def test_measurement_or_header_is_not_a_field(label):
    s, v = example()
    with pytest.raises(HTTPException):
        edit(s, v, kind="row", pin_id=v.topic_id, label=label, role="metric")


def test_old_marker_cannot_be_swapped_and_last_pin_is_retained():
    s, v = example()
    for pid, label in [(uuid4(), "T0"), (v.topic_id, "T10")]:
        with pytest.raises(HTTPException):
            edit(s, v, kind="bookmark", pin_id=pid, label=label)
    with pytest.raises(HTTPException):
        edit(s, v, kind="remove", pin_id=v.topic_id)
    with pytest.raises(ValidationError):
        edit(s, v, kind="note", text="check", checked="true")
    with pytest.raises(ValidationError):
        edit(s, v, kind="note", text="hidden\u202e", checked=True)
    with pytest.raises(ValidationError):
        edit(s, v, kind="note", text="ok", checked=True, slots=["T1"])
    with pytest.raises(ValidationError):
        edit(
            s,
            v,
            kind="pin",
            slots=["a", "a"],
            title="new",
            reading_id=uuid4(),
            kb_id=uuid4(),
            evidence_digest="f" * 64,
        )
