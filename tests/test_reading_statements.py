"""Synthetic controls for visible claims vs discovery hints. No model calls."""

from dataclasses import replace

import pytest
from test_reading_desk import doc

from citeweave.briefing.compose import compose
from citeweave.briefing.contract import ReadingFocus
from citeweave.briefing.extract import Item, labelled_statement, topic_labels
from citeweave.briefing.highlights import parallel
from citeweave.briefing.sources import Unit


def columns(*rows):
    docs = tuple(doc(lines, "VENDOR_CONTRIBUTION", str(i)) for i, lines in enumerate(rows))
    focus = ReadingFocus(purpose="compare", origin="none", topic="", terms=(), turn_id=None)
    return compose(docs, focus, "")


def test_boundaries_do_not_create_a_shared_technical_topic_from_unrelated_scheduling_text():
    a = "观察：临时延长开放时间，费用会上升。"
    b = "待定：周末需要几名员工值班。"
    plan = columns(
        ["建议：调整预算后再核对风险。", a, b], ["建议：现场优先。", "观察：降低网络时延会增加费用。"]
    )
    left, right = plan.documents
    seen = next(p for p in left.points if p.category == "observation")
    pending = next(p for p in left.points if p.category == "open")
    assert seen.summary == a and seen.topics == ("费用",)
    assert pending.summary == b and pending.topics == ()
    assert not parallel(left, right)
    # Keep the old broad discovery path and the full context when opening
    # the pending paragraph. It cannot lend keywords to the pending item.
    assert "时延" in topic_labels(a)
    assert plan.wanted[left.source.version_id, 2] == pending.quotation[0]
    assert seen.quotation[0] in pending.labels


def test_actual_common_topic_survives_a_compound_or_a_phrase():
    a, b = columns(
        ["建议：优先降低功耗，同时满足时延要求。"], ["建议：同时评估时延和低功耗带来的影响。"]
    ).documents
    pair = parallel(a, b)
    assert pair and set(pair[0].split(" · ")) == {"功耗", "时延"}
    assert "生效日期" in topic_labels("本办法的生效日期以邮件为准。", check_compounds=True)
    assert "预算" in topic_labels("试行预算表需要修改。", check_compounds=True)
    assert "时延" in topic_labels("临时延长测试，以验证网络时延。", check_compounds=True)


@pytest.mark.parametrize("text", ["填写时延迟提交了表单。", "这是当时延误的原因。", "短时延误已记录。"])
def test_substring_is_not_a_subject(text):
    assert "时延" not in topic_labels(text, check_compounds=True)


def test_key_phrase_does_not_hide_reversal_condition_or_negative():
    value = "Observation 3: A wider test improves reliability when time is available, but increases cost when the time budget is small."
    other = "提案 5：报销金额不得超过每晚 260 元，交通费另计。"
    docs = columns([value], [other]).documents
    assert [d.points[0].summary for d in docs] == [value, other]
    assert "否定" in docs[1].points[0].qualifications


def test_fragment_continuation_title_and_category_mismatch_are_not_free_standing():
    u = Unit(0, "entry", "建议：在开放日设立志愿者服务台。", "p1")
    i = Item("proposal", u, signal=True)
    assert labelled_statement(i)
    assert not labelled_statement(replace(i, kind="decision"))
    assert not labelled_statement(replace(i, details=(replace(u, pos=1),)))
    assert not labelled_statement(replace(i, qualifiers=("清单未完整解析",)))
    for s in (
        "建议：",
        "建议：以下事项仍需处理：",
        "建议：先确定日期，",
        "建议：工作人员可以…",
        "建议：" + ("排班" * 120) + "。",
        "周末如何开放？",
    ):
        assert not labelled_statement(replace(i, body=replace(u, text=s)))


@pytest.mark.parametrize(("purpose", "count"), [("overview", 1), ("compare", 3), ("compare", 4)])
def test_direct_quote_skips_unused_alignment_dictionary(monkeypatch, purpose, count):
    from citeweave import retrieval

    def unexpected(text):
        pytest.fail("ordinary direct quotes must not start a second analyzer")

    monkeypatch.setattr(retrieval, "tokenize", unexpected)
    lines = ["建议：为保护隐私，仅记录预约编号。", "观察：临时延长开放时间，费用会上升。"]
    docs = tuple(doc(lines, "VENDOR_CONTRIBUTION", str(i)) for i in range(count))
    f = ReadingFocus(purpose=purpose, origin="none", topic="", terms=(), turn_id=None)
    plan = compose(docs, f, "")
    assert len(plan.documents) == count
    assert all({p.summary for p in d.points} == set(lines) for d in plan.documents)
    assert all(p.topics == () for d in plan.documents for p in d.points)
    assert len(plan.wanted) == count * len(lines)


def test_two_source_alignment_keeps_verified_topics():
    a, b = columns(["建议：公开照明费用和预算。"], ["建议：按月公开费用和预算。"]).documents
    assert parallel(a, b)
    assert a.points[0].topics == b.points[0].topics == ("费用", "预算")
