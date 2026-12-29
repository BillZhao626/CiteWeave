"""Selected preconditions and safe arithmetic for explicitly scoped table comparisons."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_grouped_tables import matrix_markup
from test_reading_study import compare, fixture, place, request, scalar

from citeweave.briefing import study
from citeweave.briefing.study_contract import StudyBasis, StudyChoice
from citeweave.briefing.study_tables import parse


def checked(req, conditions=()):
    return req.model_copy(
        update={
            "study": StudyChoice.model_validate(
                {**req.study.model_dump(), "basis": {"method": "basis-v1", "conditions": conditions}}
            )
        }
    )


@pytest.mark.parametrize("element", ["<w:br/>", '<w:br w:type="textWrapping"/>', "<w:cr/>"])
def test_manual_line_break_replays_exactly_without_fusing_two_numbers(element):
    d, loc, xml = fixture(matrix_markup().replace("8.50", f"8</w:t>{element}<w:t>.50"))
    original = next(i for i, u in enumerate(d.units) if u.text == "8.50")

    def source(value):
        text = list(d.units)
        text[original] = replace(text[original], text=value)
        return replace(d, units=tuple(text))

    def match(doc, enabled):
        (grid,) = parse(xml, loc, doc, line_breaks=enabled)
        return grid.rows[3][1]

    justified = source("8\n.50")
    assert match(justified, False).held and match(d, True).held
    assert match(justified, True).blocks == (original,)
    (t,) = parse(xml, loc, justified, line_breaks=True)
    _, _, proof = compare(justified, t, checked(request(place(d, 5), place(d, 4), (2,), True)))
    p = proof.rows[1]
    assert p.baseline.value.text == "8\n.50" and not p.change and not p.percent and p.reason


@pytest.mark.parametrize(
    "element",
    [
        '<w:br w:type="page"/>',
        '<w:br w:type="column"/>',
        '<w:br w:clear="all"/>',
        '<w:br junk="x"/>',
        '<w:cr w:type="textWrapping"/>',
        "<w:br><w:t/></w:br>",
        "<w:delText>z</w:delText><w:br/>",
        "<w:br/><w:tab/>",
        "<w:br/><w:fldChar/>",
        "<w:br/><w:vanish/>",
        "<w:br/><w:strike/>",
        '<w:br/><w:vertAlign w:val="superscript"/>',
        '<w:br/><w:sym w:char="F0A0"/>',
    ],
)
def test_wrapping_is_not_general_markup_permission(element):
    d, loc, xml = fixture(matrix_markup().replace("Ash", f"A</w:t>{element}<w:t>sh"))
    u = tuple(replace(x, text="A\nsh") if x.text == "Ash" else x for x in d.units)
    (t,) = parse(xml, loc, replace(d, units=u), line_breaks=True)
    assert t.rows[1][1].held and not t.rows[1][1].blocks


def test_old_and_new_record_profiles_are_reproducible_and_decisions_are_not_sources():
    d, loc, xml = fixture()
    (t,) = parse(xml, loc, d)
    req = request(place(d, 5), place(d, 3), (2, 3), True)
    _, old, p = compare(d, t, req)
    v = checked(req, [1])
    _, new, proof = compare(d, t, v)
    assert old.wanted == new.wanted and p.rows == proof.rows
    assert "basis" not in req.study.model_dump()
    assert "basis" not in t.preview(d).model_dump()
    assert p.method == "word-records-v1" and proof.method == "word-records-v2"
    assert "前提" not in old.guidance
    assert "1 项原文不同" in new.guidance and "差异" in new.guidance
    assert new.wanted == compare(d, t, checked(req))[1].wanted
    assert proof.labels_for(v.study, d.source.version_id) == p.labels_for(req.study, d.source.version_id)
    with pytest.raises(HTTPException, match="study_condition_missing"):
        compare(d, t, checked(req, (4,)))
    with pytest.raises(ValidationError):
        checked(req, (2,))


@pytest.mark.parametrize("v", [[True], [0], [1, 1], [1, 3, 2], ["2"], [129], list(range(1, 10))])
def test_no_stale_or_ambiguous_basis_fields(v):
    with pytest.raises(ValidationError):
        StudyBasis(method="basis-v1", conditions=v)


def test_cross_document_basis_does_not_manufacture_missing_columns():
    a, left = scalar([("Format", "A"), ("Rate", "high"), ("Rate", "low")])
    b, right = scalar([("Rate", "high"), ("Format", "A"), ("Rate", "low")])
    req = checked(request(place(a, 2, 0, "col"), place(b, 2, 0, "col")), (1, 2))
    _, p, result = study.compare(
        (a, b),
        {(a.source.version_id, 1): left, (b.source.version_id, 1): right},
        req,
        uuid4(),
        publishing=True,
    )
    assert result.rows[0].match == "same" and result.rows[0].baseline.position == 2
    assert result.rows[1].match == "unpaired" and result.rows[1].baseline is None
    assert "1 项原文相同" in p.guidance and "1 项需核对" in p.guidance
    assert all(not x.change for x in result.rows)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Rate (kbit/s)", "Rate (Mbit/s)"),
        ("Power [dBm]", "Limit [dBm]"),
        ("Efficiency (%)", "Yield (%)"),
        ("load", "voltage"),
        ("A (°C)", "B (°F)"),
    ],
)
def test_distinct_effects_must_not_be_subtracted_for_a_shared_scenario(a, b):
    d, t = scalar([(None, a, b), ("Indoor", "20", "10")])
    req = request(place(d, 2, 1, "col"), place(d, 3, 1, "col"), (2,), True)
    # Replay old immutable arithmetic for authenticated historical reads only.
    assert compare(d, t, req)[2].rows[0].percent == "+100.00%"
    with pytest.raises(HTTPException, match="study_scale_unclear"):
        study.compare((d,), {(d.source.version_id, 1): t}, req, uuid4(), publishing=True)
    x = compare(d, t, checked(req))[2].rows[0]
    assert x.subject.value.text == "20" and x.baseline.value.text == "10"
    assert x.reason and not x.change and not x.percent


@pytest.mark.parametrize(
    ("field", "expected", "pct"),
    [
        ("Quality\n(%)", "+10 个百分点", "+100.00%"),
        ("Power [dBm]", "+10", None),
        ("Gain (dB)", "+10", None),
        ("Area [m²]", "+10", "+100.00%"),
        ("Reliability at 5% loss", None, None),
    ],
)
def test_shared_metric_and_actual_scale_bound_the_change(field, expected, pct):
    d, t = scalar([("Setup", "A", "B"), ("Point", field, field), ("trial one", "20", "10")])
    req = checked(request(place(d, 2, 2, "col"), place(d, 3, 2, "col"), (3,), True))
    x = compare(d, t, req)[2].rows[0]
    assert (x.change, x.percent) == (expected, pct)
    assert x.reason or x.change


def corner_profile(req):
    return req.model_copy(
        update={"study": req.study.model_copy(update={"basis": StudyBasis(method="basis-v2", conditions=())})}
    )


def test_corner_is_physical_evidence_not_a_guess_about_what_it_describes():
    d, t = scalar([("Run", "Alpha", "Beta"), ("Span (ms)", "2", "0.5")])
    r = request(place(d, 2, 1, "col"), place(d, 3, 1, "col"), (2,))
    _, first, old = compare(d, t, checked(r))
    assert not old.corners and "corners" not in old.model_dump()
    now = corner_profile(r)
    _, plan, proof = compare(d, t, now)
    assert all(plan.wanted[x] == label for x, label in first.wanted.items())
    assert len(proof.corners) == 1
    c = proof.corners[0]
    assert c.heading.text == "Run" and c.table == 1
    assert c.heading.labels == (plan.wanted[(d.source.version_id, 0)],)
    assert c.heading.labels[0] in proof.labels_for(now.study, d.source.version_id)
    assert "左上方" in plan.guidance and "「Span (ms)」这一行" in plan.guidance
    assert "「Alpha」为 2" in plan.guidance and "「Beta」为 0.5" in plan.guidance
    assert "前者减后者为 +1.5" in plan.guidance
    assert old.rows == proof.rows
    assert not any("Run" in x.heading.text for x in (proof.rows[0].subject, proof.rows[0].baseline))


def test_tiered_columns_carry_axis_values_without_replacing_a_shared_metric():
    d, t = scalar(
        [(None, "Alpha", "Beta"), ("Test point (m)", "Speed\n(m/s)", "Speed\n(m/s)"), ("3", "6", "1")]
    )
    r = corner_profile(request(place(d, 2, 2, "col"), place(d, 3, 2, "col"), (3,)))
    _, plan, p = compare(d, t, r)
    assert p.corners[0].heading.text == "Test point (m)"
    assert "「3」这一行" in plan.guidance and "Speed (m/s)" in plan.guidance and "3 +5" not in plan.guidance
    assert "前者减后者为 +5" in plan.guidance
    tainted = replace(t, rows=(t.rows[0], (replace(t.rows[1][0], held=True), *t.rows[1][1:]), t.rows[2]))
    assert not compare(d, tainted, r)[2].corners
    shared = replace(t, rows=(t.rows[0], (replace(t.rows[1][0], span=2), *t.rows[1][1:]), t.rows[2]))
    assert not compare(d, shared, r)[2].corners


def test_top_left_is_bound_per_source_and_row_mode_does_not_duplicate_it():
    d, t = scalar([("first", "A"), ("s1", "x"), ("s2", "y")])
    e, u = scalar([("second", "B"), ("s1", "x"), ("s2", "z")])
    r = corner_profile(request(place(d, 2, 1, "col"), place(e, 2, 1, "col")))
    _, _, p = study.compare((d, e), {(d.source.version_id, 1): t, (e.source.version_id, 1): u}, r, uuid4())
    assert [c.heading.text for c in p.corners] == ["first", "second"]
    assert not set(p.labels_for(r.study, d.source.version_id)) & set(
        p.labels_for(r.study, e.source.version_id)
    )
    assert not compare(d, t, corner_profile(request(place(d, 2, 1), place(d, 3, 1))))[2].corners


@pytest.mark.parametrize("tag", ["[23]", "[1–3]", "[1, 3]"])
def test_paper_references_are_not_scale_annotations(tag):
    d, t = scalar([("Parameters", "A", "B"), (f"Trial {tag}", "20", "10")])
    r = request(place(d, 2, 1, "col"), place(d, 3, 1, "col"), (2,), True)
    old = checked(r)
    assert compare(d, t, old)[2].rows[0].percent == "+100.00%"
    for request_v1 in (r, old):
        with pytest.raises(HTTPException, match="study_scale_unclear"):
            study.compare((d,), {(d.source.version_id, 1): t}, request_v1, uuid4(), publishing=True)
    new = compare(d, t, corner_profile(r))[2].rows[0]
    assert new.reason and not new.change and not new.percent


def test_without_a_corner_the_summary_still_separates_numeric_points_and_deltas():
    d, t = scalar([(None, "A", "B"), (None, "Rate [Mbps]", "Rate [Mbps]"), ("5.1", "20", "10")])
    req = request(place(d, 2, 2, "col"), place(d, 3, 2, "col"), (3,))
    _, plan, p = compare(d, t, corner_profile(req))
    assert p.rows[0].change == "+10"
    assert "第 3 行（5.1）的差值为 +10" in plan.guidance
