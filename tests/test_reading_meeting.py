"""Fictional development controls for selecting clauses in authored minutes."""

from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing.assignments import assignments
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.meeting import meeting_plan
from citeweave.briefing.passages import _matching


def roles(body):
    def unpack(mark):
        return body[mark.start : mark.end] if mark else None

    return [(unpack(r.actor), unpack(r.timing), r.relation) for r in assignments(body, "E8")]


@pytest.mark.parametrize(
    "body",
    [
        "建议由项目办负责筹措经费。",
        "若预算通过，项目办将召集会议。",
        "出席会议的有项目办与工程组。",
        "参观者须按顺序排队。",
        "最后一站将在 3 月 1 日开放。",
        "社员需填写入馆登记单。",
        "报名表将于下周发布。",
        "双方将根据进度决定是否开会。",
        "主持人问由谁负责记录？",
        "宣传组将负责印刷的方案没有通过。",
        "王明负责联系车队。该任务随后撤销。",
        "“测试组将于周一完成”只是例句。",
        "会议取消了由财务部负责查账的规定。",
        "若无异议，由刘丹负责登记。",
    ],
)
def test_no_future_event_policy_or_conditional_creates_an_assignment(body):
    assert not roles(body)


def test_each_owner_keeps_their_time_and_the_original_codepoints():
    line = "📌会议结束。运营部将在 2 月 10 日前回信，供应商须在 3 个工作日内答复。李清负责归档。"
    assert roles(line) == [
        ("运营部", "2 月 10 日前", "by"),
        ("供应商", "3 个工作日内", "by"),
        ("李清", None, None),
    ]


@pytest.mark.parametrize(
    "body,expected",
    [
        ("音响由后勤组负责维护。", ("后勤组", None, None)),
        ("讨论时间暂定 4 月 3 日。应急组将于周六演练。", ("应急组", "周六", "planned")),
        ("赵立负责检查 5 月 4 日的记录。", ("赵立", None, None)),
        ("采购部将在下周三汇总报价，再讨论是否续订。", ("采购部", "下周三", "planned")),
        ("归档组负责核查是否按时寄出，问题留到 5 月 7 日表决。", ("归档组", None, None)),
        ("资料由宋远在本周四前提交。", ("宋远", "本周四前", "by")),
    ],
)
def test_only_an_attached_time_can_qualify_work(body, expected):
    assert roles(body) == [expected]


def make_plan(body, question="谁来跟进？", title="雪松工坊第六次会议纪要", kind="UNCLASSIFIED"):
    original = doc([title, *body], kind=kind)
    request = ReadRequest(version_ids=(original.source.version_id,), question=question)
    return meeting_plan((original,), request, uuid4(), None)


@pytest.mark.parametrize("title", ["事项讨论", "松林会议纪要草稿", "日常工作须知", "某周会纪要（模板）"])
def test_a_filename_or_non_final_title_cannot_enable_a_task_summary(title):
    assert make_plan(["小田负责查岗。"], title=title) is None


def test_gaps_proposals_and_uncommitted_work_are_not_selected():
    rows = [
        ("筹备组将检查设备。", {"eligible": False}),
        ("核算组将检查账目。", {"table": True}),
        ("交通组将确认车辆。", {"boundary": True}),
        ("备选方案", {"level": 1}),
        "赵青负责调音。",
        ("现场分工", {"level": 1}),
        "魏齐负责联络。",
    ]
    _, plan = make_plan(rows)
    assert len(plan.documents[0].points) == 1
    assert {n for _, n in plan.wanted} == {0, 6, 7}


def test_focus_is_scoped_to_an_actor_or_their_own_predicate():
    entries = ["现场组将联系车队，后勤组负责采购器材。", "新现场组负责日常登记。"]
    for q, topic in (("现场组负责什么？", "现场组"), ("谁负责采购器材？", "采购器材")):
        f, plan = make_plan(entries, q)
        assert f.terms == (topic,)
        assert {n for _, n in plan.wanted} == {0, 1}
    assert not make_plan(entries, "其他组负责什么？")[1].documents[0].points


def test_no_operations_from_a_reading_question():
    for q in ("通知谁负责车辆。", "撤回我的设置，待办有哪些？", "查找“会后安排”"):
        assert make_plan(["蒋洪负责印刷。"], q) is None
    for kind in ("MEETING_RECORD", "VENDOR_CONTRIBUTION"):
        assert make_plan(["平面组负责宣传。"], kind=kind) is None


def test_matching_body_requires_a_named_phrase_outside_the_weaker_heading():
    sample = doc(
        [
            ("大楼营业时间", {"level": 1}),
            "正门从 9 时营业到 22 时。",
            ("服务设施", {"level": 1}),
            "智能售票机每周末正常营业。",
        ],
        kind="UNCLASSIFIED",
    )
    assert _matching("智能售票机从什么时候营业", (sample,))[0] == "智能售票机"
    assert _matching("大楼营业时间是什么", (sample,))[0] == "大楼营业时间"
