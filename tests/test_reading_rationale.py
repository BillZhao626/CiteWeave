"""Self-authored records. No catalogue, model, external API or shared database."""

from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_submissions import paper

from citeweave.briefing.choice import Resolved
from citeweave.briefing.contract import (
    Excerpt,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    ReadResult,
    Reference,
    SourceBrief,
)
from citeweave.briefing.explanation import MAX_QUOTE_BLOCKS, explanation
from citeweave.briefing.rationale import Selected, claims, rationale_plan, select_proposals
from citeweave.briefing.revisit import review


def line(text, **kw):
    return text, {"numbering": (7, 1), **kw}


def forward(*rows):
    return paper(
        "We propose a second path. It offers the following benefits:",
        *rows,
        "Option 2: Choose a bridge.",
    )


def backward():
    return paper(
        "Resurfacing should meet the following requirements:",
        line("Preserve access after rain."),
        line("Avoid overnight closures."),
        "To meet the above requirements, we propose removable panels.",
    )


def labels(doc, ordered):
    def reference(k, u):
        return Reference(
            label=k,
            version_id=doc.source.version_id,
            ordinal=u.pos,
            block_id=u.block_id,
            location=u.location,
            section="",
            evidence_ids=(uuid4(),),
            text_sha256=sha256(u.text.encode()).hexdigest(),
        )

    return tuple(reference(k, doc.units[pos]) for k, pos in ordered)


def parent(doc, pos=2):
    v = doc.source.version_id
    t = uuid4()
    p = ReadPoint(category="proposal", summary="新通道", labels=("E3", "E8"))
    return Reading(
        id=t,
        thread_id=t,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=ReadRequest(version_ids=(v,), question="这里有什么建议？"),
        focus=ReadingFocus(topic="通道", terms=("通道",), origin="explicit", turn_id=t, purpose="find"),
        title="通道",
        guidance="",
        suggestions=(),
        documents=(SourceBrief(source=doc.source, points=(p,)),),
        references=labels(doc, (("E3", 1), ("E8", pos))),
        claims=(ReadClaim(text="proposal", labels=p.labels),),
    )


def follow(previous, question="这条建议的依据是什么？"):
    return ReadRequest(
        version_ids=previous.request.version_ids,
        thread_id=previous.thread_id,
        expected_head=previous.id,
        question=question,
    )


@pytest.mark.parametrize(
    ("wording", "expected"),
    [
        ("We propose a roof so that assembly can continue in rain.", "purpose"),
        ("We suggest shade because the bench is too hot.", "cause"),
        ("We propose a roof, not because it is cheap.", "unlinked"),
        ("We propose a roof. It does not offer the following advantages:", "unlinked"),
        ("We propose a roof. See above.", "unlinked"),
        ("建议轮班，以便全天有人在场。", "purpose"),
        ("建议轮班，并非因为缺人。", "unlinked"),
    ],
)
def test_do_not_invent_a_cause_from_proximity_or_negation(wording, expected):
    doc = paper(wording, line("Stop service."))
    assert explanation(doc, doc.units[2]) == (expected, (doc.units[2],))


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [line("First"), line("Also", numbering=(42, 1))],
        [line("First"), line("Next", numbering=(7, 2))],
        [line("First"), line("Option 2: cancel")],
        [line("First"), line("New heading", level=2)],
        [line("First"), line("Grid", table=True)],
        [line("First"), ("Hidden", dict(boundary=True, eligible=False))],
        [line("First"), line("Literal", verbatim_only=True)],
        [line("All")] * MAX_QUOTE_BLOCKS,
    ],
)
def test_broken_nested_or_too_long_lists_never_supply_a_prefix(rows):
    doc = forward(*rows)
    assert explanation(doc, doc.units[2]) == ("unlinked", (doc.units[2],))


@pytest.mark.parametrize(
    ("doc", "position", "kind", "rows"),
    [
        (backward(), 5, "criteria_before", [2, 3, 4, 5]),
        (forward(line("Cheaper."), line("Shorter.")), 2, "benefits_after", [2, 3, 4]),
        (
            paper("我们提议恢复预约，理由如下：", line("可以分流。"), line("可以提前准备。")),
            2,
            "reasons_after",
            [2, 3, 4],
        ),
        (
            paper("以下原则：", line("只在白天施工。"), "基于上述原则，建议采用预制件。"),
            4,
            "criteria_before",
            [2, 3, 4],
        ),
    ],
)
def test_rebind_identity_and_open_the_complete_physical_sequence(doc, position, kind, rows):
    old = parent(doc, position)
    req = follow(old)
    turn = uuid4()
    sel = select_proposals(req, turn, old)
    assert isinstance(sel, Selected)
    focus, plan = rationale_plan(sel, (doc,))
    refs = labels(doc, [(k, i) for (_, i), k in plan.wanted.items()])
    excerpts = tuple(Excerpt(label=r.label, text=doc.units[r.ordinal].text) for r in refs)
    reading = old.model_copy(
        update=dict(
            id=turn,
            request=req,
            focus=focus,
            documents=plan.documents,
            references=refs,
            claims=claims(plan.documents),
            suggestions=plan.suggestions,
            title=plan.title,
            guidance=plan.guidance,
        )
    )
    checked = ReadResult.model_validate(dict(reading=reading.model_dump(mode="json"), excerpts=excerpts))
    point = checked.reading.documents[0].points[0]
    assert point.target == "E8" and point.rationale == kind
    assert [r.ordinal for r in refs if r.label in point.quotation] == rows
    assert checked.reading.claims[0].quotes == point.quotation
    proof = review(follow(checked.reading, "原文在哪里？"), uuid4(), checked.reading)
    assert proof.claims[0].quotes == point.quotation
    assert {(r.version_id, r.ordinal) for r in proof.links} == set(plan.wanted)
    wire = checked.model_dump(mode="json")
    wire["reading"]["references"][-1]["ordinal"] += 1
    with pytest.raises(ValueError, match="reading_rationale"):
        ReadResult.model_validate(wire)


