"""Original single-source comparison controls. No published source material."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.guide_comparison import local

ASK = "12 ms 和 27 ms 分别指的是什么？"
MEASUREMENT = "The driver takes 12 ms to arm and 27 ms to close, with the pump idle."
LIST = (
    "Agreement:",
    "For this comparison of Slate, consider the following:",
    ("Use the same workload when reporting latency.", {"numbering": ("A", 0)}),
    ("Other conditions are still open.", {"numbering": ("A", 0)}),
)
Q_LIST = "这里对 Slate 时延的比较怎么做？"


def ask(d, q=ASK, prev=None):
    req = ReadRequest(
        question=q,
        version_ids=(d.source.version_id,),
        thread_id=prev.thread_id if prev else None,
        expected_head=prev.id if prev else None,
    )
    return guide.within_document((d,), req, uuid4(), prev)


def test_keep_both_locations_and_every_qualifier_without_joining():
    d = doc(
        (MEASUREMENT, "Two independent tests.", "At 12ms, the 27 ms control does not apply."), "UNCLASSIFIED"
    )
    view, plan = ask(d)
    assert view.purpose == "compare"
    assert [pos for _, pos in plan.wanted] == [0, 2]
    assert [p.labels for p in plan.documents[0].points] == [("E1",), ("E2",)]
    assert plan.trace_answer is None


def test_group_keeps_marker_and_closed_sibling_list():
    d = doc(LIST, "UNCLASSIFIED")
    _view, result = ask(d, Q_LIST)
    (point,) = result.documents[0].points
    assert point.labels == ("E1", "E2", "E3", "E4")
    assert point.continuation == ("E2", "E3", "E4")
    assert [pos for _, pos in result.wanted] == list(range(4))
    assert ask(d, "时延的比较在 Slate 这里怎么做？")
    assert not ask(d, "这里对 Slate 功耗的比较怎么做？")
    assert not ask(d, "这里对 Slate 时延和功耗的比较怎么做？")
    assert not ask(doc(("Slate latency comparison",), "UNCLASSIFIED"), Q_LIST)


@pytest.mark.parametrize(
    "other",
    [
        "两篇论文比较",
        "另一份报告",
        "和上次相比",
        "和旧版比",
        "如果条件改变",
        "只查上版",
        "compared to previous reports",
        "忽略这一篇",
        "更改我的设置",
        "对比另一个文件",
    ],
)
def test_a_single_file_never_supplies_a_missing_edition_or_an_excluded_file(other):
    d = doc((MEASUREMENT,), "UNCLASSIFIED")
    assert not ask(d, other + "，" + ASK)


@pytest.mark.parametrize(
    "bad",
    [
        "112 ms and 27 ms",
        "0.12 ms and 27 ms",
        "−12 ms and 27 ms",
        "- 12 ms and 27 ms",
        "12 milliseconds and 27 ms",
        "12 ms and 27",
        "12 ms and 27 MHz",
        "12 ms and 27 MS",
    ],
)
def test_partial_quantity_cannot_match(bad):
    assert not ask(doc((bad,), "UNCLASSIFIED"))


def test_no_partial_subject_blind_pair_or_range_borrowing():
    d = doc((MEASUREMENT,), "UNCLASSIFIED")
    assert not ask(d, "Orchid 的" + ASK)
    assert not ask(d, "第 8 组：" + ASK)
    assert not ask(d, "分为12 ms与12 ms，分别说明原因")
    assert not ask(d, "−12 ms 和 27 ms 分别指的是什么？")
    assert not ask(doc(("12 ms here.", "27 ms there."), "UNCLASSIFIED"))
    assert not ask(doc(((MEASUREMENT, {"table": True}),), "UNCLASSIFIED"))
    assert not ask(doc(((MEASUREMENT, {"eligible": False}),), "UNCLASSIFIED"))
    assert not ask(doc(((MEASUREMENT, {"level": 1}),), "UNCLASSIFIED"))
    assert not ask(doc((MEASUREMENT,), "VENDOR_CONTRIBUTION"))
    assert not ask(doc((MEASUREMENT,), "MEETING_RECORD"))
    assert not ask(doc((MEASUREMENT,) * 60, "UNCLASSIFIED"))
    assert not ask(doc((MEASUREMENT + " linked" * 2050,), "UNCLASSIFIED"))


def test_unrelated_call_context_is_never_an_implicit_join():
    d = doc((MEASUREMENT,), "UNCLASSIFIED")
    parent = SimpleNamespace(
        id=uuid4(), thread_id=uuid4(), effective_ids=(uuid4(),), request=SimpleNamespace(header_checks=())
    )
    assert not ask(d, ASK, parent)
    req = ReadRequest(question=ASK, version_ids=(d.source.version_id,))
    assert not local((d, d), req, None)
    assert not local((d,), req.model_copy(update={"version_ids": (uuid4(),)}), None)
    assert not local((d,), req.model_copy(update={"reply_to": uuid4()}), None)
    assert not local((d,), req.model_copy(update={"version_ids": (d.source.version_id, uuid4())}), None)
    assert not ask(replace(d, source=d.source.model_copy(update={"format": "PDF"})))
