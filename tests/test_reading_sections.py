"""Original non-provider examples for local, source-bound reading."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_desk import doc

from citeweave.briefing import guide
from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.guide_origins import _basis, opening
from citeweave.briefing.guide_units import paragraphs
from citeweave.briefing.paragraphs import complete_runs
from citeweave.briefing.sources import references


def pieces():
    content = ("Demo 📚. Our new format was ", "faster than the old one.")
    line = "".join(content)
    blocks = [dict(block_id=str(i), text=p) for i, p in enumerate(content)]
    hints = {}
    offset = 0
    for block in blocks:
        stop = offset + len(block["text"])
        loc = dict(
            part="word/document.xml",
            path="/document/body/p[7]",
            part_sha256="a" * 64,
            kind="paragraph",
            role="BODY",
            math_count=0,
            segmented=True,
            quote_offset_basis="canonical_segment_codepoints",
            representation_start=offset,
            representation_end=stop,
            representation_sha256=sha256(line.encode()).hexdigest(),
            source_unit_segment_count=2,
            source_unit_codepoint_length=len(line),
            paragraph_style="Normal",
        )
        hints[block["block_id"]] = dict(
            native_locator=loc,
            source_format="DOCX",
            representation_complete=True,
            representation_scope="SOURCE_UNIT_FRAGMENT",
            coverage_gap_indices=[],
        )
        offset = stop
    return content, blocks, hints


def test_whole_native_proof_or_no_quote():
    content, blocks, hints = pieces()
    assert complete_runs(blocks, hints) == ((0, content),)
    for bad in (
        blocks[:1],
        blocks[::-1],
        blocks + blocks,
        blocks[:1] + [dict(blocks[1], text="A wrong ending")],
    ):
        assert complete_runs(bad, hints) == ()
    for change in (
        dict(excluded="field"),
        dict(coverage_gap_indices=[0]),
        dict(representation_complete=False),
    ):
        altered = deepcopy(hints)
        altered["1"].update(change)
        assert complete_runs(blocks, altered) == ()
    for change in (
        dict(math_count=1),
        dict(path="/document/body/p[8]"),
        dict(kind="footnote"),
        dict(table_path="table"),
        dict(representation_start=12),
        dict(representation_end=13),
        dict(part="word/footer.xml"),
        dict(role="HEADER"),
        dict(source_unit_segment_count=3),
        dict(part_sha256="b" * 64),
        dict(representation_sha256="c" * 64),
        dict(segmented=False),
    ):
        altered = deepcopy(hints)
        altered["1"]["native_locator"].update(change)
        assert complete_runs(blocks, altered) == ()
    masked = doc([("", {"eligible": False, "boundary": True})] * 2, "UNCLASSIFIED")
    d = replace(masked, runs=complete_runs(blocks, hints))
    whole = d.with_paragraphs()
    assert not any(p.eligible for p in d.units)
    assert len(paragraphs(whole)) == 1 and paragraphs(whole)[0].text == "".join(content)
    with pytest.raises(HTTPException) as err:
        references(None, (whole,), {(d.source.version_id, 1): "E1"})
    assert err.value.detail == "reading_partial_paragraph"


def call(rows, q, kind="UNCLASSIFIED", prior=None):
    docs = (doc(rows, kind),)
    return guide.build(
        docs, ReadRequest(version_ids=(docs[0].source.version_id,), question=q), uuid4(), prior
    )


HEAD = {"level": 1}
PAPER = [
    "A study of two data stores",
    "In this study we measure the cost of short writes.",
    ("Introduction", HEAD),
    "This is an example.",
    ("Results under a warm cache", HEAD),
    "Under a warm cache Lake was faster than Cove. Cold results were not measured.",
]


def test_comparison_needs_both_arguments_in_the_same_result_and_a_section():
    q = "Lake 和 Cove 有什么区别？"
    f, p = call(PAPER, q)
    assert f.purpose == "compare" and f.terms == ("Lake", "Cove")
    assert [i for _, i in p.wanted] == [4, 5]
    start, end = tuple(p.documents[0].points[-1].display_range.model_dump().values())
    assert PAPER[-1][start:end] == "Under a warm cache Lake was faster than Cove."
    for bad in (
        "Lake was measured. Cove was faster than Rain.",
        "Lake and Cove both ran correctly.",
        "Lake was faster than Covet.",
        "Lake was faster than Cove-2.",
    ):
        assert call([*PAPER[:-1], bad], q) is None
    assert call([*PAPER[:3], PAPER[-1]], q) is None
    assert call(PAPER, q, kind="MEETING_RECORD") is None
    for ask in ("只看第一段，Lake 和 Cove 的差别？", "请帮我总结另一篇 Radio 的结果", "这篇有何例外？"):
        assert call(PAPER, ask) is None


@pytest.mark.parametrize(
    "text",
    [
        "We recommend a journal for bonds issued since last July.",
        "We recommend tracking changes since the event began.",
        "We do not recommend changing it because demand grew.",
        "We recommend it, but not because space is limited.",
        "We withdrew the suggestion to reduce delays.",
        "We recommend leaving since the exhibit has been moved.",
        "我们不是因为天气才建议暂停发货。",
    ],
)
def test_causal_boundary_is_shared_with_the_signed_reader(text):
    assert _basis(text) is None


def test_reason_factor_and_aim_are_separate_roles():
    assert _basis("We propose two desks since one is inadequate.") == "建议和原因"
    assert _basis("We propose one plan taking into account cost and demand.") == "建议中要求权衡的因素"
    assert _basis("We propose a backup in order to save time.") == "建议和预期目的"


def submission(author="West Press", proposal="Proposal 1: Print a pocket edition."):
    return [
        "Review meeting",
        "Submitted by: " + author,
        "Title: Publication plan",
        "Document for: Discussion",
        ("Plan", HEAD),
        proposal,
        ("Summary", HEAD),
        proposal,
    ]


def test_title_need_not_be_first_or_before_source_but_must_be_unique():
    rows = submission()
    for a, b in ((1, 2), (2, 1)):
        v = [rows[0], rows[a], rows[b], *rows[3:]]
        f, p = call(v, "这份材料主要讲了什么？")
        source = p.documents[0]
        assert f.target == "section-guide-v1" and source.source.publisher is None
        assert source.source.kind == "UNCLASSIFIED"
        assert len([s for s in source.points if s.category == "proposal"]) == 1
        assert [n for _, n in p.wanted] == [a, b, 3, 5]
    for bad in (
        ["Source: East Press", *rows],
        ["Title: Something else", *rows],
        [*rows[:2], ("unread", {"eligible": False}), *rows[2:]],
        rows[1:3] + rows[4:],
    ):
        assert opening(paragraphs(doc(bad, "UNCLASSIFIED"))) is None


def test_version_change_needs_real_same_document_and_repeats_no_retired_text():
    old = doc(submission(), "UNCLASSIFIED")
    new = doc(submission(), "UNCLASSIFIED")
    new = replace(new, source=new.source.model_copy(update={"sequence": 2}))
    ids = (old.source.version_id,)
    q = ReadRequest(version_ids=ids, question="这份文档主要说了什么？")
    turn = uuid4()
    f, p = guide.build((old,), q, turn, None)
    refs = tuple(
        SimpleNamespace(label=k, text_sha256=sha256(old.units[i].text.encode()).hexdigest())
        for (_, i), k in p.wanted.items()
    )
    prior = SimpleNamespace(
        documents=p.documents, id=turn, thread_id=turn, request=q, effective_ids=ids, references=refs, focus=f
    )
    r = ReadRequest(
        version_ids=(new.source.version_id,),
        thread_id=turn,
        expected_head=turn,
        question="新版的建议和之前一样吗？",
    )
    assert guide.build((new,), r, uuid4(), prior) is None
    _, result = guide.build((new,), r, uuid4(), prior, same_document=True)
    assert "逐字相同" in result.guidance and "不能据此判断全文一致" in result.guidance
    assert {v for v, _ in result.wanted} == {new.source.version_id}
    changed = doc(submission(proposal="Proposal 1: Delay the print run."), "UNCLASSIFIED")
    changed = replace(changed, source=new.source)
    _, different = guide.build((changed,), r, uuid4(), prior, same_document=True)
    assert "不完全相同" in different.guidance
    assert (
        guide.build(
            (new,), r.model_copy(update={"question": "回到上一版的建议"}), uuid4(), prior, same_document=True
        )
        is None
    )


def test_demonstrative_does_not_override_a_concrete_or_negative_selector():
    ds = [doc(submission(), "UNCLASSIFIED") for _ in range(2)]

    def select(q, n=1, enabled=True):
        docs = tuple(d.source for d in ds[:n])
        req = ReadRequest(version_ids=tuple(d.version_id for d in docs), question=q)
        return resolve_choice(docs, req, uuid4(), None, deictic=enabled)

    text = "纸业社在这版提案中有什么建议？"
    assert select(text, enabled=False).issue and not select(text).issue
    assert select(text, 2).issue and select("六月版里提了什么？").issue
    assert select("别看这版里的内容").issue


def test_record_name_never_replaces_an_explicit_subject_or_unverified_number():
    d = doc(["Title: Draft Meeting Report #88", "Opening"])
    d = replace(d, source=d.source.model_copy(update={"filename": "Report of SYM#88.docx"}))

    def active(question, document=d):
        req = ReadRequest(question=question, version_ids=(document.source.version_id,))
        f, _ = route(req, uuid4(), None)
        return guide.whole_record((document,), question, f)

    q = "这次 SYM 会议主要讨论了什么？"
    assert not active(q).terms
    assert active(q, replace(d, source=d.source.model_copy(update={"filename": "SYM#77.docx"}))).terms
    assert active("这次 SYM 会议主要讨论了哪些 CRC 的改动？").terms
