"""Locally authored cases unrelated to the examples in the study."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest


def section(text):
    return text, {"level": 2}


def office(*rows):
    return doc(rows, "UNCLASSIFIED")


def read(files, question, context=None, *, thread=None):
    turn = uuid4()
    ids = tuple(d.source.version_id for d in files)
    q = ReadRequest(
        question=question,
        version_ids=ids,
        thread_id=thread or (context.thread_id if context else None),
        expected_head=context.id if context else None,
    )
    result = guide.scoped(tuple(files), q, turn, context)
    if not result:
        return None
    focus, plan = result
    return SimpleNamespace(
        id=turn,
        thread_id=q.thread_id or turn,
        request=q,
        focus=focus,
        guide_revision="scopes-v4",
        effective_ids=ids,
        documents=plan.documents,
        title=plan.title,
        description=plan.guidance,
        references=[
            SimpleNamespace(ordinal=n, version_id=v, label=label) for (v, n), label in plan.wanted.items()
        ],
    )


def header(edition, date):
    return (
        "Source: Board Office",
        f"Title: Draft Report of Lab #{edition} v4.2",
        date,
        "Document for: comments",
    )


TARGET = "Determine whether there are justifiable drawbacks of IV controls at Lab#31 and if justified, which option should be recommended for 7-13 EDV days."
CUE = "An experimental short EDV with a limit of 7–13 days was submitted last week."
OPTIONS = (
    "Agreement:",
    "For the choice for ARC with test duration greater than 42 days, the trial length is selected from the following options in Lab#31.",
    "Option A: 5",
    "Option B: 9",
    "Note: The need for a longer run needs to be confirmed separately.",
)
Q = "预算部分主要讲了什么？"
NEXT = "短的 EDV 目前怎么定？"
BACK = "上一次也讨论了这个问题吗？"


def recent(*body):
    return office(
        *header("30b", "(June 1, 2030)"),
        section("Budget"),
        *(body or (*OPTIONS, CUE, TARGET)),
        section("Logistics"),
        "Small EDV with 21-40 days is already approved.",
    )


def earlier(date="February 8, 2030", edition="30", range_text="7~13 days"):
    return office(
        *header(edition, date),
        section("Budget"),
        "Agreement:",
        f"For the evaluation of short EDV with a limit of {range_text}, use these criteria:",
        "Repeat a test on every working day.",
        "Note: Weekend observations are optional.",
    )


def test_distinct_reference_roles_then_match_subject_endpoints_unit_and_month():
    new = recent()
    old = earlier()
    start = read([new], Q)
    assert "30b" in start.title
    assert "trial length" in start.description and "42 days" in start.description
    assert "5、9" in start.description and "Lab#31" in start.description
    assert start.focus.terms == ("Budget",)
    assert set(start.documents[0].points[0].labels) == {f"E{n}" for n in range(1, 6)}
    narrow = read([new], NEXT, start)
    assert narrow.focus.turn_id == start.id and narrow.focus.terms == ("Budget", "EDV")
    assert "7–13 days" in narrow.title
    for pair in ([old, new], [new, old]):
        both = read(pair, BACK, narrow)
        assert both.focus.purpose == "compare" and both.focus.turn_id == narrow.id
        assert both.description.index("#30 ") < both.description.index("#30b ")
        for paper, view in zip(pair, both.documents, strict=True):
            assert view.source.version_id == paper.source.version_id
            assert all(
                r.version_id == paper.source.version_id
                for r in both.references
                if r.label in view.points[0].labels
            )


def test_context_cannot_silently_switch_files_sessions_or_ranges():
    new = recent()
    start = read([new], Q)
    assert read([new], NEXT) is None
    assert read([new], NEXT, start, thread=uuid4()) is None
    assert read([recent()], NEXT, start) is None
    assert read([new], "不要继承短的 EDV，换成日志。", start) is None
    assert read([new], "短的 EDV 是 25 天吗？", start) is None
    assert read([new], "短的 DVE 怎么定？", start) is None
    assert read([new], "短的 EDV 和 DVE 哪个先批？", start) is None
    narrow = read([new], NEXT, start)
    for other in (
        earlier(edition="30b"),
        earlier(date="August 8, 2030"),
        earlier(date="June 1, 2030"),
        earlier(range_text="7–13 hours"),
        earlier(range_text="7–12 days"),
    ):
        assert read([other, new], BACK, narrow) is None
    assert read([earlier(), new], "上次也讨论过那个风险问题吗？", narrow) is None


def test_reporting_identity_requires_a_unique_heading_and_excludes_mismatched_edition():
    assert read([recent()], "第30次会议上，预算部分主要讲了什么？") is None
    assert read([recent()], "第31次会议上，预算部分主要讲了什么？") is None
    assert read([recent()], "费用与预算部分主要讲了什么？") is None
    assert read([recent()], "假设这笔预算已获批，概括一下。") is None
    assert read([recent(*OPTIONS, section("Budget"), CUE, TARGET)], Q) is None
    assert read([recent(*OPTIONS, section("Logistics"), CUE, TARGET)], Q).focus.terms == ("Budget",)
    assert read([recent(*OPTIONS, section("Logistics"), CUE, TARGET)], NEXT, read([recent()], Q)) is None


def test_qualification_cannot_be_read_across_a_gap_or_foreign_chapter():
    assert read([recent(*OPTIONS[:-1])], Q) is None
    assert read([recent(*OPTIONS[:-1], ("retired note", {"eligible": False}), OPTIONS[-1])], Q) is None
    assert read([recent(*OPTIONS[:-1], section("Other"), OPTIONS[-1])], Q) is None
    assert (
        read([recent(OPTIONS[0], OPTIONS[1].replace("is selected", "is not selected"), *OPTIONS[2:])], Q)
        is None
    )
    assert read([recent(TARGET.replace("should be", "should not be"))], Q) is None
    day = recent(TARGET, CUE, "Short EDX with 12–15 days was proposed.")
    assert not read([day], NEXT, read([day], Q))


def test_literal_section_does_not_require_known_vocabulary_or_a_second_outcome():
    src = office(*header("38", "June 1, 2031"), section("Testing windows"), *OPTIONS)
    value = read([src], "概括一下 Testing windows 的安排")
    assert value and len(value.documents[0].points) == 4
    assert "trial length" in value.description and "EDV" not in value.description


def filing(name, *body, subject="Options for expansion of the reserve pool"):
    return office(f"Source: {name}", f"Title: {subject}", "Document for: Discussion and decision", *body)


OBS = "Observation 3: The current PDR reserve cannot grow beyond the cap due to a local rule."
OFFER = "Proposal 4: For the PDR reserve beyond the current cap, consider the following:"
EXTERNAL = "Regarding extension of the PDR reserve, in our view it should be confirmed by other teams."
BULLETS = (
    ("Extend weekday access.", {"numbering": (18, 0)}),
    ("Introduce a second shift.", {"numbering": (18, 0)}),
)
TWO = "两家提出的建议有什么不同？"


def test_scope_can_narrow_to_author_and_resume_an_exact_list():
    left = filing("North", OBS, OFFER, *BULLETS, "Closing notes", OFFER, *BULLETS)
    right = filing("East", ("Unknown dynamic field", {"eligible": False}), EXTERNAL)
    both = read([left, right], TWO)
    assert both and both.focus.purpose == "compare"
    assert len(both.documents[0].points[0].labels) == 3
    assert all(r.ordinal != 3 for r in both.references if r.version_id == right.source.version_id)
    answer = read([left], "第一家为什么建议这样调整？", both)
    assert answer and answer.focus.origin == "continued"
    assert {r.version_id for r in answer.references} == {left.source.version_id}
    assert answer.references[0].ordinal == 3
    assert not read([left], "第二家为什么这样提？", both)
    assert not read([filing("North", OBS, OFFER, *BULLETS)], "第一家为什么提出这种建议？", both)
    status = read([left, right], "所以现在就确定了吗，已经定了？", answer)
    assert status.focus.purpose == "status" and "不能证明" in status.title


@pytest.mark.parametrize(
    "other",
    [
        EXTERNAL.replace("PDR", "RDP"),
        EXTERNAL.replace("extension", "reduction"),
        EXTERNAL.replace("our view", "their view"),
        "The PDR reserve extension is the subject of a proposal.",
        "We suggest extending the PDR reserve but this proposal was withdrawn.",
    ],
)
def test_position_links_require_authorship_and_applicability(other):
    assert not read([filing("North", OBS, OFFER, *BULLETS), filing("East", other)], TWO)


def test_conflicting_recap_broken_list_and_foreign_reason_are_not_reused():
    right = filing("East", EXTERNAL)
    second = (("Support one shift.", {"numbering": (19, 0)}),)
    assert not read([filing("North", OFFER, *BULLETS, "...", OFFER, *second), right], TWO)
    assert not read(
        [filing("North", OFFER, BULLETS[0], ("hidden", {"eligible": False}), BULLETS[1]), right], TWO
    )
    assert not read([filing("North", OFFER, "Not an attached item."), right], TWO)
    for prior in [
        (OBS, section("Separate item")),
        (OBS.replace("PDR", "QDR"),),
        (OBS, ("table", {"table": True})),
    ]:
        left = filing("North", *prior, OFFER, *BULLETS)
        result = read([left, right], TWO)
        assert result and not read([left], "第一家为什么提议这样做？", result)


def test_no_transfer_of_subject_caveat_or_polarity_across_a_reworded_proposal():
    a = filing("North", OBS, OFFER, *BULLETS)
    b = filing("East", EXTERNAL)
    assert not read([a, b], "两家对隐私的建议有什么不同？")
    assert not read([a, b], "如果都通过，两家的建议有什么不同？")
    assert not read([a, b], "两家对 ZBB 的建议有什么不同？")
    not_needed = EXTERNAL.replace("should be confirmed", "should not be confirmed")
    negated = read([a, filing("East", not_needed)], TWO)
    assert negated and "还要由" not in negated.description
    assert "还要" not in negated.documents[1].points[0].summary
    withdrawn = filing("North", OBS, OFFER, BULLETS[0], ("The plan was withdrawn.", {"numbering": (18, 0)}))
    assert not read([withdrawn, b], TWO)
    benefit = filing("North", OBS.replace("cannot grow", "has grown"), OFFER, *BULLETS)
    safe = read([benefit, b], TWO)
    assert safe and not read([benefit], "第一家为什么提出这一点？", safe)


def test_do_not_elide_a_veto_in_a_note_or_ignore_a_conflicting_topic():
    assert read([recent(*OPTIONS, "Note: No approval was given.")], Q) is None
    assert read([recent(*OPTIONS[:-1], "Note: The need does not have to be confirmed.")], Q) is None
    talk = recent()
    one = read([talk], Q)
    assert not read([talk], "短的 EDV 和风险呢？", one)
    assert not read([talk], "假如延长 EDV 时间，短的 EDV 还会采用吗？", one)
    two = read([talk], NEXT, one)
    for text in (
        "April 1, 2030 or May 2, 2030",
        "March 3 to April 8, 2030",
        "February 30, 2030",
        "March 10 ~ 9, 2030",
    ):
        assert not read([earlier(date=text), talk], BACK, two)
    assert read([earlier(date="February 15th ~ 18th, 2030"), talk], BACK, two)


def test_no_cross_product_when_a_paper_contains_many_unrelated_subjects():
    other = [f"Proposal {i}: The PDR team proposes changes for C{i}." for i in range(200)]
    a = filing("North", *other, OBS, OFFER, *BULLETS)
    b = filing("East", EXTERNAL)
    pair = read([a, b], TWO)
    assert pair and len(pair.documents[0].points[0].labels) == 3
    assert not read([a, filing("East", EXTERNAL, EXTERNAL.replace("reserve", "reserve today"))], TWO)


def test_opening_condition_belongs_to_one_subject_and_the_whole_statement():
    lead = "For IMS with record size greater than 54 MB, the upload ceiling will be selected from the following options at Forum #10."
    body = [OPTIONS[0], lead, *OPTIONS[2:]]
    paper = recent(*body, CUE, TARGET)
    result = read([paper], Q)
    assert "IMS 的 record size 超过 54 MB" in result.description
    assert "Forum #10 将从 5、9 中选择 upload ceiling" in result.description
    assert "待确认" in result.description
    words = ReadRequest(question=Q, version_ids=[paper.source.version_id])
    # Reconstruct an old reading exactly with the explanation from its own revision.
    _, frozen = guide.scoped((paper,), words, result.id, None, legacy_choices=True)
    assert "具体适用条件和保留意见见原文" in frozen.guidance
    assert "54 MB" not in frozen.guidance and frozen.documents == result.documents
    assert list(frozen.wanted.values()) == [r.label for r in result.references]
    for other in (
        lead.replace("at Forum", "only after Forum"),
        lead.replace("MB,", "MB except on holidays,"),
        lead.replace("MB,", "MB and lower than 90 MB,"),
        lead.replace("ceiling will", "ceiling for AUX will"),
        lead.replace("at Forum #10.", "at Forum #10 or Forum #11."),
        lead.replace("For IMS", "If renewed, for IMS"),
        lead.replace("For IMS", "For the study of IMS for XYZ") + " The rule is provisional.",
        lead[:-1] + "?",
    ):
        check = read([recent(OPTIONS[0], other, *OPTIONS[2:])], Q)
        assert check and "具体适用条件和保留意见见原文" in check.description
    for extra in (
        ("Option A: 5", "Option A: 9", OPTIONS[-1]),
        ("Option A: 5", "Option B: 05", OPTIONS[-1]),
        ("Option A: 5", "Option B: 9 minutes", OPTIONS[-1]),
        (*OPTIONS[2:], "Exception: The second building is exempt."),
        (*OPTIONS[2:-1], "Note: The need for an upgrade needs to be confirmed only for zone A."),
    ):
        check = read([recent(OPTIONS[0], lead, *extra)], Q)
        assert "具体适用条件和保留意见见原文" in check.description
        assert len(check.documents[0].points[0].labels) == 2 + len(extra)


def test_study_can_explain_a_numeric_gloss_without_leaking_across_versions():
    lead = "For the study of storage for IMS with record size larger than M range (i.e., larger than 54MB), the package limit is down-selected from the following options in Group#13."
    note = "Note: The necessity of IMS record size larger than M range needs to be confirmed by other team(s)"
    paper = recent(OPTIONS[0], lead, *OPTIONS[2:-1], note, CUE, TARGET)
    start = read([paper], Q)
    assert "关于 storage，IMS 的 record size 超过 54 MB" in start.description
    assert "由其他方面确认" in start.description
    follow = read([paper], NEXT, start)
    assert follow and follow.focus.turn_id == start.id
    start.guide_revision = "scopes-v5"
    assert read([paper], NEXT, start).description == follow.description
    assert read([recent()], NEXT, start) is None
