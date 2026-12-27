"""A topic can change even when the verified author scope does not."""

from uuid import uuid4

import pytest
from test_reading_proposal_scope import run
from test_reading_submissions import numbered, paper

from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.submissions import short_topic


def proposals(*rows):
    return tuple(
        paper("建议：MS7 由当日负责人保管。", *extra, author=name)
        for name, extra in zip(("River", "Bay", "North"), rows, strict=False)
    )


def test_topic_changes_after_a_named_pair_without_reselecting_the_third():
    docs = proposals(
        ["建议：更衣柜每晚清点一次。"], ["提案 2：更衣柜由来客自行上锁。"], ["建议：更衣柜暂不对外开放。"]
    )
    _, before = run(docs, "River 和 Bay 对 MS7 有什么建议？")
    opts, after = run(docs, "那更衣柜呢？", prior=before)
    assert opts.choice.state == "continued"
    assert before.effective_ids == after.effective_ids == tuple(d.source.version_id for d in docs[:2])
    assert after.focus.topic == "更衣柜" and after.focus.origin == "explicit"
    assert after.focus.turn_id == after.id and before.focus.turn_id != after.focus.turn_id
    assert [d.source.matched for d in after.documents] == [1, 1]
    assert all(len(c.quotes) == 1 for c in after.claims)
    assert not run(docs, "那更衣柜呢？", prior=before, enabled=False)[1]
    assert not run(tuple(reversed(docs)), "那更衣柜呢？", prior=before)[1]


def test_same_statement_keeps_old_object_and_never_mix_other_entities():
    docs = proposals(
        ["建议：MS7 交货日期定在周一。", "建议：MS8 交货日期定在周四。"], ["建议：交货日期按订单另行商量。"]
    )
    _, old = run(docs, "两家对 MS7 有什么建议？")
    _, new = run(docs, "那么交货日期呢？", prior=old)
    assert new.focus.origin == "continued" and new.focus.turn_id == old.focus.turn_id
    assert [g.name for g in new.focus.facets] == ["MS7", "交货日期"]
    assert [d.source.matched for d in new.documents] == [1, 0]
    assert len(new.claims[0].quotes) == 1 and not new.claims[1].quotes


@pytest.mark.parametrize(
    "a,b",
    [
        ("建议：未成年访客请先确认储物柜位置。", "建议：请到前台领取储物柜钥匙。"),
        ("建议：储物柜归运营部管理。", "观察：储物柜数量有限。"),
        ("观察：需要更多储物柜。", "观察：储物柜是否收费待定。"),
        ("建议：MS8 储物柜按月租用。", "建议：MS8 储物柜次日退还。"),
    ],
)
def test_unresolved_is_scoped_missing_evidence_not_the_old_answer(a, b):
    docs = proposals([a], [b])
    _, old = run(docs, "各家对 MS7 有哪些建议？")
    _, new = run(docs, "那储物柜呢？", prior=old)
    assert [g.name for g in new.focus.facets] == ["MS7", "储物柜"]
    assert not any(c.quotes for c in new.claims) and not new.plan.suggestions
    assert all(not d.points for d in new.documents)


def test_numbering_preserves_an_independent_subject():
    docs = proposals([numbered("值班计划提前两天发布。")], [numbered("值班计划在服务台张贴。")])
    _, old = run(docs, "各家对 MS7 有哪些建议？")
    _, new = run(docs, "那值班计划呢？", prior=old)
    assert new.focus.topic == "值班计划"
    assert all(d.points[0].marker for d in new.documents)


def test_role_and_action_requests_are_not_topics():
    docs = proposals([], [])
    _, old = run(docs, "各家对 MS7 有哪些建议？")
    for s in (
        "那原文呢？",
        "那另一家呢？",
        "那他们呢？",
        "那这个呢？",
        "那批准了吗？",
        "那撤回设置呢？",
        "那费用呢？",
        "那平均功耗呢？",
        "那平均时间呢？",
        "那其他公司呢？",
        "那谁呢？",
        "只看 B",
        "那文档呢？",
    ):
        assert not short_topic(
            ReadRequest(version_ids=old.effective_ids, question=s), old, {"时间": ("time",)}
        )
    assert not short_topic(
        ReadRequest(version_ids=(*old.effective_ids, uuid4()), question="那值班计划呢？"), old, {}
    )
