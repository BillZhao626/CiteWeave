"""Controlled alternatives to simple opening-time lookup. No model or persisted data."""

from dataclasses import replace
from uuid import uuid4

import pytest

from citeweave.briefing.contract import ReadSource
from citeweave.briefing.hours import section
from citeweave.briefing.schedule import _line, _pair, _select
from citeweave.briefing.sources import Document, Unit
from citeweave.briefing.time_query import parse

OPEN = "北岸展厅每星期三 08:50 至 16:15 开放。周四不开放。"
RULE = "闭馆前二十分钟停止售票。闭馆前 5 分钟停止入馆。"
STAY = "已入馆的观众可参观至闭馆。"


@pytest.mark.parametrize(
    ("ask", "minute", "role"),
    [
        ("星期三什么时候停止入馆", None, "entry"),
        ("周三下午三点四十还可以买票吗", 940, "tickets"),
        ("礼拜三 15：10 到，能入场吗", 910, "entry"),
        ("我周三上午九点半到能进吗", 570, "entry"),
        ("周三上午十点零五到能进去吗", 605, "entry"),
        ("周三 15 点半到还能检票吗", 930, "check"),
        ("周三最晚几点能取号", None, "queue"),
        ("周三已在馆内能待到几点", None, "stay"),
        ("周三几点开门", None, "start"),
        ("周三何时闭馆", None, "end"),
    ],
)
def test_resolve_action_and_clock(ask, minute, role):
    q = parse(ask)
    assert q and q.weekday == "周三" and (q.arrival, q.action) == (minute, role)
    assert not q.inherited_from


@pytest.mark.parametrize(
    "bad",
    [
        "周三开放多久",
        "那周三或者周四呢",
        "周四最早几点能入馆",
        "周二什么时候开始售票",
        "周三别算售票，几点取号",
        "我16:12或者16:14到",
        "周三16:91能进吗",
        "周三五点能进吗",
        "周三12,30能进吗",
        "那12.00呢",
        "周三下午22时还能进去吗",
        "周三 9:50 和 13:20 能进吗",
        "周三节假日几点关门",
        "另一家周三几点关门",
        "除了会员，周三几点停止入场",
        "周三 12:00 能入场和买票吗",
        "换个问题，预约多少个人",
        "撤销之前的选择",
        "如果我周三提前10分钟呢",
    ],
)
def test_no_free_rewriting_or_implicit_period(bad):
    assert parse(bad, uuid4(), parse("周二几点停止入场")) is None


def test_clock_belongs_to_the_request_not_the_service():
    who = uuid4()
    h = section("开放时间", (OPEN, RULE, STAY))
    a = parse("周三15:55能买票吗")
    assert h and a
    b = parse("那16:05能进去吗", who, a)
    assert b and b.inherited_from == who and b.action == "entry" and b.arrival == 965
    c = parse("那周四呢", uuid4(), b)
    assert c and c.arrival is None and c.action == "entry"
    assert parse("那16:05呢") is None
    x, y, z = (_line(h, ("E4", "E5", "E6"), q) for q in (a, b, c))
    assert x.event == 955 and "正好" in x.result and "无法确认" in x.result
    assert y.event == 970 and "还有 5 分钟" in y.result and "其他条件" in y.result
    assert z.start is None and "不开放" in z.result
    assert x.source == y.source == "E4" and x.rule == y.rule == "E5"
    assert _line(h, ("E4", "E5", "E6"), parse("周三能待到几点")).rule == "E6"
    assert _line(h, ("E4", "E5", "E6"), parse("周三几点停止检票")).event is None
    assert _line(h, ("E4", "E5", "E6"), parse("周三几点下班")).event is None
    assert _line(h, ("E4", "E5", "E6"), parse("周二几点关门")).event is None


def test_source_order_does_not_define_the_operation_or_latest_policy():
    q = parse("周三停止售票的时间差多久")
    a = section("开放时间", (OPEN, RULE))
    b = section("开放时间", (OPEN.replace("16:15", "17:15"), RULE.replace("二十", "三十五")))
    assert a and b and q
    x = _line(a, ("E2", "E3"), q)
    y = _line(b, ("E5", "E6"), q)
    assert x.event == 955 and y.event == 1000
    assert "晚 45 分钟" in _pair([x, y], q, True)
    assert "早 45 分钟" in _pair([y, x], q, True)
    assert "45" not in _pair([x, y], q, False)


@pytest.mark.parametrize(
    "bodies",
    [
        (OPEN, "下班前20分钟停止售票。"),
        (OPEN.replace("开放", "工作"), RULE),
        (OPEN, "闭馆前停止入馆。"),
        (OPEN, "停止检票时间暂定为闭馆前5分钟。"),
        (OPEN, RULE, RULE),
        (OPEN, STAY, "周三因装修闭馆。"),
        (OPEN, OPEN),
        (OPEN, "会员闭馆前10分钟停止入场。"),
        (OPEN, "闭馆前9小时停止取号。"),
        (OPEN, "禁止在闭馆前15分钟停止入场。"),
        (OPEN, "除周末外有效。"),
        (OPEN.replace("每", "仅限每"), RULE),
        (OPEN.replace("16:15", "07:50"), RULE),
        (OPEN.replace("周四", "周三"), RULE),
        (OPEN, "闭馆后5分钟停止入场。"),
        (RULE, OPEN),
        (OPEN, "周三12时到13时午休。"),
        ("预 计" + OPEN, RULE),
        (OPEN, RULE, "临时取消上述规定。"),
    ],
)
def test_require_complete_unambiguous_clauses(bodies):
    assert section("营业时间", bodies) is None


def test_document_boundary_and_detached_exceptions():
    s = ReadSource(
        version_id=uuid4(),
        filename="临时说明.docx",
        sequence=1,
        source_sha256="a" * 64,
        canonical_sha256="b" * 64,
        kind="UNCLASSIFIED",
        publisher=None,
        version_label=None,
        catalogue_status=None,
        format="DOCX",
        blocks=3,
        considered=3,
        sections=1,
        gaps=0,
        matched=0,
        label="说明",
    )
    units = (
        Unit(0, "a", "开放时间", "p1", 1, 0),
        Unit(1, "b", OPEN, "p2", section=0),
        Unit(2, "c", RULE, "p3", section=0),
    )
    assert _select(Document(s, units)) == units
    assert not _select(Document(s.model_copy(update={"gaps": 1}), units))
    assert not _select(Document(s.model_copy(update={"kind": "MEETING_RECORD"}), units))
    for change in (
        dict(eligible=False),
        dict(boundary=True),
        dict(table=True),
        dict(section=None),
        dict(level=2),
    ):
        assert not _select(Document(s, (*units[:2], replace(units[2], **change))))
    assert not _select(
        Document(
            s,
            (
                *units,
                Unit(3, "d", "注意事项", "p4", 1, 3),
                Unit(4, "e", "节前临时暂停售票。", "p5", section=3),
            ),
        )
    )


def test_unavailable_service_does_not_close_the_entire_venue():
    hours = section("服务时间", ("门店每周二 09:00 至 13:30 提供服务。周三不提供服务。",))
    q = parse("周三几点停止取号")
    assert hours and q
    line = _line(hours, ("E1",), q)
    assert line.result == "周三不提供服务。" and line.event is None
    assert _line(hours, ("E1",), q, legacy=True).result == "周三不开放。"
