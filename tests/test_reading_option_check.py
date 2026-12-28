"""Independent, authored count/decision controls. No model and no radio files."""

from uuid import uuid4

import pytest
from test_reading_headers import plain

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest

HEADER = [
    "Source: Mill Road",
    "Title: Draft Report of Council #15",
    "December 11, 2038",
    "Document for: review",
    ("水质检查", {"level": 1}),
]
LEAD = (
    "For POND with water depth greater than 37 cm, the sample count "
    "will be selected from the following alternatives at Council #16."
)
BODY = [
    "Decision:",
    LEAD,
    "Alternative D: 11",
    "Alternative F: 24",
    "Note: The need for more samples needs to be confirmed by the lab.",
]
QUESTION = "这次会议已经同意采样二十四次了吗？"


def answer(question=QUESTION, body=BODY, head=HEADER, **fields):
    source = plain([*head, *body], **fields)
    ask = ReadRequest(question=question, version_ids=[source.source.version_id])
    return guide.option_check((source,), ask, uuid4())


@pytest.mark.parametrize(
    ("question", "attribute", "value"),
    [
        (QUESTION, "sample count", "24"),
        ("批准抽样十一次了吗？", "sample count", "11"),
        ("会上同意扫描24次吗", "scan limit", "24"),
        ("同意复测十一次吗？", "retest count", "11"),
        ("会议是否通过重复11次？", "repetition limit", "11"),
        ("会上通过把inspection count设为24了吗？", "inspection count", "24"),
    ],
)
def test_a_closed_option_is_not_adoption(question, attribute, value):
    body = [s.replace("sample count", attribute).replace("more samples", "more checks") for s in BODY]
    focus, result = answer(question, body)
    assert focus.purpose == "status" and focus.terms == (attribute,)
    assert focus.origin == "explicit"
    assert "#15 报告草案" in result.title
    assert all(
        s in result.guidance
        for s in [
            "不能证明已同意",
            f"{value} 只是 {attribute} 的候选值",
            "超过 37 cm",
            "POND",
            "Council #16",
            "11、24",
            "the lab",
            "more checks",
        ]
    )
    assert [n for _, n in result.wanted] == [5, 6, 7, 8, 9, 1, 2, 4]
    assert result.documents[0].points[0].labels == ("E1", "E2", "E3", "E4", "E5")


@pytest.mark.parametrize(
    "question",
    [
        "同意24次了吗？",
        "会议同意采样24次。",
        "同意采样24次",
        "会议同意采样24秒吗？",
        "同意扫描24次了吗？",
        "同意对另一湖区采样24次吗？",
        "没有同意采样24次吧？",
        "如果会议批准采样24次怎么办？",
        "同意采样24次和复测11次吗？",
        "旧版会议同意采样二十四次了吗",
        "批准采样16次了吗？",
        "会上同意采样37次？",
        "会上批准将sample limit定为24了吗？",
        "会上同意把sample count定为24次吗？",
        "已经同意采样24.0次了吗？",
        "同意采样十一次还是二十四次?",
        "批准采样次数上限是24？",
    ],
)
def test_equal_digits_and_other_quantities_are_not_confirmation(question):
    assert answer(question) is None


@pytest.mark.parametrize(
    "body",
    [
        BODY[:-1],
        [*BODY[:-1], ("gap", {"eligible": False}), BODY[-1]],
        [*BODY[:2], "Alternative D: 24", *BODY[2:]],
        [*BODY[:3], "Alternative H: 11", *BODY[3:]],
        [*BODY[:3], "Other row", *BODY[3:]],
        [*BODY, "Alternative Z: 54"],
        [*BODY, "Note: New exception follows."],
        [*BODY, ("Another trial", {"level": 2}), *BODY],
        [*BODY, ("Changes", {"level": 2}), "Decision:", "Superseded."],
        [*BODY, "Council approved 24."],
        [*BODY, "Council revoked this plan."],
        [*BODY, "For another lake the sample count is 24."],
        [*BODY, "The author retracts these choices."],
        [*BODY, "最后改为24次。"],
        [*BODY, "The options were withdrawn."],
        ["Agreement:", LEAD.replace("will be", "was"), *BODY[2:]],
        ["Agreement:", LEAD.replace("will be", "will not be"), *BODY[2:]],
        ["Agreement:", LEAD.replace("sample count", "sample duration"), *BODY[2:]],
        ["Agreement:", LEAD.replace("will be", "is"), *BODY[2:]],
        [*BODY[:-1], BODY[-1].replace("lab", "lab if requested")],
    ],
)
def test_no_detached_number_truncated_condition_or_contested_status(body):
    assert answer(body=body) is None


def test_selecting_another_document_does_not_reuse_an_answer():
    a, b = plain([*HEADER, *BODY]), plain([*HEADER, *BODY])
    ask = ReadRequest(question=QUESTION, version_ids=[a.source.version_id])
    assert guide.option_check((b,), ask, uuid4()) is None
    assert guide.option_check((a, b), ask, uuid4()) is None
    assert answer(head=[HEADER[0], "Title: Proposal for Council #15", *HEADER[2:]]) is None
    assert answer(head=[HEADER[0], "Title: Proposal on Draft Report of Council #15", *HEADER[2:]]) is None
    assert answer(body=[*BODY, "For another lake the sample count is 240."])
    assert answer(gaps=1) is None
    assert answer(publisher="Another source") is None
    assert answer(format="MARKDOWN") is None
    assert guide.scoped((a,), ask, uuid4(), None) is None
