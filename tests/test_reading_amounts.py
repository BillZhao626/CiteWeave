"""Chinese fee questions in fictional passages. No live model required."""

import pytest
from pydantic import ValidationError
from test_reading_comparison import compare, heading

from citeweave.briefing.contract import ReadResult

CASES = [
    ("退差旅票的手续费是多少？", "退差旅票时，手续费为 15 元。", True),
    ("退差旅票的手续费是多少？", "退差旅票时，退款为 270 元。", False),
    ("讲座的报名费多少钱？", "讲座的报名费为 19 元，餐费另付。", True),
    ("讲座的报名费多少钱？", "讲座免报名费。茶点另收 20 元。", False),
    ("报修电脑要交多少押金？", "报修电脑只需要支付检测费 40 元。", False),
    ("展板损坏要赔多少钱？", "展板损坏时，押金 100 元将退还。", False),
    ("展板损坏要赔多少钱？", "展板损坏须赔偿 200 元。", True),
    ("退款能退多少元？", "退款金额待确认，配送费为 6 元。", False),
    ("退款能退多少元？", "本次退款将退回 60 元。", True),
    ("车票补贴有多少钱？", "车票每人限补贴 45 元。", True),
    ("自行车的日租金多少元？", "自行车的日租金为 30 元。", True),
    ("自行车的日租金多少元？", "自行车的押金是 200 元。", False),
    ("保险费是多少钱？", "保险费另行协商，赔付标准为 500 元。", False),
    ("保险费是多少钱？", "本月保险费为 53 元。", True),
    ("园区的押金为多少元？", "园区不收押金，每次需要 5 元的入园费。", False),
    ("票价是多少元？", "票价为每人 28 元，含讲解服务。", True),
    ("商店的充值金额是多少？", "商店的充值金额为 80 元。", True),
    ("手册的售价多少钱？", "手册的售价另行通知，快递费 8 元。", False),
]


def read(q, *lines):
    other = [heading("休息区"), "场内的饮用水可以自行取用。"]
    return compare([heading("服务说明"), *lines], other, q)


def marked(view):
    excerpts = {e.label: e.text for e in view.excerpts}
    return [excerpts[m.label][m.start : m.end] for c in view.reading.claims for m in c.marks]


@pytest.mark.parametrize("q,line,numeric", CASES)
def test_stated_amount_or_status_never_uses_a_neighboring_value(q, line, numeric):
    view = read(q, line)
    assert view.reading.focus.amount_terms
    spans = marked(view)
    assert any("元" in v for v in spans) is numeric
    if numeric or any(s in line for s in ("免报名费", "待确认", "另行", "不收押金")):
        assert spans and all(v in line for v in spans)
        assert view.reading.claims[0].quotes
    else:
        assert not spans and not view.reading.claims
        assert "未找到直接说明" in view.reading.guidance


def test_competing_charges_separate_under_one_subject():
    q = "会场的租金和押金分别多少元？"
    view = read(q, "会场的租金每天 90 元。", "会场的押金为 0 元。")
    assert marked(view) == ["会场的租金每天 90 元", "会场的押金为 0 元"]
    assert not marked(read("会场的租金多少元？", "会场的押金抵扣租金 80 元。"))


def test_reintroduced_number_or_shifted_highlight_fails_on_reopen():
    view = read("报名费多少钱？", "资料说明。讲座免报名费，茶点另收 20 元。")
    assert marked(view) == ["讲座免报名费"]
    for patch in ({"start": 0}, {"end": 140}, {"label": "E1"}):
        raw = view.model_dump(mode="json")
        raw["reading"]["claims"][0]["marks"][0].update(patch)
        with pytest.raises(ValidationError, match="reading_amount_mark_invalid"):
            ReadResult.model_validate(raw)
