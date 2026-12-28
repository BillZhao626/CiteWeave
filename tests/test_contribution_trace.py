"""Compare originals with an independently written council register."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_scoped_guides import OPTIONS, header, office, section
from test_source_roles import PAPER, WHO, record

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest

_NUMBER = "Library planning forum #30    AB-123"
_BY = "Source: Lake, Red Oak"
_TITLE = "Title: Effective transportation"
_USE = "Document for: Discussion"
_CLAIM = "We propose to vary the fee by distance to spread the cost."
_LOW = "Proposal 3: For EDV below 10 days, regional fare can be reused."
_HIGH = "Proposal 4: For EDV of 10 days and above, monthly pass can be adopted."
_TRADE = "Ticket queues have risen due to regional fare changes. EDV has a 10 days threshold. A monthly pass may involve advance payment."


def proposal(*items, header=(_NUMBER, _BY, _TITLE, _USE)):
    return office(*header, section("Short EDV"), *items)


def answer(files, q=WHO, previous=None, **changes):
    turn = uuid4()
    request = ReadRequest(
        question=q,
        version_ids=tuple(d.source.version_id for d in files),
        thread_id=previous.thread_id if previous else None,
        expected_head=previous.id if previous else None,
    )
    if changes:
        request = request.model_copy(update=changes)
    result = guide.contributions(tuple(files), request, turn, previous)
    if not result:
        return None
    focus, plan = result
    return SimpleNamespace(
        id=turn,
        kb_id=uuid4(),
        thread_id=request.thread_id or turn,
        effective_ids=request.version_ids,
        documents=plan.documents,
        request=request,
        focus=focus,
        guide_revision="contributions-v1",
        choice=None,
        plan=plan,
        guide=plan.guidance,
    )


def keys(obj, d):
    return [k for vid, k in obj.plan.wanted if vid == d.source.version_id]


def test_sender_record_and_technical_proposal_are_separately_verifiable():
    source = proposal(_CLAIM + " Outside the district, survey results are incomplete.")
    meeting = record()
    out = answer([source, meeting])
    assert out.focus.terms == ("EDV",) and out.focus.origin == "explicit"
    assert "候选" in out.guide and "清单仅列 Lake" in out.guide
    assert {0, 1, 2, 3, 4, 5} == set(keys(out, source))
    item = next(p for p in out.documents[0].points if p.category == "proposal")
    assert item.display_range.end == len(_CLAIM)
    assert "open" in {p.category for p in out.documents[1].points}
    assert "mention" in {p.category for p in out.documents[1].points}
    why = answer([meeting, source], "为什么要改？", out)
    assert why.focus.turn_id == out.id
    assert why.focus.origin == "continued" and why.documents[0].source == out.documents[1].source
    assert not answer([meeting, proposal(_CLAIM)], "为什么要改？", out)
    assert not answer([meeting, source], "为什么要改？", out, thread_id=uuid4())
    assert not answer([meeting, source], "那另一版呢？", out)
    assert not answer([meeting, source], "如果改成两次，方案通过了吗？", out)


@pytest.mark.parametrize(
    "item",
    [
        PAPER.replace("123", "999"),
        PAPER.replace("Lake", "Blue Lake"),
        PAPER.replace("Effective", "Effective new"),
        PAPER.replace("Lake", "Lak"),
    ],
)
def test_title_number_and_whole_contributor_are_all_required(item):
    old = record(listing=["Related papers:", item])
    src = proposal(_CLAIM)
    before = answer([old, src])
    assert before.focus.purpose == "clarify" and "无法" in before.guide
    assert set(keys(before, src)) == {0, 1, 2, 3}
    corrected = answer([record(), src], "报告选错了，换成这版。会上怎么说？", before)
    assert corrected and corrected.focus.origin == "continued" and "候选" in corrected.guide
    assert not answer([record(), proposal(_CLAIM)], "报告选错了，换成这版。会上怎么说？", before)
    assert not answer([record(), src], "会上怎么说？", before)


def test_duplicate_register_never_joins_by_first_match():
    out = answer([record(listing=["Related papers:", PAPER, PAPER]), proposal(_CLAIM)])
    assert out.focus.purpose == "clarify"
    assert not answer([record(), proposal(_CLAIM), proposal(_CLAIM)])
    assert not answer([record(), record(), proposal(_CLAIM)])


@pytest.mark.parametrize(
    "claim",
    [
        "We propose to change the road surface.",
        "We propose to vary the fee unless approved separately.",
        "We do not propose to vary the fee.",
        _CLAIM + " However, there is a new constraint.",
        "Some authors report the following recommendation.",
    ],
)
def test_do_not_join_stance_to_unrelated_or_incomplete_detail(claim):
    assert not answer([proposal(claim), record()])
    assert not answer([proposal(_CLAIM, "The motion was withdrawn."), record()])


def test_two_adjacent_bounds_and_their_tradeoff_stay_together_in_the_register():
    p = proposal(_TRADE, _LOW, _HIGH)
    out = answer([p, record()])
    assert "10 days" in out.guide
    assert {5, 6, 7}.issubset(keys(out, p))
    assert not answer([proposal(_LOW, _HIGH.replace("10 days", "9 days")), record()])
    assert not answer([proposal(_LOW, _HIGH.replace("days", "weeks")), record()])
    assert not answer([proposal(_LOW, "A condition interrupts this pair.", _HIGH), record()])
    assert not answer([proposal(_LOW, _HIGH + " Except in January."), record()])
    assert not answer([proposal(_LOW), record()])


def test_qualified_choice_keeps_the_full_list_and_the_open_note():
    p = proposal(
        "Proposal 1: For ARC, a longer trial is worth discussing:",
        ("Record the installation dates.", dict(numbering=(3, 0))),
        ("Measure traffic levels.", dict(numbering=(3, 0))),
    )
    doc = office(*header(25, "August 3, 2026"), section("Budget"), *OPTIONS, "Related papers:", PAPER)
    out = answer([doc, p], "ARC 的建议会上定了吗？")
    assert "42 days" in out.guide and "Lab#31" in out.guide
    assert {5, 6, 7}.issubset(keys(out, p))
    assert {5, 6, 7, 8, 9}.issubset(keys(out, doc))
    assert not answer([doc, p], "EDV 和 ARC 通过了吗？")
    assert not answer([doc, p], "ABC 的 ARC 建议通过了吗？")


def test_disposition_quoted_with_exceptions_and_unresolved_item():
    p = proposal("Proposal 1: QRD vouchers for repairs.", "Proposal 2: QRD grants for travel.")

    def minutes(*more):
        return office(
            *header(25, "April 2, 2026"),
            section("Accounts"),
            "Decision:",
            "AB-123 item 1 approved for QRD repairs.",
            *more,
            "Related papers:",
            PAPER,
        )

    doc = minutes("Exception: only for historic properties.", "The travel allowance remains open.")
    out = answer([p, doc], "QRD 的提案会上通过了吗？")
    assert {5, 6, 7, 8}.issubset(keys(out, doc))
    assert out.documents[1].points[0].category == "decision"
    assert not answer([p, minutes("The approval was rescinded.")], "QRD 的提案会上通过了吗？")


def test_explanatory_ranges_are_not_a_second_cut_but_conflicting_cuts_are():
    p = proposal(_TRADE, _LOW, _HIGH.replace("above,", "above, i.e., 10~12 days and above 12 days,"))
    found = answer([p, record()])
    assert "10 days" in found.guide and "12 days" not in found.guide
    conflict = _HIGH.replace("above,", "above, or 12 days and above,")
    assert not answer([proposal(_LOW, conflict), record()])
    assert not answer([proposal(_LOW, _HIGH.replace("10 days", "8-10 days")), record()])


@pytest.mark.parametrize(
    "q",
    [
        "报告选错了，换成另一版。会上怎么说的？",
        "报告换成这版，不看前一个提案。会议怎么说？",
        "报告选错了，换成这版。只看 A，会上怎么说的？",
        "报告换成上一次的这版。会上通过了吗？",
    ],
)
def test_specific_or_negative_correction_does_not_reuse_the_issue(q):
    old = record(listing=["Related papers:", PAPER.replace("Lake", "Lavender")])
    source = proposal(_CLAIM)
    before = answer([old, source])
    assert not answer([record(), source], q, before)


def test_an_action_keeps_its_stated_scope_and_intent():
    from citeweave.briefing.submission_argument import _action

    line = "To address the route backlog, we recommend to extend the evening service, for reducing missed connections."
    proposed = _action(line)
    assert "route backlog" in proposed and "evening service" in proposed
    assert "reducing missed connections" in proposed
    assert "evening service" not in _action("If funding allows, we propose to extend evening service.")
    assert "evening service" not in _action("We propose to extend evening service, subject to a fee.")


def test_numbers_in_the_masthead_or_inside_a_larger_quantity_do_not_answer_a_follow_up():
    p = proposal(_TRADE, _LOW, _HIGH)
    docs = [p, record()]
    before = answer(docs)
    assert not answer(docs, "123 算哪边？", before)
    assert not answer(docs, "0 算哪边？", before)
    assert answer(docs, "10 算哪边？", before)
