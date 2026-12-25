"""Scoped body evidence may be stronger than a partial heading match."""

import pytest
from test_reading_comparison import compare, heading
from test_reading_desk import doc

from citeweave.briefing.passages import _common_subject, _matching

FACILITY = [
    heading("场馆开放时间"),
    "展厅的开放时间为每天 9 时至 17 时。",
    heading("其他服务"),
]
EARLY = [*FACILITY, "智能储物柜开放时间待定。"]
LATER = [*FACILITY, "智能储物柜通过试运行，现已全天开放。"]


@pytest.mark.parametrize("flip", [True, False])
@pytest.mark.parametrize("question", ["储物柜的开放时间定了吗？", "智能储物柜后来开放了吗？"])
def test_repeated_subject_is_not_the_host_building(flip, question):
    inputs = (LATER, EARLY) if flip else (EARLY, LATER)
    r = compare(*inputs, question)
    result = r.reading
    assert result.focus.topic in ("储物柜", "智能储物柜")
    by = {e.label: e.text for e in r.excerpts}
    assert [by[c.quotes[0]] for c in result.claims] == [x[-1] for x in inputs]
    assert all("展厅" not in by[c.quotes[0]] for c in result.claims)


def test_literal_heading_and_subject_inside_original_section_keep_scope():
    for q in ("场馆开放时间是几点？", "开放时间是什么？"):
        r = compare(EARLY, LATER, q)
        assert r.reading.focus.topic == "场馆开放时间"
        assert all("展厅" in e.text for e in r.excerpts if e.label in {c.quotes[0] for c in r.reading.claims})
    d = doc([heading("行李托运"), "托运最多可带 2 件行李。"], kind="UNCLASSIFIED")
    assert _matching("托运最多几件？", (d, d))[0] == "行李托运"


def test_inserted_words_do_not_exclude_one_side_or_join_clauses():
    a = [heading("票务"), "每周日下午举行手工体验课。"]
    b = [heading("安排"), "每周日下午的手工体验课将暂停。"]
    r = compare(a, b, "那周日下午的手工体验课还能去吗？")
    assert r.reading.focus.topic == "手工体验课"
    assert len(r.reading.claims) == 2
    valid = doc(["我需要完整的施工许可证编号。"], kind="UNCLASSIFIED")
    split = doc(["首先请明确施工许可的用途。", "营业许可证在大厅办理。"], kind="UNCLASSIFIED")
    words = {"施工", "工许", "许可", "可证"}
    assert not _common_subject(["施工许可证"], [words, words], (valid, split), "")


@pytest.mark.parametrize("flags", [{"table": True}, {"eligible": False}, {"boundary": True}, {"level": 1}])
def test_hidden_or_non_body_text_cannot_nominate_a_common_subject(flags):
    d = doc(EARLY, kind="UNCLASSIFIED")
    other = doc([*FACILITY, ("智能储物柜已经开通。", flags)], kind="UNCLASSIFIED")
    words = {"智能", "能储", "储物", "物柜"}
    assert not _common_subject(["智能储物柜"], [words, words], (d, other), "场馆开放时间")


def test_equal_subjects_have_no_automatic_winner():
    d = doc(["行李柜与停车位均在预约范围。"], kind="UNCLASSIFIED")
    pairs = {"行李", "李柜", "停车", "车位"}
    assert not _common_subject(["行李柜", "停车位"], [pairs, pairs], (d, d), "")
