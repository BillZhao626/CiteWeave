"""Record order, current questions and older evidence. All content is original."""

import pytest
from pydantic import ValidationError
from test_reading_comparison import compare, heading

from citeweave.briefing.contract import ReadResult
from citeweave.briefing.series import ordered

OLDER = ["松塔工坊第九次会议纪要", heading("场地"), "流动展台使用时间待定。"]
LATER = [
    "松塔工坊第十次会议纪要",
    heading("场地"),
    "流动展台已通过验收，周一投入使用。",
    "是否增设咨询处，留待例会决定。",
]
QUESTION = "那哪些事情还没定？"


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("松塔工坊第12次会议纪要", "松塔工坊第9次会议纪要", (1, "ordinal")),
        ("风帆计划第十一期简报", "风帆计划第二十期简报", (0, "ordinal")),
        ("山茶周报 2026-02-10", "山茶周报 2025-12-15", (1, "date")),
        ("田野工作日志 2024年2月29日", "田野工作日志 2024年3月1日", (0, "date")),
        ("田野工作日志 2025年2月29日", "田野工作日志 2025年3月1日", None),
        ("山茶周报 2026-03-01", "山茶周报 2026-03-01", None),
        ("山茶周报 5月5日", "山茶周报 5月25日", None),
        ("彩虹会议第1次", "银河会议第2次", None),
        ("山茶周报 2026-01-01", "山茶简报 2026-02-03", None),
        ("第一次会议纪要", "第二次会议纪要", None),
        ("云岩第3次会议草案", "云岩第4次会议草案", None),
        ("云岩第二次会议2026-01-02", "云岩第三次会议2026-01-05", None),
        ("云岩第二次会议", "云岩第2次会议", None),
        ("2026-05-01 Airport Report", "2026-05-04 Airport Report", (0, "date")),
        ("云岩第二次会议", "云岩第二期会议", None),
    ],
)
def test_title_order_is_proved_within_one_series(a, b, expected):
    assert ordered(a, b) == expected


@pytest.mark.parametrize("swap", [False, True])
def test_pending_and_related_progress_retain_both_originals_and_ignore_pick_order(swap):
    left, right = (LATER, OLDER) if swap else (OLDER, LATER)
    answer = compare(left, right, QUESTION)
    b = answer.reading
    proof = b.record_order
    assert proof and proof.basis == "ordinal"
    quote = {e.label: e.text for e in answer.excerpts}
    assert quote[proof.later] == LATER[0] and quote[proof.earlier] == OLDER[0]
    assert [quote[c.quotes[0]] for c in b.claims] == [LATER[-1], LATER[-2], OLDER[-1]]
    assert [c.labels[0] for c in b.claims] == [proof.later, proof.later, proof.earlier]
    for mode in ("order", "basis", "role", "title", "position", "claim", "history"):
        data = answer.model_dump(mode="json")
        r = data["reading"]
        if mode == "order":
            r["record_order"]["earlier"] = proof.later
        if mode == "basis":
            r["record_order"]["basis"] = "date"
        if mode == "role":
            r["claims"][0]["text"] = "已获批准"
        if mode == "title":
            r["title"] = "现在的有效规定"
        if mode == "position":
            next(x for x in r["references"] if x["label"] == proof.later)["ordinal"] = 5
        if mode == "claim":
            r["claims"][0]["labels"][0] = proof.earlier
        if mode == "history":
            r["claims"].reverse()
        with pytest.raises(ValidationError):
            ReadResult.model_validate(data)


@pytest.mark.parametrize(
    "title",
    [
        "松塔工坊第九次会议纪要",
        "其他社团第十次会议纪要",
        "会议纪要",
        "松塔工坊第十次会议纪要（草案）",
        ("松塔工坊第十次会议纪要", {"eligible": False}),
    ],
)
def test_absent_title_mismatch_or_draft_does_not_use_filenames_or_order(title):
    b = compare(OLDER, [title, *LATER[1:]], QUESTION).reading
    assert not b.record_order and len(b.claims) == 2
    assert all(d.source.identity is None for d in b.documents)


@pytest.mark.parametrize(
    "text",
    [
        "流动展台若已通过验收，则交由大家使用。",
        "流动展台并非已经通过验收。",
        "建议大家把流动展台移至大厅。",
        "流动展台继续存放。研究室已通过验收。",
        "出口指示板已通过验收，周一投入使用。",
    ],
)
def test_no_automatic_closure_or_cross_object_match(text):
    answer = compare(OLDER, [*LATER[:2], text], QUESTION)
    b = answer.reading
    assert b.record_order
    assert [c.labels[0] for c in b.claims] == [b.record_order.earlier]
    assert "不能推断" in b.guidance


def test_late_unmentioned_is_distinct_from_decided():
    answer = compare(OLDER, [*LATER[:2], "本周只组织了一次展览。"], QUESTION)
    assert answer.reading.record_order
    assert len(answer.reading.claims) == 1
    assert not answer.reading.documents[1].points


def test_mixed_status_includes_a_late_pending_item_when_decisions_are_frequent():
    later = [*LATER[:2], *[f"会议决定改用第 {n} 种基础部件。" for n in range(7)], LATER[-1]]
    b = compare(OLDER, later, "有哪些已经明确，哪些还在讨论？").reading
    assert b.record_order and len(b.documents[1].points) == 5
    assert {p.category for p in b.documents[1].points} == {"open", "decision"}
    assert "最多展示" in b.guidance