def test_wrong_signature_missing_text_and_block_changes():
    doc = forward(line("Faster."))
    prior = parent(doc)
    sel = select_proposals(follow(prior), uuid4(), prior)
    assert isinstance(sel, Selected)
    other = replace(doc, source=doc.source.model_copy(update=dict(publisher="Another")))
    assert rationale_plan(sel, (other,)) is None
    altered = replace(doc, units=(*doc.units[:2], replace(doc.units[2], text="Changed!"), *doc.units[3:]))
    with pytest.raises(HTTPException, match="reading_rationale_changed"):
        rationale_plan(sel, (altered,))


def test_exact_label_belongs_only_to_the_selected_context():
    old = parent(paper("We propose a fence."))
    good = follow(old, "E8 这个建议的理由是什么？").model_copy(
        update=dict(expected_head=uuid4(), reply_to=old.id)
    )
    assert isinstance(select_proposals(good, uuid4(), old), Selected)
    for invalid in [
        good.model_copy(update=dict(thread_id=uuid4())),
        good.model_copy(update=dict(version_ids=(uuid4(),))),
        good.model_copy(update=dict(reply_to=uuid4())),
        follow(old, "E3 为什么这样建议？"),
        follow(old, "E5 这条建议的依据是什么？"),
    ]:
        result = select_proposals(invalid, uuid4(), old)
        assert isinstance(result, Resolved) and result.issue
    assert "rationale" not in old.documents[0].points[0].model_dump()


@pytest.mark.parametrize(
    "q",
    [
        "Option E8 有什么好处？",
        "E8 和 E3 这两条建议有什么区别？",
        "为什么这条路有积水？",
        "不要再提这条建议。",
        "原文 E8",
        "E8 对哪些人适用？",
        "他们为什么这样建议，后来采纳了吗？",
    ],
)
def test_content_queries_and_additional_questions_do_not_become_an_answer_link(q):
    old = parent(paper("We propose a barrier."))
    assert select_proposals(follow(old, q), uuid4(), old) is None


def test_reuse_only_the_exact_existing_continuation():
    source = forward(line("Faster."), line("Less rain."))
    old = parent(source)
    d = old.documents[0]
    for cited, valid in (([3, 4], True), ([3], False), ([4], False), ([4, 3], False)):
        keys = tuple(f"E{pos + 6}" for pos in cited)
        refs = labels(source, [(k, idx) for k, idx in zip(keys, cited, strict=True)])
        item = d.points[0].model_copy(update=dict(labels=("E3", "E8", *keys), continuation=keys))
        prior = old.model_copy(
            update=dict(
                documents=(d.model_copy(update=dict(points=(item,))),),
                references=(*old.references, *refs),
                claims=(ReadClaim(text="proposal", labels=item.labels, quotes=item.quotation),),
            )
        )
        sel = select_proposals(follow(prior), uuid4(), prior)
        assert isinstance(sel, Selected)
        result = rationale_plan(sel, (source,))
        if not valid:
            assert result is None
        else:
            assert result
            assert result[1].documents[0].points[0].quotation == ("E8", "E9", "E10")
            assert len(result[1].wanted) == 5


@pytest.mark.parametrize(
    "sentence",
    [
        "To meet the above requirements, staff suggested removing panels.",
        "To meet the above requirements, we did not propose moving panels.",
        "For the above reasons, we propose moving panels.",
        "To meet the above requirements, we propose moving panels. They proposed closing the ramp.",
        "To meet the above requirements, we propose moving panels?",
        "To meet the above requirements, we propose moving panels:",
        "To meet the above requirements, the board reports that we propose moving panels.",
        "为满足上述要求，另一家公司建议移开挡板。",
        "为满足上述要求，我们不建议移开挡板。",
    ],
)
def test_wrong_role_or_list_category_cannot_promote_a_statement(sentence):
    from citeweave.briefing.explanation import declared_action

    intro = "以下要求：" if sentence.startswith("为") else "Observe the following requirements:"
    doc = paper(intro, line("Reduce interference."), sentence)
    assert declared_action(doc, doc.units[4]) is None


