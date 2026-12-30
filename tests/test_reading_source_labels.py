"""A reading caption should not assert an ownership relation between tags."""

from uuid import uuid4

from test_reading_desk import doc

from citeweave.briefing.compose import compose
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route


def compare(rows, ask, kind="UNCLASSIFIED"):
    d = doc(rows, kind)
    req = ReadRequest(question=ask, version_ids=(d.source.version_id,))
    focus, issue = route(req, uuid4(), None, linked=True)
    first = compose((d,), focus, issue, question=ask)
    last = compose((d,), focus, issue, question=ask, source_labels=True)
    assert first.wanted == last.wanted and first.wanted
    assert (first.title, first.guidance) == (last.title, last.guidance)
    a, b = first.documents[0], last.documents[0]
    assert a.source == b.source and a.found == b.found and a.points
    for old, new in zip(a.points, b.points, strict=True):
        assert old.model_copy(update={"summary": new.summary}) == new
    return a.points[0].summary, b.points[0].summary


def test_use_measured_spelling_without_attaching_it_to_a_different_entity():
    body = "The aperture closes after 19 ms on the timing rig. A separate INU team reported 40 dB in a different test."
    _, caption = compare((body,), "这里的 19 ms 是什么意思？")
    assert caption == "para-0 · 19 ms"


def test_use_an_already_cited_section_title_not_an_inferred_relation():
    rows = (
        ("Sensor layout", {"level": 1}),
        "The DCR was connected to an FG16 unit. A second unit reached 30 dB at the receiver.",
    )
    _, caption = compare(rows, "DCR 的说明是什么？")
    assert caption == "para-1 · Sensor layout"
    before, after = compare(rows, "DCR 的说明是什么？", "MEETING_RECORD")
    assert before == after


def test_unit_substring_is_not_a_measurement_caption():
    body = "A linear stage at 5 dBm was used before switching to an unrelated DCR on a spare channel."
    _, caption = compare((body,), "DCR 的接线是怎样的？")
    assert caption == "para-0"
