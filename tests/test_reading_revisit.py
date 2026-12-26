"""Local originals are a question about a committed answer, not an index lookup."""

from uuid import uuid4

import pytest

from citeweave.briefing.bounds import ask
from citeweave.briefing.choice import Resolved
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import release_filter, route
from citeweave.briefing.revisit import review, source_request


@pytest.mark.parametrize(
    ("question", "label"),
    [
        ("原文怎么说的？", ""),
        ("请给我看一下刚才的原文。", ""),
        ("出处在哪里？", ""),
        ("那条建议的原话呢？", ""),
        ("E3 的原文呢？", "E3"),
        ("原文 e87", "E87"),
        ("核对E17的原文", "E17"),
        ("Show me the original passage for this?", ""),
    ],
)
def test_revisit_requires_a_source_request(question, label):
    assert source_request(question) == label


@pytest.mark.parametrize(
    "question",
    [
        "与原文相比有什么变化？",
        "不要看原文了",
        "查找“原文”",
        "换成第三份资料的原文",
        "广宇的原文怎么说？",
        "E1 和 E3 的原文",
        "E1 的原文是 50 元吗？",
        "E1",
        "不是 E3，问的是 E4 的原文",
        "原文没有例外吗",
        "把这条依据发给小林",
        "show source code",
    ],
)
def test_do_not_swallow_different_subject_or_action(question):
    assert source_request(question) is None


def test_no_previous_answer_has_no_evidence_even_with_specific_label():
    req = ReadRequest(version_ids=(uuid4(),), question="E14 的原文呢？")
    issue = review(req, uuid4(), None)
    assert isinstance(issue, Resolved) and issue.issue
    assert issue.choice.state == "missing_reference" and not issue.choice.scope(req.version_ids)


@pytest.mark.parametrize(
    "question", ["不要再限定日期了", "不必限定材料了。", "先别只看价格了，概括这两份报告。"]
)
def test_unambiguous_reset_cancels_only_topic(question):
    assert release_filter(question)
    req = ReadRequest(version_ids=(uuid4(), uuid4()), question=question)
    focus, issue = route(req, uuid4(), None, linked=True)
    assert not issue and focus.origin == "cleared"
    assert not focus.terms and not focus.refinements


@pytest.mark.parametrize(
    "question",
    [
        "别限定价格了，改为比较库存。",
        "别限定日期了，价格是多少？",
        "不要限定吗？",
        "请查找“别限定日期了”",
        "如果不再限定日期了怎么办？",
        "别限定日期了，帮我删除文件名",
        "别限定日期了，要比较预算",
        "只看标准，不要只看示例。",
    ],
)
def test_not_a_general_release(question):
    assert not release_filter(question)


def test_same_unit_is_not_the_same_attribute():
    clause = "最大时延不超过80ms"
    assert ask("那最大时延只有25ms呢？", ("25ms",), clause)
    for text in (
        "平均时延只有25ms呢？",
        "总计只有25ms呢？",
        "那最大间隔只有25ms呢？",
        "不是25ms呢？",
        "25ms左右呢？",
    ):
        assert ask(text, ("25ms",), clause) is None


@pytest.mark.parametrize("op", ["麻烦你", "方便让我", "请问能不能帮我", "我想再", "可不可以", "能否"])
def test_courtesy_does_not_define_the_thing_to_find(op):
    assert source_request(f"{op}看看上一轮这个要求对应的出处吗？") == ""
    assert source_request(f"{op}引用刚才那段话的原文？") == ""
    for other in (
        "按新规查一下今年的原文",
        "看一下两份报告怎么引用原文",
        "核对上次文件的原文",
        "看看这条新规定对应的原文",
        "再看看上轮那段话的原文，并解释原因",
        "看原文能不能先走",
        "贴一下A的原文",
        "看E7和E8的原文",
        "看看那段话原文是不是提到五天",
        "告诉我哪里没有依据",
    ):
        assert source_request(op + other) is None


def test_bounded_requests_work_in_either_language():
    assert source_request("Could you show me the original wording for that?") == ""
    assert source_request("Can you quote a different version?") is None
