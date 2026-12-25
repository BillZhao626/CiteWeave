"""Same-source controls for the two-document comparison. Fictional records."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import doc

from citeweave.briefing.compose import compose
from citeweave.briefing.contract import Excerpt, Reading, ReadRequest, ReadResult, Reference
from citeweave.briefing.focus import route
from citeweave.briefing.highlights import highlights
from citeweave.briefing.passages import bind_question


def heading(label):
    return (label, {"level": 1})


def compare(left, right, question="这两份的主要区别有哪些？"):
    ds = tuple(doc(s, kind="UNCLASSIFIED") for s in (left, right))
    req = ReadRequest(question=question, version_ids=tuple(d.source.version_id for d in ds))
    tid = uuid4()
    f, msg = route(req, tid, None)
    f, msg = bind_question(ds, req, tid, f, msg)
    plan = compose(ds, f, msg, question=question)
    refs, ex = [], []
    for (v, ordinal), k in plan.wanted.items():
        d = ds[req.version_ids.index(v)]
        u = d.units[ordinal]
        refs.append(
            Reference(
                label=k,
                version_id=v,
                ordinal=u.pos,
                location=u.location,
                section=d.heading(u),
                block_id=u.block_id,
                evidence_ids=(uuid4(),),
                text_sha256=sha256(u.text.encode()).hexdigest(),
            )
        )
        ex.append(Excerpt(label=k, text=u.text))
    reading = Reading(
        id=tid,
        thread_id=tid,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=req,
        focus=f,
        title=plan.title,
        guidance=plan.guidance,
        documents=plan.documents,
        claims=(),
        references=tuple(refs),
        suggestions=plan.suggestions,
    )
    actual = highlights(reading, tuple(ex))
    return ReadResult(reading=Reading.model_validate(actual.model_dump(mode="json")), excerpts=tuple(ex))


def test_compare_uses_whole_sections_even_if_reordered_and_does_not_apply_unmatched_rules():
    shared = [heading("通知"), "场地以当日公告为准。"]
    a = [
        heading("放映时间"),
        "礼堂每周五10时至12时开放。",
        "场外服务另见说明。",
        heading("票务"),
        "当日凭票自选座。",
    ]
    b = [heading("放映时间"), "礼堂每周五10时至13时开放。", "仍须出示证件。"]
    r = compare([*shared, *a], [*b, *shared])
    view = r.reading
    words = {x.label: x.text for x in r.excerpts}
    assert len(view.compared) == 2
    first, last = view.compared
    assert all(words[k] == "放映时间" for k in first.headings)
    assert last.same_wording and not first.same_wording
    assert len(view.claims) == 6
    assert "A 有 1 节" in view.guidance
    assert "票务" not in words.values()
    assert "仍须出示证件。" in words.values()
    assert all(len(c.quotes) == 1 for c in view.claims)
    assert "多 1 小时" in first.calculation.result
    reverse = compare([*b, *shared], [*shared, *a])
    assert "少 1 小时" in reverse.reading.compared[0].calculation.result
    assert [v.same_wording for v in reverse.reading.compared] == [False, True]
    for change in ("heading", "quotation", "result", "omission", "source", "inversion"):
        data = r.model_dump(mode="json")
        bdy = data["reading"]
        pair = bdy["compared"][0]
        if change == "heading":
            pair["headings"].reverse()
        if change == "quotation":
            data["excerpts"][0]["text"] = "unrelated"
        if change == "result":
            pair["calculation"]["result"] = "多 3 小时"
        if change == "omission":
            bdy["claims"].pop()
        if change == "source":
            bdy["references"][-1]["section"] = "其他标题"
        if change == "inversion":
            bdy["claims"].reverse()
        with pytest.raises(ValidationError):
            ReadResult.model_validate(data)


@pytest.mark.parametrize(
    "second",
    [
        [heading("器材"), "申请人需要提供身份证件。", heading("器材"), "请在领取后完成登记。"],
        [heading("器材"), ("隐藏条款", {"eligible": False}), "证件将在退场后按时归还。"],
        [heading("器材"), ("收费条款", {"table": True}), "证件将在退场后按时归还。"],
        [heading("器材"), ("面向住户", {"level": 2}), "证件将在退场后按时归还。"],
        [heading("器材"), *["定期清点并登记所有遗失物品。"] * 8],
        [heading("器材型号"), "现场开箱检查外观。"],
    ],
)
def test_ambiguous_or_incomplete_sections_fall_back_to_unpaired_quotes(second):
    r = compare([heading("器材"), "借用者登记后方可离开。"], second)
    assert not r.reading.compared
    assert "新增" not in r.reading.guidance


@pytest.mark.parametrize(
    "text",
    [
        "北楼每周三10时至14时开放。",
        "南楼每周三10时至15时开放，节假日除外。",
        "南楼每周三10时至15时开放。暂定。",
        "南楼每周三10时至15时开放，午间暂停。",
        "南楼每周五10时至15时开放。",
    ],
)
def test_paired_heading_alone_does_not_permit_arithmetic(text):
    r = compare([heading("使用时间"), "南楼每周三10时至14时开放。"], [heading("使用时间"), text])
    assert len(r.reading.compared) == 1 and r.reading.compared[0].calculation is None


def test_a_short_text_exception_cannot_be_skipped():
    r = compare(
        [heading("春季安排"), "南楼每周三10时至14时开放。"],
        [heading("春季安排"), "南楼每周三10时至16时开放。", "节假日除外。"],
    )
    assert len(r.reading.compared) == 1 and r.reading.compared[0].calculation is None
    assert r.excerpts[-1].text == "节假日除外。"


def test_a_named_follow_up_does_not_enable_whole_document_alignment():
    a = [heading("门票政策"), "每次预约最多登记三人。", heading("线路"), "行李须放进独立储存柜。"]
    b = [heading("门票政策"), "每次预约最多登记五人。", heading("线路"), "行李须交专人保管。"]
    full = compare(a, b)
    assert "多 2 人" in full.reading.compared[0].calculation.result
    partial = compare(a, b, "对比门票政策，分别可登记多少人？")
    assert not partial.reading.compared and partial.reading.focus.terms
    assert not any("行李" in s.text for s in partial.excerpts)
