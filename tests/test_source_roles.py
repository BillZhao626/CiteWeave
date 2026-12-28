"""Independent English municipal planning and archives fixtures. No protected originals."""

from types import SimpleNamespace
from uuid import uuid4
from xml.etree import ElementTree as ET

import pytest
from test_reading_scoped_guides import NEXT, TARGET, Q, header, office, read, recent, section

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.grid_native import simple_word_tables
from citeweave.briefing.guide_scopes import check_only, resumable
from citeweave.office_parsing import W


def ask(files, q, parent=None, *, resume=None, reply=False):
    current = uuid4()
    req = ReadRequest(
        question=q,
        version_ids=tuple(p.source.version_id for p in files),
        thread_id=parent.thread_id if parent else None,
        expected_head=(uuid4() if reply else parent.id) if parent else None,
        reply_to=parent.id if parent and reply else None,
    )
    x = guide.scoped(tuple(files), req, current, parent, sources=True, resume=resume)
    if not x:
        return None
    f, p = x
    return SimpleNamespace(
        id=current,
        effective_ids=req.version_ids,
        request=req,
        thread_id=req.thread_id or current,
        focus=f,
        guide_revision="sources-v6",
        documents=p.documents,
        title=p.title,
        note=p.guidance,
        references=[
            SimpleNamespace(label=label, ordinal=n, version_id=v) for (v, n), label in p.wanted.items()
        ],
    )


def test_title_and_authorship_are_positive_evidence_not_decisions():
    d = recent()
    a = ask([d], "这是正式规范还是报告草案？")
    assert "题名" in a.title and "草案" in a.note and "正式规范" in a.note
    assert {r.ordinal for r in a.references} == set(range(4))
    assert all(p.category == "identity" for p in a.documents[0].points)
    a = ask([d], "谁提交了这份文件？")
    assert {r.ordinal for r in a.references} == {0, 1}
    assert ask([d], "第二份的署名是什么？") is None
    assert ask([d], "文件作者提出了哪些建议？") is None
    assert ask([d], "这个方案是不是正式标准？") is None
    assert ask([d], "假设这份会议报告是现行标准") is None
    assert ask([d], "上次那份报告是草案吗") is None


@pytest.mark.parametrize(
    "title",
    [
        "Response to Draft Report of Lab #2",
        "Not a draft",
        "Report on draft changes",
        "Draft Report of Lab #3 (withdrawn)",
        "Approved minutes",
        "Standard report metrics",
        "Not Draft Report of Lab #18",
    ],
)
def test_incidental_words_and_retracted_titles_are_not_active_reports(title):
    d = office(
        "Source: Town Works",
        "Title: " + title,
        "Document for: Approval",
        section("Records"),
        "Draft Report of Lab #12",
    )
    assert ask([d], "这份文档算正式标准吗？") is None


def test_no_duplicate_fields_or_embedded_header():
    h = header("7", "(May 2, 2030)")
    for body in [(*h, h[1]), (section("Appendix"), *h), (h[0], ("extra", {"eligible": False}), *h[1:])]:
        d = office(*body)
        assert ask([d], "这份文件是正式规范吗？") is None


def test_report_order_uses_masthead_dates_not_input_order_or_import_numbers():
    x = office(*header("62", "(December 2, 2030)"))
    y = office(*header("64", "(January 3, 2031)"))
    for pair in ([x, y], [y, x]):
        a = ask(pair, "这两份的会议日期和版本号一样吗？")
        assert a.note.index("#62") < a.note.index("#64") and "v4.2" in a.note
        assert a.effective_ids == tuple(d.source.version_id for d in pair)
        assert all(r.ordinal in (1, 2) for r in a.references)
    same = office(*header("64", "(December 20, 2030)"))
    invalid = office(*header("65", "(February 29, 2031)"))
    assert ask([x, same], "日期、版本？") is None
    assert ask([y, invalid], "日期、版本？") is None


