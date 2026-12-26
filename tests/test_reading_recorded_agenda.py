"""Independent synthetic minutes, topic boundaries, role separation and source switching."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.meeting import meeting_plan
from citeweave.briefing.recorded_agenda import heading, recorded_agenda

TITLE = [
    "编辑例会 2024-12-13",
    "## 议题 (Agenda)",
    "1. [外部计划](https://example.org)",
    "## 会议记录 (Minutes)",
]
ITEM = [
    "**议题一、封面**",
    "报告人：甲",
    "会议结论：",
    "1、同意用白色。",
    "2、背面颜色仍待确定。",
    "遗留问题：",
    "1、建议下次讨论纸张。",
]
NEXT = ["议题二、发行时间", "讨论结果：", "1、建议改到周日。", "后续工作：", "1、试印两份。"]


def book(blocks=ITEM, opening=TITLE):
    return doc(opening + blocks, kind="UNCLASSIFIED")


def run(docs, q, parent=None, ordered=True):
    turn = uuid4()
    req = ReadRequest(
        question=q,
        version_ids=[d.source.version_id for d in docs],
        thread_id=parent.thread_id if parent else None,
        expected_head=parent.id if parent else None,
    )
    scope = resolve_choice(tuple(d.source for d in docs), req, turn, parent, ordered=ordered)
    assert not scope.issue
    chosen = tuple(d for d in docs if d.source.version_id in scope.request.version_ids)
    ctx = None if scope.choice and scope.choice.repeated else parent
    pair = meeting_plan(chosen, scope.request, turn, ctx)
    assert pair
    focus, plan = pair
    return SimpleNamespace(
        id=turn,
        thread_id=req.thread_id or turn,
        request=req,
        choice=scope.choice,
        focus=focus,
        plan=plan,
        effective_ids=scope.request.version_ids,
    )


def test_full_role_group_without_an_attendee_or_link():
    d = book(ITEM + NEXT)
    t = run((d,), "整理会议要点")
    assert t.focus.minutes_view == "record"
    assert [i for _, i in t.plan.wanted] == [0, 4, 6, 7, 8, 11, 12, 13, 9, 10, 14, 15]
    a, b, x, c, y = t.plan.documents[0].points
    assert a.category == "decision" and b.category == "open"
    assert x.category == "proposal" and c.summary == y.summary == "会后跟进"
    assert all(len(p.labels) == 3 for p in (a, b, c, x, y))
    assert a.labels[0] == b.labels[0] == c.labels[0] != x.labels[0]
    assert c.labels[1] != b.labels[1]
    assert heading("行动项：", "1、同意在下次开会前再讨论。") == ("mention", "会后跟进")


def test_followup_tasks_do_not_require_a_named_assignee():
    task = run((book(),), "还需要跟进哪些事情？")
    assert task.focus.minutes_view == "actions"
    assert [i for _, i in task.plan.wanted] == [0, 4, 9, 10]
    decision = run((book(),), "这次会议有哪些结论？")
    assert [i for _, i in decision.plan.wanted] == [0, 4, 6, 7, 8]
    assert decision.plan.documents[0].points[1].category == "open"


@pytest.mark.parametrize("query", ["第一个议题的结果呢？", "第二项议题有哪些结论？"])
def test_first_or_second_stays_bound(query):
    r = run((book(ITEM + NEXT),), query)
    assert [k for _, k in r.plan.wanted] == ([0, 4, 6, 7, 8] if "一" in query else [0, 11, 12, 13])


def test_first_next_and_all_restore_only_the_request():
    a, b = book(), book([s.replace("白色", "褐色") for s in ITEM])
    first = run((a, b), "先看 A，概括这次会议。")
    assert first.choice.ordered and first.effective_ids == (a.source.version_id,)
    second = run((a, b), "再看 B 呢？", first)
    assert second.choice.repeated and second.choice.task == first.choice.task
    assert second.effective_ids == (b.source.version_id,)
    assert set(v for v, _ in second.plan.wanted) == {b.source.version_id}
    last = run((a, b), "两份都看，有什么不同？", second)
    assert len(last.plan.documents) == 2
    assert run((a, b), "先看 A，概括这次会议。", ordered=False).choice is None
    bad = resolve_choice(
        (a.source, b.source),
        ReadRequest(question="先看 A，再看 B", version_ids=first.request.version_ids),
        uuid4(),
        None,
    )
    assert bad.issue


@pytest.mark.parametrize(
    "tail",
    [
        ["1、隔壁结论。"],
        ["议题三、错序", "会议结论：", "1、批准开幕。"],
        ["议题十十、解析冲突"],
        ["会议结论：", "1、批准开幕。"],
        ["汇报人：乙", "同意开幕。"],
        ["**议题二、未闭合**"],
        [("2、批准其他事项。", {"boundary": True})],
        [("2、批准其他事项。", {"verbatim_only": True})],
        ["## 会议记录"],
        ["https://example.com/other"],
        ["另有条件。"],
        ["遗留问题：", "2、换组。"],
    ],
)
def test_ambiguous_or_broken_details_are_not_a_typed_agenda(tail):
    assert recorded_agenda(book(ITEM + tail)) is None


def test_missing_explicit_decision_is_never_approval():
    assert not recorded_agenda(book(["议题一、包装", "介绍人：林澄"]))
    assert not recorded_agenda(book(opening=[TITLE[0] + "（草案）", *TITLE[1:]]))
    assert not recorded_agenda(book(opening=TITLE[:-1]))
    assert not recorded_agenda(book(ITEM[:-1]))
    assert heading("会议结论：", "1、是否同意授权？")[0] == "mention"
    assert heading("会议结论：", "1、建议开会。")[0] == "proposal"


@pytest.mark.parametrize(
    "q", ["总结进口税的结论", "还要做哪些保险安排？", "上市试验有哪些结果？", "总结进口税"]
)
def test_missing_topic_is_not_an_unfiltered_overview(q):
    d = book(ITEM + NEXT)
    t = run((d,), q)
    assert not t.plan.documents[0].points
    assert t.focus.topic and [i for _, i in t.plan.wanted] == [0]


def test_requested_ordinal_and_subject_both_constrain_the_evidence():
    d = book(ITEM + NEXT)
    assert not run((d,), "第一项议题的发行时间有哪些结论？").plan.documents[0].points
    assert len(run((d,), "第二项议题的发行时间有哪些结论？").plan.documents[0].points) == 1
    assert [i for _, i in run((d,), "第一项议题有哪些记录？").plan.wanted] == [0, 4, 6, 7, 8, 9, 10]
    assert [i for _, i in run((d,), "第二项议题有什么结果？").plan.wanted] == [0, 11, 12, 13]


@pytest.mark.parametrize(
    "bad",
    [
        ["3、2026 年再议。"],
        ["0、通过。"],
        ["2. 审阅。"],
        ["3.4待定。"],
        ["- 查收。", "1. 改写。"],
        ["1、查收。", "- 补充。"],
    ],
)
def test_missing_order_is_never_hidden_by_a_quantity_or_mixed_list(bad):
    assert recorded_agenda(book(ITEM[:-1] + bad)) is None


def test_year_and_decimal_in_the_body_do_not_restart_a_list():
    assert recorded_agenda(book(ITEM[:-1] + ["1、2026 年开会。", "2、3.1 版复审。"]))
    assert recorded_agenda(book(ITEM[:-1] + ["1. 2026 年开会。", "2. 3.1 版复审。"]))
    assert recorded_agenda(book(ITEM[:-1] + ["- 复审时间", "- 复审范围"]))


def test_old_layout_and_legacy_choice_do_not_implicitly_enable_another_format():
    d = book(ITEM + NEXT)
    req = ReadRequest(question="总结这次会议", version_ids=[d.source.version_id])
    legacy = meeting_plan((d,), req, uuid4(), None, allow_records=False)
    assert not legacy or legacy[0].minutes_view is None


def test_role_followup_inherits_only_a_bound_subject_and_preserves_edition_spacing():
    d = book(ITEM + NEXT)
    first = run((d,), "第一项议题的结果呢？")
    more = run((d,), "这个还有哪些事需要跟进？", first)
    assert more.focus.origin == "continued" and more.focus.turn_id == first.id
    assert [i for _, i in more.plan.wanted] == [0, 4, 9, 10]
    changed = run((d,), "第二项议题的结果呢？", more)
    assert [i for _, i in changed.plan.wanted] == [0, 11, 12, 13]
    another = book(ITEM + NEXT)
    assert not run((another,), "这个要做什么？", first).plan.documents[0].points
    numbered = book(
        [s.replace("封面", "AX 7") for s in ITEM] + [s.replace("发行时间", "AX 7.1") for s in NEXT]
    )
    assert [i for _, i in run((numbered,), "总结 AX 7 的结论").plan.wanted] == [0, 4, 6, 7, 8]
    assert run((d,), "总结发行时间和封面的结论").focus.topic == "发行时间和封面"


ALTERNATIVES = [
    "议题一、排期",
    "讨论结果：",
    "考虑场地限制，建议在以下两种安排中任选一种。",
    "1、周二晚间借用礼堂。",
    "2、改至周末上午，另请协助。",
    "后续工作：",
    "无。",
]


def test_alternative_groups_keep_introductions_and_both_siblings():
    d = book(ALTERNATIVES + NEXT)
    t = run((d,), "会后帮我做一份会议简报")
    first = t.plan.documents[0].points[0]
    assert first.labels == ("E2", "E3", "E4", "E5", "E6")
    assert first.continuation == ("E5", "E6") and first.quotation == ("E4", "E5", "E6")
    assert first.category == "proposal"
    assert d.units[6].text.startswith("考虑")
    assert not recorded_agenda(d, grouped=False)
    assert run((d,), "礼堂有什么结论？").plan.documents[0].points[0] == first


@pytest.mark.parametrize(
    "rows",
    [
        ALTERNATIVES[:4],
        ALTERNATIVES[:4] + ["3、还有另一种。"],
        ALTERNATIVES[:5] + ["3、漏写的选择。"],
        ALTERNATIVES[:4] + [("2、借用厨房。", {"boundary": True})],
        ALTERNATIVES[:4] + ["2、已批准借用。"],
        ALTERNATIVES[:4] + ["2、联系 https://test.example"],
        ALTERNATIVES[:3] + ["后续工作：", "1、下一组。", "2、未处理。"],
        ["议题一、天气", "议题二、灾备", "讨论结果：", "建议两天后讨论。", "1、不得提前。"],
        ["议题一、天气", "讨论结果：", "建议两天后讨论。", "1、不得提前。"],
    ],
)
def test_unclosed_or_misleading_options_never_authorize_a_group(rows):
    assert not recorded_agenda(book(rows))


def test_non_topic_time_and_format_do_not_overrule_explicit_scope():
    d = book(ITEM + NEXT)
    for q in ["会后简报", "帮我整理一份本次会议的简报", "整理会上讨论的主要内容"]:
        assert run((d,), q).focus.topic == ""
    assert run((d,), "总结会后服务的结论").focus.topic == "会后服务"


def test_fallback_never_selects_a_roster_or_a_profile_link():
    from citeweave.briefing.compose import compose
    from citeweave.briefing.focus import route

    rows = [
        ("编辑例会", {"level": 1}),
        ("与会人员 (Attendees)", {"level": 2}),
        "联络甲 [@reader](https://example.org/readers/first)",
        "联络乙 | 责任编辑 | 本月临时活动与后勤计划沟通人和相关联系人，姓名在议题上方列出。",
        ("会议议题", {"level": 2}),
        "本地报名系统本月上线试用，收集反馈后再决定是否要调整原来的报名方式和时间。",
    ]
    a = doc(rows, kind="UNCLASSIFIED")
    b = doc([*rows, "甲 [@editor](https://example.org/notes/editor)"], kind="UNCLASSIFIED")
    for docs, q in [((a, b), "对比一下这两个文件"), ((a,), "总结主要内容")]:
        req = ReadRequest(question=q, version_ids=[row.source.version_id for row in docs])
        focus, issue = route(req, uuid4(), None)
        plan = compose(docs, focus, issue, question=q)
        assert any(n == 5 for _, n in plan.wanted)
        assert not {1, 2, 3, 6}.intersection(n for _, n in plan.wanted)
    assert a.units[2].eligible


def test_grouped_proposal_roundtrip_requires_the_lead_and_children_not_the_heading():
    from datetime import UTC, datetime
    from hashlib import sha256

    from pydantic import ValidationError

    from citeweave.briefing.contract import Excerpt, Reading, ReadResult, Reference
    from citeweave.briefing.meeting import meeting_claims

    d = book(ALTERNATIVES)
    t = run((d,), "这次有哪些结论？")
    refs = []
    texts = []
    for (version, n), key in t.plan.wanted.items():
        u = d.units[n]
        refs.append(
            Reference(
                label=key,
                version_id=version,
                ordinal=n,
                block_id=u.block_id,
                location=u.location,
                section="",
                evidence_ids=(uuid4(),),
                text_sha256=sha256(u.text.encode()).hexdigest(),
            )
        )
        texts.append(Excerpt(label=key, text=u.text))
    row = Reading(
        id=t.id,
        thread_id=t.id,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=t.request,
        focus=t.focus,
        title=t.plan.title,
        guidance=t.plan.guidance,
        claims=(),
        documents=t.plan.documents,
        references=refs,
        suggestions=t.plan.suggestions,
        meeting_revision="agenda-v3",
    )
    value = row.model_copy(update={"claims": meeting_claims(row, tuple(texts))})
    check = ReadResult.model_validate({"reading": value.model_dump(mode="json"), "excerpts": texts})
    assert check.reading.claims[0].quotes == ("E4", "E5", "E6")
    assert check.reading.claims[0].labels == ("E1", "E2", "E3", "E4", "E5", "E6")
    for bad in [["E3", "E4", "E5", "E6"], ["E4", "E5"], ["E5", "E6"], ["E4", "E6", "E5"]]:
        obj = check.model_dump(mode="json")
        obj["reading"]["claims"][0]["quotes"] = bad
        with pytest.raises(ValidationError, match="reading_quotation_scope"):
            ReadResult.model_validate(obj)
    obj = check.model_dump(mode="json")
    obj["reading"]["references"][5]["ordinal"] += 3
    with pytest.raises(ValidationError, match="reading_minutes_options_invalid"):
        ReadResult.model_validate(obj)
