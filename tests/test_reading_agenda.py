"""Locally written minutes. The proposal and its outcome are separate statements."""

from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing.agenda import agenda, kind
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.meeting import meeting_plan

OPENING = ["日期：2026年8月3日", "会议主持：资料组", "议题："]
LINES = [
    "1、地图发行计划 -- 编辑部",
    "会议纪要：",
    "一、3.12 线路图选色：",
    "1、同意保留灰色底图。",
    "2、图例大小需要细化。",
    "二、3.14 版本线路图：",
    "1、建议改成白色。",
    "2、新标记需要征求读者意见，再进行选择。",
    "2、图例库 -- 运营部",
    "纪要：讨论一致认为不引入第三方资料。",
    "3、路线图在旧设备上的显示 -- 试用组",
]


def paper(lines=None):
    return doc(OPENING + (lines if lines is not None else LINES), kind="UNCLASSIFIED")


def result(q, source=None, allow=True):
    d = source or paper()
    req = ReadRequest(version_ids=(d.source.version_id,), question=q)
    return meeting_plan((d,), req, uuid4(), None, allow_agenda=allow)


def test_no_loss_or_second_numbering_on_nested_minutes():
    a = agenda(paper())
    assert [row.group() for row in a.entries] == [
        (3, 5, 6),
        (3, 5, 7),
        (3, 8, 9),
        (3, 8, 10),
        (11, 12),
        (13,),
    ]
    assert [row.role for row in a.entries] == ["decision", "open", "proposal", "open", "decision", "mention"]
    assert result("帮我总结会议", allow=False) is None
    f, plan = result("帮我总结会议")
    assert f.target == "agenda"
    assert plan.documents[0].points[-1].summary == "仅列议题"
    assert {i for _, i in plan.wanted} == {0, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13}


@pytest.mark.parametrize(
    "q,want",
    [
        ("第1个议题还有哪些没定？", {0, 3, 5, 7, 8, 10}),
        ("第二个议题有哪些记录？", {0, 11, 12}),
        ("议题三讲了什么？", {0, 13}),
        ("第5个议题有哪些记录？", {0}),
        ("3.12 线路图怎么选色？", {0, 3, 5, 6, 7}),
        ("3.18 线路图怎么选色？", {0}),
        ("哪些还在讨论？", {0, 3, 5, 7, 8, 10}),
    ],
)
def test_number_is_the_source_ordinal_and_a_version_cannot_disappear(q, want):
    _, plan = result(q)
    assert {i for _, i in plan.wanted} == want


@pytest.mark.parametrize(
    "q",
    [
        "谁来跟进？",
        "第三个议题由谁负责？",
        "跟上次比，变化是什么？",
        "撤回我的设置。",
        "第二个议题的旧价格是多少？",
    ],
)
def test_specific_limits_are_not_silently_relaxed(q):
    assert result(q) is None


@pytest.mark.parametrize(
    "value,expected",
    [
        ("批准增设夜班。", "decision"),
        ("需要重新讨论出发时间。", "open"),
        ("决定不再征求意见。", "decision"),
        ("是否批准这个选项？", "mention"),
        ("同意这个提议只是设想。", "mention"),
        ("未获批准。", "unapproved"),
        ("建议增加一班。", "proposal"),
        ("讨论改动的风险。", "mention"),
        ("通过查阅文献了解现状。", "mention"),
        ("同意吗？", "mention"),
        ("建议调整，尚未表决。", "open"),
        ("同意增加预算，但会议随后撤回了该决定。", "mention"),
    ],
)
def test_uncommitted_conclusions_remain_visible_without_a_decision_label(value, expected):
    assert kind(value) == expected


@pytest.mark.parametrize(
    "lines",
    [
        ["1、展区", "同意复用模板。"],
        ["1、展区", "同意复用模板。", "3、外场", "讨论雨棚。"],
        ["1、展区", "同意复用模板。", "1、外场", "讨论雨棚。"],
        ["1、展区", "同意复用模板。", ("空白页", {"boundary": True}), "2、外场"],
        ["1、展区", ("同意扩大", {"eligible": False}), "2、外场"],
        ["1、展区", ("同意扩大", {"table": True}), "2、外场"],
        ["1、展区 -- 甲", "2、外场 -- 乙", "3、嘉宾", "决定取消晚宴。"],
    ],
)
def test_uncertain_boundaries_cannot_attach_a_decision_to_the_wrong_topic(lines):
    assert not agenda(paper(lines))


def test_templates_or_alternative_sources_do_not_create_an_agenda():
    for opening in (
        ["日期：2026-02-29", "会议主持：小李", "议题"],
        ["临时会议记录草稿", "议题"],
        ["第三次会议记录", "演练材料（模板）", "议题"],
        ["日期：2026-02-18", "议题"],
    ):
        assert agenda(doc(opening + LINES, kind="UNCLASSIFIED")) is None
    assert not agenda(doc(OPENING + LINES, kind="MEETING_RECORD"))
    assert not agenda(paper(["1、甲", "2、乙", "3、丙", ("x" * 821)]))


def test_outline_coverage_is_bounded_and_disclosed():
    items = [f"议题{i}：审议计划" for i in range(1, 15)]
    _, plan = result("概括会议", paper(items))
    assert len(plan.documents[0].points) == 12
    assert plan.documents[0].source.matched == 14 and "最多" in plan.guidance
