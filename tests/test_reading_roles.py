"""A file, its title, a possible lead and an answer have different roles."""

from types import SimpleNamespace as Obj
from uuid import uuid4

import pytest
from test_reading_desk import doc, sample

from citeweave.briefing.compose import compose
from citeweave.briefing.contract import ReadClaim, ReadingFocus, ReadPoint, ReadRequest, SourceBrief
from citeweave.briefing.passages import bind_question
from citeweave.briefing.record_view import scope_notice
from citeweave.briefing.revisit import Review, review


def prior_answer():
    left = sample().model_copy(update={"identity": "E1", "label": "Earlier"})
    right = sample().model_copy(update={"identity": "E2", "label": "Later"})
    text = ReadPoint(
        category="decision", summary="要求", labels=("E3", "E4", "E5"), continuation=("E4", "E5")
    )
    prior_id = uuid4()
    req = ReadRequest(question="参加的要求是什么？", version_ids=(left.version_id, right.version_id))
    return Obj(
        thread_id=prior_id,
        id=prior_id,
        focus=ReadingFocus(
            topic="参加", terms=("参加",), turn_id=prior_id, purpose="find", origin="explicit"
        ),
        request=req,
        documents=(SourceBrief(source=left, points=()), SourceBrief(source=right, points=(text,))),
        references=tuple(
            Obj(label=f"E{i}", version_id=left.version_id if i == 1 else right.version_id, ordinal=i - 1)
            for i in range(1, 6)
        ),
        claims=(ReadClaim(text="Later", labels=("E2", *text.labels), quotes=text.quotation),),
        choice=None,
        excluded=(),
        record_order=None,
        record_digest=None,
        compared=(),
        schedule=None,
        calculation=None,
        effective_ids=req.version_ids,
        revision="signed-brief-2",
        guide_revision=None,  # Reading defaults to None when the older wire omits it.
    )


def ask(prior, question="原文是哪一句？"):
    return ReadRequest(
        question=question, thread_id=prior.id, expected_head=prior.id, version_ids=prior.effective_ids
    )


def test_keep_both_selected_documents_and_quote_only_the_real_body():
    p = prior_answer()
    q = ask(p)
    assert not isinstance(review(q, uuid4(), p), Review)
    result = review(q, uuid4(), p, evidence_roles=True)
    assert isinstance(result, Review)
    assert result.scope.request.version_ids == p.effective_ids
    assert not result.plan.documents[0].points
    assert [c.quotes for c in result.claims] == [("E3", "E4", "E5")]
    assert "E1" not in result.claims[0].labels and result.links == p.references
    keyed = review(ask(p, "核对 E4 的原文"), uuid4(), p, evidence_roles=True)
    assert isinstance(keyed, Review)
    assert keyed.scope.request.version_ids == p.effective_ids[1:]
    for label in ("E1", "E2", "E99"):
        assert not isinstance(review(ask(p, f"核对 {label} 的原文"), uuid4(), p, evidence_roles=True), Review)
    for update in [
        {"thread_id": uuid4()},
        {"expected_head": uuid4()},
        {"version_ids": tuple(reversed(q.version_ids))},
    ]:
        assert not isinstance(review(q.model_copy(update=update), uuid4(), p, evidence_roles=True), Review)


def test_incomplete_or_competing_material_does_not_become_a_unique_quote():
    for key, value in (("found", (("decision", 2),)), ("agenda_sections", ("E1",))):
        p = prior_answer()
        p.documents = (p.documents[0].model_copy(update={key: value}), p.documents[1])
        assert not isinstance(review(ask(p), uuid4(), p, evidence_roles=True), Review)
    for change in (
        {"labels": ("E1", "E3", "E4", "E5")},
        {"quotes": ("E4",)},
        {"quotes": ()},
        {"options": ("E4",)},
        {"labels": ("E3", "E5")},
    ):
        p = prior_answer()
        p.claims = (p.claims[0].model_copy(update=change),)
        assert not isinstance(review(ask(p), uuid4(), p, evidence_roles=True), Review)
    for update in ({"record_role": "范围说明"}, {"qualifications": ("清单未完整解析",)}):
        p = prior_answer()
        other, used = p.documents
        p.documents = (other, used.model_copy(update={"points": (used.points[0].model_copy(update=update),)}))
        assert not isinstance(review(ask(p), uuid4(), p, evidence_roles=True), Review)


def test_scope_is_actionable_but_never_upgraded_to_a_finding():
    p = prior_answer()
    p.claims = ()
    p.focus = p.focus.model_copy(
        update={"origin": "continued", "target": "proceedings", "refinements": ("下午",)}
    )
    p.request = ask(p, "那下午呢？")
    left, right = p.documents

    def role(k):
        return right.model_copy(update={"points": (right.points[0].model_copy(update={"record_role": k}),)})

    for roles in [(left, right), (left,), (role("范围说明"), role("阶段记录"))]:
        p.documents = roles
        assert scope_notice(p) is None
    p.documents = (left, role("范围说明"))
    assert "下午" in scope_notice(p) and "缺少直接结论" in scope_notice(p)
    p.focus = p.focus.model_copy(update={"origin": "explicit"})
    assert scope_notice(p) is None
    p.focus = p.focus.model_copy(update={"origin": "continued"})
    p.claims = (ReadClaim(text="Later", labels=("E3",)),)
    assert scope_notice(p) is None


@pytest.mark.parametrize("question", ["那影印服务呢？", "影印服务", "还有影印服务怎么样？"])
def test_an_address_can_change_the_section_without_losing_the_previous_thread(question):
    d = doc(
        [
            ("样书借用", {"level": 1}),
            "借用6周的读者应先预约。",
            ("影印服务", {"level": 1}),
            "影印服务须凭借阅证办理。",
        ],
        kind="UNCLASSIFIED",
    )
    h = uuid4()
    req = ReadRequest(question=question, thread_id=h, expected_head=h, version_ids=(d.source.version_id,))
    parent = Obj(
        id=h,
        thread_id=h,
        request=req,
        effective_ids=req.version_ids,
        references=(Obj(ordinal=1, version_id=d.source.version_id),),
        focus=ReadingFocus(
            topic="借用", terms=("借用",), origin="continued", purpose="find", turn_id=h, refinements=("6周",)
        ),
    )
    focused = parent.focus
    n = uuid4()

    def bind(current=req, source=d, enabled=True):
        return bind_question((source,), current, n, focused, "", active=parent, prefer_address=enabled)[0]

    assert bind(enabled=False).refinements == ("6周",)
    selected = bind()
    assert selected.topic == "影印服务" and not selected.refinements and selected.turn_id == n
    assert {k[1] for k in compose((d,), selected, "", question=question).wanted} == {2, 3}
    assert parent.focus.refinements == ("6周",)
    for q in (
        "那样书借用呢？",
        "如果是影印服务呢？",
        "不要影印服务",
        "那影印服务6周呢？",
        "影印服务和借用呢？",
        "影印呢？",
    ):
        assert bind(req.model_copy(update={"question": q})).refinements == ("6周",)
    for update in [{"expected_head": uuid4()}, {"thread_id": uuid4()}, {"version_ids": (uuid4(),)}]:
        assert bind(req.model_copy(update=update)).refinements == ("6周",)
    from dataclasses import replace

    assert bind(source=replace(d, units=d.units + (replace(d.units[2], pos=4),))).refinements == ("6周",)
