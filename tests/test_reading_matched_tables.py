"""Explicit matching across separate, independently selected Word tables."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_study import place, request, scalar

from citeweave.briefing import study
from citeweave.briefing.study_contract import StudyBasis, StudyChoice, StudyRecords


def pair(a, b, axis="col", positions=(2, 2)):
    left, lt = scalar(a)
    r, rt = scalar(b)
    base = request(place(left, positions[0], 1, axis), place(r, positions[1], 1, axis))
    choice = base.study.model_copy(update={"basis": StudyBasis(method="basis-v2", conditions=())})
    return (
        (left, r),
        {(left.source.version_id, 1): lt, (r.source.version_id, 1): rt},
        base.model_copy(update={"study": choice}),
    )


def select(req, measures, conditions=()):
    choice = StudyChoice.model_validate(
        {
            **req.study.model_dump(),
            "measures": measures,
            "aligned": "matched-v1",
            "basis": {"method": "basis-v2", "conditions": conditions},
        }
    )
    return req.model_copy(update={"study": choice})


def run(docs, tables, req):
    return study.compare(docs, tables, req, uuid4(), publishing=True)


@pytest.mark.parametrize(
    ("a", "b", "axis", "indices", "expected"),
    [
        (
            [("Route", "Distance (km)", "Time (s)"), ("North", "8.50", "95")],
            [("Route", "Time (s)", "Distance (km)"), ("South", "90", "8.78")],
            "row",
            [(2, 3), (3, 2)],
            ["-0.28 km", "+5 s"],
        ),
        (
            [("Metric", "After"), ("Pressure [kPa]", "0.000000001"), ("Length (mm)", "200")],
            [("Metric", "Before"), ("Length (mm)", "196.1"), ("Pressure [kPa]", "0.000000003")],
            "col",
            [(2, 3), (3, 2)],
            ["-0.000000002 kPa", "+3.9 mm"],
        ),
        (
            [
                ("Reading", "Radio"),
                ("Power (mW)", "2.5"),
                ("Throughput (Mbit/s)", "28.4"),
                ("Clock (MHz)", "4"),
            ],
            [
                ("Reading", "Bench"),
                ("Clock (MHz)", "9"),
                ("Power (mW)", "3.0"),
                ("Throughput (Mbit/s)", "26.0"),
            ],
            "col",
            [(2, 3), (3, 4), (4, 2)],
            ["-0.5 mW", "+2.4 Mbit/s", "-5 MHz"],
        ),
    ],
)
def test_bidirectional_alignment_is_invariant_to_lane_order(a, b, axis, indices, expected):
    for flip in (False, True):
        docs, tables, r = pair(b, a, axis) if flip else pair(a, b, axis)
        pairs = (
            {
                (j, i): e.translate(str.maketrans("+-", "-+"))
                for (i, j), e in zip(indices, expected, strict=True)
            }
            if flip
            else dict(zip(indices, expected, strict=True))
        )
        offers = study.matches(docs, tables, r.study)
        assert [(o.subject_position, o.baseline_position) for o in offers] == sorted(pairs)
        _, old, prior = run(docs, tables, r)
        assert prior.method == "word-records-v2"
        assert not any(row.change for row in prior.rows)
        assert not any("aligned" in v.model_dump() for v in (r.study, prior))
        req = select(r, [o.subject_position for o in offers])
        _, p, result = run(docs, tables, req)
        assert result.method == "word-records-v3"
        assert p.wanted == old.wanted and result.corners == prior.corners
        assert {
            (row.subject.position, row.baseline.position): row.change for row in result.rows if row.change
        } == pairs
        assert all(row.percent is None for row in result.rows)
        assert "不能据此排名" in p.guidance
        assert study.compare(docs, tables, req, uuid4())[2] == result


def test_adverse_condition_and_percentage_points_not_relative_percentage():
    docs, tables, r = pair(
        [("项目", "组一"), ("湿度", "干燥"), ("占比（%）", "62.45")],
        [("项目", "组二"), ("占比（%）", "61.8"), ("湿度", "潮湿")],
    )
    _, p, z = run(docs, tables, select(r, [3], [2]))
    assert z.rows[1].change == "+0.65 个百分点"
    assert z.rows[0].match == "different"
    assert all(t in p.guidance for t in ("干燥", "潮湿", "占比（%）", "差值 +0.65 个百分点", "无法确认"))
    # Editing an offer or removing the marker cannot change the input contract.
    q = select(r, [3]).study.model_dump()
    for patch in [
        {"heading": "fake"},
        {"measures": [3, 3]},
        {"baseline_position": 3},
        {"relative": True},
        {"unit": "%", "subject_value": "9"},
        {"measures": []},
        {"measures": [3, 2]},
        {"aligned": None},
        {"aligned": "other"},
        {"basis": None},
        {"basis": {"method": "basis-v1", "conditions": []}},
        {"basis": {"method": "basis-v2", "conditions": [3]}},
        {"baseline": {**q["baseline"], "headers": 2}},
        {"baseline": {**q["baseline"], "axis": "row"}},
        {"baseline": {**q["subject"], "position": 3}},
    ]:
        with pytest.raises(ValidationError):
            StudyChoice.model_validate({**q, **patch})
    with pytest.raises(ValidationError):
        StudyRecords.model_validate(q)


@pytest.mark.parametrize(
    ("label", "other", "operand", "title"),
    [
        ("Rate (Mb/s)", None, "1", "First"),
        ("Setting (ID)", None, "1", "First"),
        ("Setting [3]", None, "1", "First"),
        ("Time (s) (ms)", None, "1", "First"),
        ("Level (dB)", None, "1", "First"),
        ("Level (pH)", None, "1", "First"),
        ("Latency (ms)", None, "1", "Test s"),
        ("Latency (ms)", None, "1", "Test (kHz)"),
        ("Latency (ms)", None, "1", "Test ×1000"),
        ("Latency (ms)", None, "1%", "First"),
        ("Latency (ms)", None, "1-2", "First"),
        ("Latency (ms)", None, None, "First"),
        ("Latency (ms)", None, "1\n2", "First"),
        ("Latency (ms)", None, "1.0000000001", "First"),
        ("Latency (ms)", None, "9999999999999", "First"),
        ("Latency (ms)", "Latency (s)", "1", "First"),
        ("Latency (ms)", "Latency (MS)", "1", "First"),
        ("Latency (ms)", "latency (ms)", "1", "First"),
        ("Frequency (MHz)", "Frequency (mHz)", "1", "First"),
        ("Share (%)", None, "11%", "First"),
        ("Share (%)", None, "1％", "First"),
        ("Share % (%)", None, "1", "First"),
        ("Loss [2] (ms)", None, "1", "First"),
        ("Power dB (W)", None, "1", "First"),
        ("Time", None, "1", "First"),
        ("(ms)", None, "1", "First"),
        ("Time (ms]", None, "1", "First"),
    ],
)
def test_not_offered_also_refused_on_direct_submission(label, other, operand, title):
    docs, tables, r = pair(
        [("Field", title), (label, operand), ("Other", "x")],
        [("Field", "Second"), (other or label, "15%" if operand and operand.endswith("%") else "15")],
    )
    assert study.matches(docs, tables, r.study) == []
    with pytest.raises(HTTPException, match="study_matches_changed"):
        run(docs, tables, select(r, [2]))
    assert all(row.change is None for row in run(docs, tables, r)[2].rows)


@pytest.mark.parametrize("which", [0, 1])
def test_repeated_hidden_and_merged_fields_on_either_side_hold_arithmetic(which):
    row = [("Metric", "Report"), ("Delay (ms)", "5"), ("Mode", "Dry")]
    for changed in (row + [row[1]], [("Other", "Report"), *row[1:]]):
        docs, tables, r = pair(*((row, changed) if which else (changed, row)))
        assert not study.matches(docs, tables, r.study)
        with pytest.raises(HTTPException, match="study_matches_changed"):
            run(docs, tables, select(r, [2]))
    docs, tables, r = pair(row, row)
    k = list(tables)[which]
    t = tables[k]
    for cell in [replace(t.rows[1][0], span=2), replace(t.rows[1][0], held=True), t.rows[0][0]]:
        other = replace(t, rows=(t.rows[0], (cell, t.rows[1][1]), t.rows[2]))
        if cell.span != 1 or cell.row == 1:
            rejection = "study_split_header" if cell.row == 1 else "study_shared_heading"
            with pytest.raises(HTTPException, match=rejection):
                study.matches(docs, {**tables, k: other}, r.study)
            with pytest.raises(HTTPException, match=rejection):
                run(docs, {**tables, k: other}, select(r, [2]))
            continue
        assert not study.matches(docs, {**tables, k: other}, r.study)
        with pytest.raises(HTTPException, match="study_matches_changed"):
            run(docs, {**tables, k: other}, select(r, [2]))
