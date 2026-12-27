"""Original policy examples. A number is only one part of an exception."""

from decimal import Decimal

import pytest

from citeweave.briefing.bounds import Bound
from citeweave.briefing.conditions import _covers, _term_pairs, witness
from citeweave.briefing.focus import refinements

SCOPE = "rooms with at most 25% maximum humidity"
RULE = f"Drying is mandatory except for {SCOPE}, i.e., Drying is optional for {SCOPE}."
ZH = "签收为强制要求，除访问不超过5天的来宾外，也就是说访问不超过5天的来宾可选签收。"


def test_source_restates_whole_criterion_and_identical_action():
    for t, k, a, s in [(RULE, "E18", "Drying", SCOPE), ("   " + ZH, "E1", "签收", "访问不超过5天的来宾")]:
        w = witness(t, k)
        assert w and w.action.label == w.scope.label == k
        assert t[w.action.start : w.action.end] == a
        assert t[w.scope.start : w.scope.end] == s
    assert witness(RULE, "E2").limit == Bound(Decimal("25"), "%", "≤")
    assert witness(ZH, "E3").limit == Bound(Decimal("5"), "天", "≤")
    for text in (
        RULE.replace("Drying", "Heating", 1),
        RULE.replace("rooms", "boxes", 1),
        RULE.replace("25%", "25.5%", 1),
        RULE.replace("maximum", "minimum", 1),
        RULE.replace("at most", "less than", 1),
        RULE.replace("mandatory", "not mandatory"),
        RULE.replace("mandatory", "mandatory with no longer valid terms"),
        RULE.replace("humidity", "humidity provided there is a waiver"),
        ZH.replace("签收为强制", "签收不再为强制"),
        RULE.replace("humidity", "humidity except when new"),
        RULE.replace("optional", "not optional"),
        RULE.replace("optional", "sometimes optional"),
        RULE.replace("optional", "required"),
        RULE.replace(" at most ", " approximately at most "),
        RULE.replace("25%", "25% or less than 30%"),
        RULE.replace("maximum humidity", "maximum humidity and at least 3 hours"),
        RULE.replace("humidity", "humidity. Another condition applies"),
        RULE.replace(" at most ", " no more than roughly "),
        RULE + " Also obtain approval.",
        ZH.replace("来宾", "会员", 1),
        ZH.replace("签收", "查验", 1),
        ZH.replace("可选", "不可选"),
        ZH.replace("5天", "5天左右"),
        ZH.replace("不超过", "超过", 1),
    ):
        assert witness(text, "E1") is None, text


@pytest.mark.parametrize(
    "q,sign",
    [
        ("那正好25%呢？", "="),
        ("如果最大湿度为 25% 呢？", "="),
        ("超过25%还适用这个例外吗？", ">"),
        ("那至少 25% 呢？", "≥"),
        ("What about 25%?", "="),
    ],
)
def test_numeric_comparison_does_not_infer_ownership(q, sign):
    matches = _term_pairs(q, SCOPE, {"湿度": ("humidity",)})
    assert _covers(q, SCOPE, Bound(Decimal(25), "%", sign), refinements(q), matches)
    assert matches == ((("湿度", "humidity"),) if "湿度" in q else ())


@pytest.mark.parametrize(
    "q",
    [
        "换成其他设备，25%呢？",
        "如果平均湿度是25%呢？",
        "如果是平均值，25%呢？",
        "如果是25%的箱子呢？",
        "如果是25%的箱子也能用吗？",
        "访问25%吗？",
        "那 25% 的是仓库呢？",
        "25% 的一半？",
        "25%还是50%？",
        "另外一个部门的合计数量，25%呢？",
        "25% per month?",
        "25% and a separate fee?",
        "What if the minimum is 25%?",
    ],
)
def test_unsupported_ownership_and_qualifiers_anywhere_in_the_question(q):
    matches = _term_pairs(q, SCOPE, {"湿度": ("humidity",)})
    assert not _covers(q, SCOPE, Bound(Decimal(25), "%", "="), refinements(q), matches)


def test_a_missing_library_alias_cannot_turn_another_measure_into_the_same_one():
    q = "温度变化超过25%呢？"
    assert _term_pairs(q, SCOPE, {"温度变化": ("temperature change",)}) is None
    assert not _covers(q, SCOPE, Bound(Decimal(25), "%", ">"), refinements(q), ())


def test_only_an_empty_default_passage_lookup_can_reuse_the_single_cited_decision():
    from types import SimpleNamespace as Obj
    from uuid import uuid4

    from test_reading_desk import doc

    from citeweave.briefing.compose import compose
    from citeweave.briefing.conditions import recover_condition
    from citeweave.briefing.contract import ReadRequest
    from citeweave.briefing.focus import route
    from citeweave.briefing.passages import bind_question

    d = doc(["决定：关于访问的规则如下：", ZH, "注：其他例外待定。"], kind="UNCLASSIFIED")
    versions = (d.source.version_id,)
    head, turn = uuid4(), uuid4()
    first = ReadRequest(question="关于“访问”有什么决定？", version_ids=versions)
    topic, issue = route(first, head, None, linked=True)
    original = compose((d,), topic, issue, question=first.question)
    assert len(original.wanted) == 3
    parent = Obj(
        id=head,
        thread_id=head,
        request=first,
        effective_ids=versions,
        focus=topic,
        documents=original.documents,
        claims=(Obj(labels=tuple(original.wanted.values())),),
        references=[Obj(label=v, ordinal=k[1]) for k, v in original.wanted.items()],
    )
    request = ReadRequest(question="那访问3天呢？", version_ids=versions, thread_id=head, expected_head=head)
    focus, issue = route(request, turn, parent, linked=True)
    bound, issue = bind_question((d,), request, turn, focus, issue, active=parent)
    empty = compose((d,), bound, issue, question=request.question)
    assert not empty.wanted and bound.target == "passage"

    def recover(req=request, initial=focus, final=bound, previous=parent, result=empty):
        return recover_condition((d,), req, previous, initial, final, result, {})

    recovered = recover()
    assert recovered and recovered.wanted == original.wanted
    assert recover(result=original) is None
    assert recover(previous=None) is None
    assert recover(initial=bound) is None
    assert recover(final=bound.model_copy(update={"target": "duration"})) is None
    assert recover(req=request.model_copy(update={"version_ids": (uuid4(),)})) is None
    assert recover(req=request.model_copy(update={"expected_head": uuid4()})) is None
    assert recover(req=request.model_copy(update={"thread_id": uuid4()})) is None
    assert recover(req=request.model_copy(update={"question": "3天还是4天？"})) is None
    # A numeric literal can be an exact match even when the attribute is not.
    literal = request.model_copy(update={"question": "如果是平均5天呢？"})
    raw, warn = route(literal, turn, parent, linked=True)
    exact, warn = bind_question((d,), literal, turn, raw, warn, active=parent)
    actual = compose((d,), exact, warn, question=literal.question)
    assert actual.wanted == original.wanted

    def check(result=actual):
        return recover_condition((d,), literal, parent, raw, exact, result, {}, verify_exact=True)

    assert check() is actual
    from dataclasses import replace

    altered = {(v, k + 1): label for (v, k), label in actual.wanted.items()}
    assert check(replace(actual, wanted=altered)) is None
    parent.claims = ()
    assert recover() is None
    assert check() is None
