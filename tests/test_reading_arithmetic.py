"""Small fictional rules and reports. No source data, credentials or provider."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import sample

from citeweave.briefing.arithmetic import calculate, party
from citeweave.briefing.contract import (
    Excerpt,
    Measure,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    ReadResult,
    Reference,
    SourceBrief,
)

HOURS = ("档案室每周二08:30至12:00开放。", "档案室每周二9时至13时开放。")
LIMITS = ("每次报名至多登记两人。", "每次报名至多登记四人，含本人。")


def pair(
    texts=HOURS,
    q="两份资料的时段相差多久？",
    target="clock",
    headings=("时段", "时段"),
    category="mention",
    filters=(),
):
    docs, refs, excerpts, claims = [], [], [], []
    for i, text in enumerate(texts):
        source = sample("UNCLASSIFIED")
        labels = (f"H{i}", f"B{i}")
        for k, v in zip(labels, (headings[i], text), strict=True):
            refs.append(
                Reference(
                    label=k,
                    version_id=source.version_id,
                    ordinal=len(refs),
                    location=k,
                    block_id=k,
                    section=headings[i],
                    evidence_ids=[uuid4()],
                    text_sha256=sha256(v.encode()).hexdigest(),
                )
            )
            excerpts.append(Excerpt(label=k, text=v))
        point = ReadPoint(labels=labels, summary="lead", category=category)
        docs.append(SourceBrief(source=source, points=[point]))
        claims.append(ReadClaim(text="原文", labels=labels, quotes=labels[1:]))
    tid = uuid4()
    b = Reading(
        id=tid,
        thread_id=tid,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=ReadRequest(question=q, version_ids=[d.source.version_id for d in docs]),
        focus=ReadingFocus(
            topic=headings[0],
            terms=[headings[0]],
            origin="matched",
            turn_id=tid,
            purpose="find",
            target=target,
            refinements=filters,
        ),
        title="查阅",
        guidance="see original",
        claims=tuple(claims),
        documents=tuple(docs),
        references=tuple(refs),
        suggestions=(),
    )
    calc = calculate(b, tuple(excerpts))
    return ReadResult(reading=b.model_copy(update={"calculation": calc}), excerpts=tuple(excerpts))


def test_intervals_preserve_ordinal_direction_and_source_clock():
    a = pair().reading.calculation
    assert a.kind == "schedule" and "多 30 分钟" in a.result and "周二" in a.result
    assert "晚 30 分钟" in a.detail and "晚 1 小时" in a.detail
    assert [m.value for m in a.measures] == [210, 240]
    assert a.measures[0].start_minute == 510 and a.measures[0].end_minute == 720
    assert "少 30 分钟" in pair(HOURS[::-1]).reading.calculation.result
    assert "相同" in pair((HOURS[0], HOURS[0])).reading.calculation.result
    for changed in [
        "大厅每周二九时至十时开放。",
        "大厅每周二9时至13时开放。",
        "档案室每周三9时至13时开放。",
        "档案室每周二23时至1时开放。",
        "建议档案室每周二9时至13时开放。",
        "档案室每周二9时至13时开放。午休一小时。",
        "档案室每周二9时至13时开放，14时至16时开放。",
        "档案室每周二9时至13时开放，仅限管理员。",
        "档案室每周二9时至13时开放。该安排尚未批准。",
    ]:
        assert pair((HOURS[0], changed)).reading.calculation is None, changed
    for patch in [
        dict(headings=("开放", "考试")),
        dict(q="查看时间"),
        dict(category="open"),
        dict(filters=("周日",)),
    ]:
        assert pair(**patch).reading.calculation is None


def test_attendees_are_explicit_and_total_is_separate_from_allowance():
    counts = {
        "我和两位同事": 3,
        "小组有3人，加上我呢？": 4,
        "我带上十一位同学": 12,
        "本人加二十五名同伴": 26,
        "我和三个朋友一起去呢？": 4,
    }
    for q, want in counts.items():
        assert party(q) == want
        result = pair((LIMITS[1],), q, "people").reading.calculation
        assert result.kind == "party" and f"共 {want} 人" in result.result
        assert result.measures[0].value == 4
        assert "无法确认实际余位" in result.detail
    for q in [
        "一共三个朋友",
        "我不去，两个朋友",
        "我和三位同学，再带一个孩子",
        "我和两位朋友或三位同学",
        "我和三位同事各自登记",
        "我和两个朋友，我不计入",
        "四人同行",
        "我和1.5个朋友",
        "本人加-1人",
        "不是我和三个朋友",
    ]:
        assert party(q) is None, q
    for v in (
        LIMITS[0],
        "每次报名至多登记4人，不包括本人。",
        "每次报名最多登记4人。签到时计入本人。",
        "每次报名至多登记4人，含本人，但允许5人。",
    ):
        assert pair((v,), "我和3位队友", "people").reading.calculation is None
    x = pair(LIMITS, "人数上限有什么变化？", "people").reading.calculation
    assert x.kind == "capacity" and "多 2 人" in x.result
    assert (
        pair((LIMITS[0], LIMITS[1].replace("报名", "订房")), "名额差多少？", "people").reading.calculation
        is None
    )


def test_bound_operands_verified_on_hydration_and_legacy_answers_are_stable():
    checked = pair()
    old = checked.model_dump(mode="json")
    del old["reading"]["calculation"]
    assert ReadResult.model_validate(old).reading.calculation is None
    for patch in [dict(label="H1"), dict(label="B1"), dict(start_minute=0), dict(end_minute=1441)]:
        tampered = checked.model_dump(mode="json")
        tampered["reading"]["calculation"]["measures"][0].update(patch)
        with pytest.raises(ValidationError):
            ReadResult.model_validate(tampered)
    with pytest.raises(ValidationError):
        Measure(label="b", value=9, start_minute=30)
    changed = checked.model_dump(mode="json")
    changed["reading"]["calculation"]["result"] = "编造结论"
    with pytest.raises(ValidationError, match="reading_calculation_invalid"):
        ReadResult.model_validate(changed)
