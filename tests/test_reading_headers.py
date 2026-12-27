"""Fictional controls for locally confirmed opening descriptions. No API calls."""

from dataclasses import replace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import doc
from test_reading_proceedings import data, trial

from citeweave.briefing.contract import HeaderCheck, ReadRequest
from citeweave.briefing.header_sources import inspect_header

TITLE = "标题：展品包装提案"
BYLINE = "提交方：西坪纸业"
MEETING = "溪岸展览第7次会议报告草案"


def plain(rows, **extra):
    d = doc(rows, kind="UNCLASSIFIED")
    return replace(
        d, source=d.source.model_copy(update={"catalogue_status": None, "version_label": None, **extra})
    )


def test_authored_advice_without_an_identified_proposal_is_not_an_issuer_registry():
    assert not inspect_header(plain(["标题：活动执行建议", BYLINE, "建议：周末送达。"]))
    assert inspect_header(plain(["标题：活动执行提案", BYLINE, "建议：周末送达。"]))


def test_reading_only_title_proof_binds_the_opening_and_version():
    a = plain([MEETING, "会议决定：上报时间为每周一。"])
    b = plain([TITLE, BYLINE, "提案：使用可回收包装。"])
    one = inspect_header(a)
    two = inspect_header(b)
    assert one and one.kind == "MEETING_RECORD" and one.title == MEETING and one.publisher is None
    assert two and two.kind == "VENDOR_CONTRIBUTION" and two.publisher == "西坪纸业"
    assert (two.title_location, two.byline_location, two.byline) == ("para-0", "para-1", BYLINE)
    assert one == inspect_header(a)
    variants = [
        replace(b, source=b.source.model_copy(update={name: value}))
        for name, value in [
            ("source_sha256", "8" * 64),
            ("canonical_sha256", "9" * 64),
            ("version_id", uuid4()),
        ]
    ] + [
        replace(b, units=(b.units[0], replace(b.units[1], **change)))
        for change in (dict(text="提交方：远港纸业"), dict(block_id="moved"), dict(location="elsewhere"))
    ]
    for d in variants:
        card = inspect_header(d)
        assert card and card.digest != two.digest
    assert a.source.kind == b.source.kind == "UNCLASSIFIED"
    assert a.source.version_label is None and b.source.publisher is None


@pytest.mark.parametrize(
    "rows",
    [
        [],
        ["第六次郊游"],
        ["Meeting notes"],
        ["会议讨论。", MEETING],
        ["第4次会议与第5次会议报告草案"],
        [MEETING, MEETING],
        [MEETING, BYLINE],
        ["尚未确认", TITLE, BYLINE],
        [TITLE],
        [TITLE, "提交方：未知"],
        [TITLE, "提交方：x@example.org"],
        [TITLE, "提交方：甲\u202e乙"],
        [TITLE, "提交方：甲乙", "来源：丙丁"],
        [TITLE, ("提交方：甲乙", dict(table=True))],
        [TITLE, ("正文", dict(level=2)), BYLINE],
        [TITLE, ("", dict(boundary=True)), BYLINE],
        [TITLE, BYLINE, "提交方："],
        [TITLE, BYLINE] + ["说明"] * 26 + ["提交方：海湾纸业"],
        [MEETING] + ["记录"] * 24 + ["溪岸展览第8次会议报告"],
        [("摘要", dict(eligible=False)), MEETING],
        [(MEETING, dict(table=True))],
    ],
)
def test_do_not_guess_from_a_filename_later_quote_or_ambiguous_header(rows):
    assert inspect_header(plain(rows)) is None


@pytest.mark.parametrize(
    "protected",
    [
        {"format": "PDF"},
        {"format": "XLSX"},
        {"kind": "RESEARCH_PROPOSAL"},
        {"catalogue_status": "UNKNOWN"},
        {"version_label": "tagged"},
        {"publisher": "Registered"},
    ],
)
def test_never_replace_a_catalogued_source_or_an_unsupported_layout(protected):
    assert inspect_header(plain([TITLE, BYLINE], **protected)) is None


def test_header_selection_is_an_ordered_subset_and_legacy_fingerprints_do_not_change():
    a, b, c = uuid4(), uuid4(), uuid4()

    def check(x):
        return HeaderCheck(version_id=x, digest="b" * 64)

    old = ReadRequest(question="会上有哪些提议？", version_ids=(a, b))
    assert "header_checks" not in old.model_dump(mode="json")
    request = ReadRequest(question=old.question, version_ids=(a, b), header_checks=(check(b),))
    assert request.header_checks == (check(b),)
    assert ReadRequest.model_validate_json(request.model_dump_json()) == request
    for seq in [(b, a), (c,), (b, b)]:
        with pytest.raises(ValidationError):
            ReadRequest(question=old.question, version_ids=(a, b), header_checks=tuple(check(i) for i in seq))
    with pytest.raises(ValidationError):
        HeaderCheck.model_validate({**check(a).model_dump(), "kind": "MEETING_RECORD"})


def test_keep_two_explicit_records_and_qualifications_without_rewriting_v2():
    first = doc(
        [
            MEETING,
            ("样品留存", {"level": 2}),
            "待定：样品是否留存三个月，留待下次会议讨论。",
            ("门票价格", {"level": 2}),
            "待定：是否收费。",
        ]
    )
    last = doc(
        [
            "溪岸展览第8次会议报告草案",
            ("样品留存", {"level": 2}),
            "会议决定：只在冬季试行两个月。",
            "待定：全年留存的时间尚未确定。",
        ]
    )
    docs = (last, first)
    pair = trial(docs, "两份会议报告里，样品留存怎么定的？")
    assert pair
    focus, plan = pair
    assert focus.report_view == "section-v3"
    _, claims = data(docs, pair)
    assert len(claims) == 3
    assert [c.quotes[0] for c in claims] == [
        plan.wanted[(d.source.version_id, i)] for d, i in [(first, 2), (last, 2), (last, 3)]
    ]
    assert (first.source.version_id, 4) not in plan.wanted
    _, legacy = data(docs, (focus.model_copy(update={"report_view": "section-v2"}), plan))
    assert len(legacy) == 1 and legacy[0] == claims[1]
    assert not trial(
        (first, doc(["第9次会议报告", ("其他事项", dict(level=2)), "会议决定：异地试行。"])),
        "两份会议报告里，样品留存怎么定的？",
    )