def test_restore_only_an_unambiguous_first_person_statement_on_the_empty_side():
    from citeweave.briefing.contract import SearchFacet
    from citeweave.briefing.submissions import build_submissions

    topic = "panels"
    docs = (backward(), paper("Proposal 1: Store panels outside after use.", author="Birch"))
    f = ReadingFocus(
        topic=topic,
        terms=(topic,),
        origin="explicit",
        turn_id=uuid4(),
        purpose="compare",
        target="submissions",
        facets=(SearchFacet(name=topic, alternatives=(topic,)),),
    )
    before = build_submissions(docs, f)
    after = build_submissions(docs, f, declarations=True)
    assert before and after and not before.documents[0].points
    assert after.documents[1] == before.documents[1]
    assert all(after.wanted[j] == k for j, k in before.wanted.items())
    assert after.documents[0].declaration == "authored-list-1" and len(after.documents[0].points) == 1
    assert build_submissions(docs, f) == before
    matched = f.model_copy(update={"origin": "matched"})
    assert build_submissions(docs, matched, declarations=True) == build_submissions(docs, matched)
    for extra, expected in [
        (("Proposal 9: Carry the panels in a box.",), True),
        (
            (
                "Observe the following requirements:",
                line("Use a clean street."),
                "To meet the above requirements, we propose wider panels.",
            ),
            False,
        ),
    ]:
        other = paper(
            "Observe the following requirements:",
            line("Minimum width."),
            "To meet the above requirements, we propose yellow panels.",
            *extra,
        )
        plan = build_submissions((other, docs[1]), f, declarations=True)
        assert bool(plan.documents[0].points) == expected
        assert not plan.documents[0].declaration
    indirect = paper(
        "Observe the following requirements:",
        line("Preserve all panels."),
        "To meet the above requirements, we propose a ramp.",
    )
    assert not build_submissions((indirect, docs[1]), f, declarations=True).documents[0].points


@pytest.mark.parametrize(
    ("statement", "linked"),
    [
        ("We propose a lamp, since one bulb cannot cover the lobby.", True),
        ("We suggest a path since it is safer.", True),
        ("We recommend two desks because one does not suffice.", True),
        ("建议分开入场，因为通道太窄。", True),
        ("We have proposed using lamps since this year began.", False),
        ("We do not recommend an awning, since this site is windy.", False),
        ("We propose a lamp. It has been here since this building opened.", False),
        ("We suggest a ramp, but our neighbor proposes a lift because doors are narrow.", False),
        ("We suggest posting “since this is a trial” on the noticeboard.", False),
        ("We suggest shade, not because the bench is too hot.", False),
    ],
)
def test_cause_belongs_to_the_action_in_one_sentence(statement, linked):
    d = paper(statement)
    assertion = explanation(d, d.units[2], scoped=True)
    assert assertion == ("cause" if linked else "unlinked", (d.units[2],))


def test_scope_does_not_rewrite_legacy_meaning_and_preserves_unicode_offsets():
    from citeweave.briefing.rationale import review_clauses

    prefix = "We propose a 🚌 service, "
    cause = "since workers cannot walk home."
    doc = paper(prefix + cause)
    assert explanation(doc, doc.units[2])[0] == "unlinked"
    old = parent(doc)
    request = follow(old)
    turn = uuid4()
    selection = select_proposals(request, turn, old)
    assert isinstance(selection, Selected)
    focus, plan = rationale_plan(selection, (doc,), scoped=True)
    refs = labels(doc, [(k, i) for (_, i), k in plan.wanted.items()])
    quotes = tuple(Excerpt(label=r.label, text=doc.units[r.ordinal].text) for r in refs)
    review = review_clauses(plan.documents, quotes)
    (mark,) = review.causes
    assert (mark.label, mark.start, mark.end) == ("E8", len(prefix), len(prefix + cause))
    reading = old.model_copy(
        update=dict(
            id=turn,
            request=request,
            focus=focus,
            documents=plan.documents,
            references=refs,
            claims=claims(plan.documents),
            suggestions=plan.suggestions,
            title=plan.title,
            guidance=plan.guidance,
            rationale_review=review,
        )
    )
    result = ReadResult.model_validate(dict(reading=reading.model_dump(mode="json"), excerpts=quotes))
    assert result.reading.documents[0].points[0].rationale == "cause"
    for change in ({"label": "E3"}, {"start": mark.start + 1}, {"end": mark.end - 1}):
        invalid = result.model_dump(mode="json")
        invalid["reading"]["rationale_review"]["causes"][0].update(change)
        with pytest.raises(ValueError, match="reading_cause_mismatch"):
            ReadResult.model_validate(invalid)
    foreign = old.model_dump(mode="json")
    foreign["rationale_review"] = review.model_dump(mode="json")
    with pytest.raises(ValueError, match="reading_rationale_scope"):
        Reading.model_validate(foreign)