def test_side_lookup_does_not_copy_technical_claims_or_advance_the_commit_head():
    d = recent()
    older = read([d], Q)
    check = ask([d], "这份文档是正式标准吗？", older)
    follow = ask([d], NEXT, check, resume=older)
    assert follow.focus.turn_id == older.id and follow.request.expected_head == check.id
    assert (
        follow.focus.origin == "returned" and "核对文件信息之前" in follow.note and "上条" not in follow.note
    )
    assert follow.focus.terms == ("Budget", "EDV") and "7–13" in follow.title
    assert not any(u.ordinal >= 4 for u in check.references)
    assert check_only(follow.request, check)
    assert resumable(follow.request, check, older)
    assert ask([d], NEXT, check, resume=older, reply=True) is None
    other = recent()
    assert ask([other], NEXT, check, resume=older) is None
    assert ask([d], NEXT, check, resume=read([d], Q)) is None
    again = ask([d], "文件的署名呢？", check)
    assert ask([d], NEXT, again, resume=check) is None
    assert ask([d], NEXT, again, resume=older) is None
    older.thread_id = uuid4()
    assert not resumable(follow.request, check, older)


LABEL = "Observation:"
SCOPE = "Short EDV candidates for the limit of 7–13 days are shown below."
FIRST = "Option A: fixed cost"
SECOND = "Option B: a scaled contribution model"
REF = "Vary the fee with the occupancy (Lake AB-123, East CD-125)"
NOTE = "Note: For the above options (except Option A), weekends can change the amounts."
PAPER = "AB-123\tEffective transportation\tLake"
MORE = "AB-124\tWater reserves\tWest"
WHO = "Lake 的 EDV 做法会上通过了吗？"


def frame(t, address=("callout", "/frame/6", 0, 0)):
    return t, {"table": True, "prose_cell": address}


def record(*, caption=None, options=None, tail=None, listing=None):
    return recent(
        *(caption if caption is not None else [frame(LABEL), frame(SCOPE)]),
        *(options or [FIRST, SECOND, REF]),
        *(tail or [NOTE, "Conclusion", TARGET]),
        *(listing or ["Related papers:", PAPER, MORE]),
    )


def inspect(d, question=WHO):
    return ask([d], question, read([d], Q))


def test_link_author_to_a_named_alternative_and_keep_the_whole_qualification():
    for d in (record(), record(caption=[LABEL, SCOPE])):
        a = inspect(d)
        assert a and a.focus.terms == ("Budget", "EDV")
        body = [d.units[r.ordinal].text for r in a.references]
        assert all(k in body for k in (LABEL, SCOPE, SECOND, REF, NOTE, TARGET, PAPER))
        assert FIRST not in body and MORE not in body
        assert "不能据此" in a.note and "AB-123" in a.note
        b = ask([d], "West 呢？", a)
        assert b and "AB-124" in b.note and "清单" in b.note and "AB-123" not in b.note
        assert MORE in [d.units[r.ordinal].text for r in b.references]
        assert REF not in [d.units[r.ordinal].text for r in b.references]


def test_match_the_full_name_and_protect_version_and_subject():
    d = record()
    for q in (
        "Lakes 的 EDV 方案通过了吗",
        "Lake 的 EDS 被采纳了吗",
        "West 和 Lake 的 EDV 方案呢？",
        "Lake 的 EDV 方案撤回了吗",
        "Lake 的 EDV 方案 15 天能通过吗",
        "上次 Lake 的 EDV 方案通过了吗",
    ):
        assert inspect(d, q) is None
    assert inspect(record(listing=["Related papers:", PAPER, "AB-502\tShort-term rental\tLake"])) is None
    assert inspect(record(listing=["Related papers:", PAPER, "AB-123\tWater reserves\tWest"])) is None
    assert inspect(record(listing=[PAPER])) is None
    assert ask([record()], WHO, read([d], Q)) is None


