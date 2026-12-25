"""Original examples for numerical follow-ups, with and without verified notes."""

from decimal import Decimal
from itertools import product
from types import SimpleNamespace
from uuid import uuid4

from test_reading_desk import doc

from citeweave.briefing.bounds import Bound, ask, relation, source_limit
from citeweave.briefing.clauses import SPLIT_VERSION
from citeweave.briefing.contract import Excerpt, ReadingFocus, ReadNote, ReadPoint, SourceBrief
from citeweave.briefing.extract import select
from citeweave.briefing.focus import refinements
from citeweave.briefing.highlights import highlights

RULE = "决定：登记为强制要求，除访问不超过5天的来宾外，也就是说访问不超过5天的来宾可选登记。"
NOTE = "登记为强制要求，除访问不超过5天的来宾外。访问不超过5天的来宾可选登记。其他例外待定。"


def test_numeric_intervals_open_closed_and_point_sets():
    import operator

    compare = {"<": operator.lt, ">": operator.gt, "≥": operator.ge, "≤": operator.le, "=": operator.eq}
    domain = [x / 2 for x in range(-5, 6)]
    for i, j, op, sign in product((-1, 0, 1), (-1, 0, 1), compare, "<>≤≥"):
        expected = {compare[sign](x, j) for x in domain if compare[op](x, i)}
        observed = relation(Bound(Decimal(i), "小时", op), Bound(Decimal(j), "小时", sign))
        assert observed == ("mixed" if len(expected) > 1 else "inside" if True in expected else "outside")


def test_require_scoped_limits_in_both_clauses_and_current_question():
    assert source_limit(RULE) == Bound(Decimal(5), "天", "≤")
    for bad in ["超过5天", "不超过50天", "不超过5小时", "至多约5天", "5天", "低于5天"]:
        assert source_limit(RULE.replace("不超过5天", bad, 1)) is None
    for q in [
        "那 5 天以上呢？",
        "5天左右？",
        "那 3 到 5 天呢？",
        "不是5天呢？",
        "如果不低于 5 天或 2 小时呢？",
        "那不是不超过5天呢？",
        "超过 5 天及以上呢？",
        "平均访问 5 天呢？",
        "最大延迟5天？",
        "一个月呢？",
        "超过 -5 天呢？",
        "那5天半呢？",
        "延迟5天呢？",
        "准许总计5天吗？",
        "没超过5天呢？",
        "5天还是6天？",
    ]:
        assert ask(q, refinements(q), NOTE) is None, q
    assert ask("5天呢？", ("上行", "5天"), NOTE) is None
    assert ask("5天呢？", ("4天",), NOTE) is None
    for q, op in [
        ("不超过 5 天呢？", "≤"),
        ("那 5 天及以上呢？", "≥"),
        ("那小于 3.5 天呢？", "<"),
        ("正好5天呢？", "="),
        ("超过5天呢？", ">"),
    ]:
        assert ask(q, refinements(q), NOTE).sign == op


def focus(q, **changes):
    return ReadingFocus(
        topic="访问",
        terms=("访问",),
        origin="continued",
        purpose="find",
        turn_id=uuid4(),
        refinements=refinements(q),
    ).model_copy(update=changes)


def test_a_single_nearby_limit_never_replaces_exact_evidence_or_joins_scope():
    q = "那访问3天呢？"
    rows = ["决定：关于访问的规则如下：", RULE.removeprefix("决定：")]
    rule = doc(rows)
    f = focus(q)
    assert not select(rule, f).items
    items = select(rule, f, question=q).items
    assert len(items) == 1 and len(items[0].details) == 1
    assert not select(rule, focus(q, origin="cleared"), question=q).items
    assert not select(rule, focus(q, purpose="status"), question=q).items
    assert not select(rule, focus(q, target="passage"), question=q).items
    assert not select(rule, focus(q, refinements=("3天", "下行")), question=q).items
    assert not select(rule, focus(q), question="其他人呢？").items
    another = doc(rows + ["决定：其他访问的规定如下：", rows[1].replace("5天", "6天")])
    assert not select(another, f, question=q).items
    exact = doc(rows + ["决定：访问3天应出示登记单。"])
    assert [x.body.pos for x in select(exact, f, question=q).items] == [2]


def test_adjusted_claim_needs_matching_source_and_note_boundary():
    fixture = doc([])
    note = ReadNote(
        text=NOTE,
        pipeline=SPLIT_VERSION,
        model="diagnostic",
        model_sha256="a" * 64,
        request_sha256="b" * 64,
        response_sha256="c" * 64,
        source_key="d" * 64,
    )
    point = ReadPoint(
        category="decision",
        summary="general and exception",
        labels=("a", "b"),
        continuation=("b",),
        note=note,
    )
    group = SourceBrief(source=fixture.source, points=(point,))

    def answer(q, text=RULE):
        reading = SimpleNamespace(
            focus=focus(q),
            documents=(group,),
            request=SimpleNamespace(question=q),
            model_copy=lambda update: SimpleNamespace(**update),
        )
        out = highlights(reading, (Excerpt(label="b", text=text),))
        assert out.claims[0].labels == ("a", "b")
        return out.claims[0].text

    assert "适用例外" in answer("那最多5天呢？")
    assert "不在这条例外内" in answer("访问超过5天呢？")
    assert "符合数值条件" in answer("访问3天呢？")
    assert "还要看具体数值" in answer("访问至少5天呢？")
    assert "正好5天符合数值条件，超过5天则不符合。" in answer("访问至少5天呢？")
    assert "可选登记" not in answer("访问超过5天呢？")
    assert "其他例外待定" in answer("访问超过5天呢？")
    assert "符合数值条件" in answer("访问正好0天呢？")
    for changed in ["低于5天", "至多5小时", "不少于5天"]:
        assert answer("那5天呢？", RULE.replace("不超过5天", changed)).endswith(NOTE)
    for q in ["所有人都要登记吗？", "平均访问5天？", "5小时呢？", "访问5天或6天呢？", "那延迟5天呢？"]:
        assert answer(q).endswith(NOTE)
