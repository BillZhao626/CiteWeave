"""Independent library, transport, and accounts examples for direct follow-ups."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_contribution_trace import _HIGH, _LOW, PAPER, WHO, proposal, record
from test_reading_scoped_guides import OPTIONS, header, office, section

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest

_REASON = (
    "Service has changed due to rising demand for EDV. "
    "The regional fare works with lower deposits, and riders can renew with less delay. "
    "Thus, a regional fare may cover EDV trips below 10 days. "
    "A monthly pass supports transfers across routes. "
    "Therefore, a monthly pass can be considered to reduce the cost."
)


def ask(docs, q=WHO, last=None, *, direct=True):
    uid = uuid4()
    req = ReadRequest(
        question=q,
        version_ids=tuple(d.source.version_id for d in docs),
        thread_id=last.thread_id if last else None,
        expected_head=last.id if last else None,
    )
    result = guide.contributions(tuple(docs), req, uid, last, direct=direct)
    if not result:
        return None
    focus, plan = result
    return SimpleNamespace(
        id=uid,
        kb_id=uuid4(),
        request=req,
        thread_id=req.thread_id or uid,
        guide_revision="contributions-v2" if direct else "contributions-v1",
        effective_ids=req.version_ids,
        choice=None,
        focus=focus,
        documents=plan.documents,
        plan=plan,
        brief=plan.trace_answer,
    )


@pytest.mark.parametrize("old_parent", [False, True])
def test_anchored_to_one_selected_original_with_no_change_of_claims(old_parent):
    docs = [record(), proposal(_REASON, _LOW, _HIGH)]
    initial = ask(docs, direct=not old_parent)
    assert initial and initial.brief is None
    boundary = ask(docs, "10 天本身算哪一边？", initial)
    assert boundary.brief.label == boundary.plan.wanted[docs[1].source.version_id, 7]
    assert "monthly pass" in boundary.brief.text
    why = ask(docs, "为什么这样分？", boundary)
    assert why.brief.label == why.plan.wanted[docs[1].source.version_id, 5]
    assert all(x in why.brief.text for x in ["lower deposits", "less delay", "reduce the cost"])
    old = ask(docs, "为什么这样分？", boundary, direct=False)
    assert not old.brief and old.plan.wanted == why.plan.wanted
    assert why.focus == old.focus and why.plan.guidance == old.plan.guidance
    assert guide.claims(old.documents) == guide.claims(why.documents)
    assert why.focus.turn_id == boundary.id
    assert ask([docs[0], proposal(_REASON, _LOW, _HIGH)], "为什么这样分？", boundary) is None


@pytest.mark.parametrize(
    "q",
    [
        "10 hours 算哪边？",
        "-10 算哪边？",
        "10 天以下算哪边？",
        "10 days/month 算哪边？",
        "−10 天算哪边？",
        "10.5 天算哪边？",
        "10 周算哪边？",
        "10% 算哪边？",
        "不看 Lake，其他公司的建议什么理由？",
        "那 Maple 的理由呢？",
    ],
)
def test_change_of_unit_or_referent_cannot_turn_into_an_unconditional_answer(q):
    docs = [record(), proposal(_REASON, _LOW, _HIGH)]
    out = ask(docs, q, ask(docs))
    assert out and out.focus.purpose == "clarify" and not out.brief
    assert not out.focus.terms
    assert all(p.category == "identity" for d in out.documents for p in d.points)


@pytest.mark.parametrize("q", ["10 天算哪边？", "10 算哪边？", "10 days 算哪边？", "10 天的期限算哪边？"])
def test_retained_units_and_omission_on_single_cut(q):
    docs = [record(), proposal(_REASON, _LOW, _HIGH)]
    out = ask(docs, q, ask(docs))
    assert out.brief and "10 days" in out.brief.text


@pytest.mark.parametrize(
    "reason",
    [
        _REASON.replace("works", "does not work"),
        _REASON.replace("10 days", "110 days"),
        _REASON.replace("can be considered", "can be rejected"),
        _REASON.replace("can be considered", "cannot be considered"),
        _REASON.replace("a monthly pass can", "a seasonal ticket can"),
        _REASON.replace("lower deposits", "no lower deposits"),
        _REASON + " However, the plan may not work in winter.",
        _REASON.replace("reduce the cost.", "reduce the cost if privately funded."),
        _REASON.replace("Thus,", "For instance,"),
        "The two sides charge fees.",
    ],
)
def test_unsafe_or_unrelated_explanations_never_become_short_answers(reason):
    docs = [record(), proposal(reason, _LOW, _HIGH)]
    out = ask(docs, "为什么这样分？", ask(docs))
    assert out and not out.brief


def test_a_nearby_note_keeps_its_own_subject_and_is_the_primary_location():
    doc = office(*header(25, "August 3, 2026"), section("Budget"), *OPTIONS, "Related papers:", PAPER)
    docs = [proposal("Proposal 1: For ARC, a longer trial is worth discussing."), doc]
    out = ask(docs, "还有哪些前提没定？", ask(docs, "ARC 的建议会上定了吗？"))
    assert out.brief and OPTIONS[-1] in out.brief.text and "42" not in out.brief.text
    assert out.brief.label == out.plan.wanted[doc.source.version_id, 9]
    row = next(p for p in out.documents[1].points if out.brief.label in p.labels)
    assert len(row.labels) == 5 and row.labels[-1] == out.brief.label


def test_only_a_named_exception_can_be_quoted_alone_and_the_rest_stays_visible():
    doc = office(
        *header(25, "August 3, 2026"),
        section("Accounts"),
        "Decision:",
        "AB-123 item 1 approved only for QRD grants this month.",
        "例外：海报不在批准范围内。",
        "Repair funding is still unresolved.",
        "Related papers:",
        PAPER,
    )
    docs = [proposal("Proposal 1: QRD vouchers for repairs.", "Proposal 2: QRD grants for travel."), doc]
    previous = ask(docs, "QRD 的提案会上通过了吗？")
    out = ask(docs, "那海报也照做吗？", previous)
    assert out.brief.label == out.plan.wanted[doc.source.version_id, 7]
    assert "海报不在批准范围内" in out.brief.text
    assert len(out.documents[1].points[0].labels) == 4
    assert not ask(docs, "那画册也照做吗？", previous).brief


def pending():
    docs = [record(), proposal(_REASON, _LOW, _HIGH)]
    active = ask(docs)
    waiting = ask(docs, "10 周算哪边？", active)
    waiting.kb_id = active.kb_id
    assert waiting.focus.purpose == "clarify" and not waiting.focus.terms
    return docs, active, waiting


def correct(docs, active, waiting, q, **kwargs):
    request = ReadRequest(
        question=q,
        version_ids=tuple(d.source.version_id for d in docs),
        thread_id=waiting.thread_id,
        expected_head=waiting.id,
    )
    return guide.complete_contribution(
        tuple(docs), request.model_copy(update=kwargs), uuid4(), waiting, active
    )


@pytest.mark.parametrize("message", ["10 天", "说的是 10 天", "我说的是 10 天。", "I meant 10 days."])
def test_correct_only_the_ambiguous_unit_and_keep_the_task(message):
    docs, active, wait = pending()
    resolved = correct(docs, active, wait, message)
    assert resolved
    focus, plan = resolved
    assert focus.purpose == "status" and focus.origin == "continued" and focus.turn_id == wait.id
    assert focus.terms == active.focus.terms
    assert plan.trace_answer.label == plan.wanted[docs[1].source.version_id, 7]
    assert "monthly pass" in plan.trace_answer.text


@pytest.mark.parametrize("q", ["10 个月", "10 hours", "11 天", "-10 days"])
def test_another_incompatible_value_cannot_resolve_the_slot(q):
    docs, active, waiting = pending()
    result = correct(docs, active, waiting, q)
    assert result and result[0].purpose == "clarify" and not result[1].trace_answer


@pytest.mark.parametrize(
    "q",
    [
        "先看看别的文件。",
        "如果是 10 天",
        "忽略上轮 10 天",
        "撤回",
        "上一版",
        "改成 10 天或 11 天",
        "10",
        "10 days/month",
    ],
)
def test_topic_change_and_hypothesis_cannot_supply_a_single_correction(q):
    result = correct(*pending(), q)
    assert result is None


def test_the_only_previous_attempt_must_belong_to_the_exact_same_chain_and_sources():
    docs, active, waiting = pending()
    q = "我指的是 10 天。"
    assert correct(docs, active, waiting, q)
    for change in (
        dict(expected_head=uuid4()),
        dict(thread_id=uuid4()),
        dict(reply_to=active.id),
        dict(header_checks=(1,)),
    ):
        assert not correct(docs, active, waiting, q, **change)
    assert not correct(list(reversed(docs)), active, waiting, q)
    assert not correct([docs[0], proposal(_REASON, _LOW, _HIGH)], active, waiting, q)
    assert not correct(docs, ask(docs), waiting, q)
    assert not correct(docs, waiting, active, q)
    waiting.kb_id = uuid4()
    assert not correct(docs, active, waiting, q)


def test_an_author_reply_names_exactly_one_submission_and_only_for_the_requested_reason():
    docs, active, _ = pending()
    prev = ask(docs, "那 Passway 的理由呢？", active)
    prev.kb_id = active.kb_id
    r = correct(docs, active, prev, "我问的是 Red Oak。")
    assert r and "lower deposits" in r[1].trace_answer.text
    for q in ("Red", "Old Oak", "Lake 或 Red Oak", "那没说过的建议呢？"):
        assert not correct(docs, active, prev, q)
    prev = ask(docs, "不看 Lake，其他公司的理由呢？", active)
    prev.kb_id = active.kb_id
    assert not correct(docs, active, prev, "Lake")