@pytest.mark.parametrize(
    "change",
    [
        dict(caption=[frame(LABEL), frame(SCOPE, ("callout", "/frame/7", 0, 0))]),
        dict(caption=[frame(LABEL), frame(SCOPE, None)]),
        dict(caption=[frame(LABEL), frame(SCOPE.replace("EDV", "EDS"))]),
        dict(caption=[frame(LABEL), frame(SCOPE.replace("7–13", "7–23"))]),
        dict(caption=[frame(LABEL), frame(SCOPE.replace("days", "hours"))]),
        dict(caption=[frame(LABEL), frame("No " + SCOPE)]),
        dict(options=[FIRST, SECOND, ("invisible", {"eligible": False}), REF]),
        dict(options=[FIRST, SECOND, REF, REF]),
        dict(options=[FIRST, SECOND, "Not supported " + REF]),
        dict(options=[FIRST, SECOND, REF.replace("Lake", "East")]),
        dict(options=[FIRST, SECOND, REF.replace("123", "1234")]),
        dict(tail=[NOTE, "Withdrawn", "Conclusion", TARGET]),
        dict(tail=[NOTE, TARGET]),
    ],
)
def test_incomplete_attribution_must_not_borrow_another_papers_interpretation(change):
    d = record(**change)
    a = inspect(d)
    assert a and "清单" in a.title and a.focus.terms == ("Budget",)
    assert REF not in [d.units[r.ordinal].text for r in a.references]


@pytest.mark.parametrize(
    "extra",
    [
        "<w:tbl/>",
        '<w:gridSpan w:val="2"/>',
        "<w:vMerge/>",
        "<w:ins/>",
        "<w:vanish/>",
        "<w:del/>",
        "<w:p/>",
        "",
    ],
)
def test_callout_keeps_its_native_address_and_is_never_a_value_grid(extra):
    body = ET.fromstring(
        f'<w:body xmlns:w="{W}"><w:tbl><w:tr><w:tc><w:p/><w:p/>{extra}</w:tc></w:tr></w:tbl></w:body>'
    )
    meta = {}
    assert simple_word_tables(body, narrative=meta) == set()
    assert meta == ({} if extra else {"/document/body/tbl[1]": "callout"})


@pytest.mark.parametrize(
    "q",
    [
        "这份会议报告草案主要讲了什么？",
        "哪些项目被记入这份报告草案？",
        "这份草案的正式发布日期是哪一天？",
        "这份文稿的生效日期是几号？",
        "这份文件是谁审核通过的？",
        "这份材料的上一版是谁提交的？",
        "这份报告哪天被撤回？",
        "另一份文档是谁提交的？",
        "第二篇的提交单位是谁？",
        "哪几份文件是草稿？",
    ],
)
def test_document_role_lookup_does_not_rewrite_a_different_task(q):
    assert ask([recent()], q) is None


@pytest.mark.parametrize(
    "q",
    [
        "Lake 和新港的 EDV 方案呢？",
        "上一次 Lake 的 EDV 提议被采纳了吗？",
        "Lake 的 EDV 方案为什么被采纳？",
        "不是 Lake 的 EDV 方案呢？",
        "Lake 的 EDV 报告标题和版本呢？",
    ],
)
def test_reject_compound_ambiguous_or_negated_author_request(q):
    assert inspect(record(), q) is None


@pytest.mark.parametrize(
    "change",
    [
        dict(tail=[NOTE, "Conclusion", TARGET, "Rejected by the board."]),
        dict(tail=[NOTE, "Conclusion", TARGET, "The study has been superseded."]),
        dict(tail=[NOTE, "Conclusion", TARGET, ("hidden", {"eligible": False})]),
        dict(tail=[NOTE, ("hidden", {"eligible": False}), "Conclusion", TARGET]),
        dict(tail=[NOTE, "Conclusion", TARGET, "A later decision overrides this."]),
        dict(options=[FIRST, SECOND, REF, "Note: Applies only to cabins in service."]),
        dict(options=[FIRST, SECOND, REF, "This reference has been withdrawn."]),
    ],
)
def test_cannot_drop_an_exception_or_later_disposition(change):
    d = record(**change)
    a = inspect(d)
    if a is not None and "清单" not in a.title:
        assert any("only to cabins" in d.units[r.ordinal].text for r in a.references)
        assert "options" in change and "only to cabins" in change["options"][-1]
