"""A signed answer projects checked positions, never a summary-based merge."""

from types import SimpleNamespace

import pytest
from test_reading_proposal_scope import run
from test_reading_submissions import paper

from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.submissions import detailed_proposals, proposal_claims, short_topic


def pair():
    return tuple(
        paper(
            f"建议：PS7 定位到{name}区。",
            f"建议：PS7 交还给{name}区管理员。",
            f"建议：PS7 在{day}统一检查。",
            "建议：PS8 禁止借用。",
            author=name,
        )
        for name, day in (("River", "周一"), ("Bay", "周六"))
    )


def test_same_summary_different_conditions_are_not_votes_or_duplicates():
    _, answer = run(pair(), "两家对 PS7 有什么建议？")
    assert answer.revision == "document-brief-1"
    assert len(answer.claims) == 2 and all(len(d.points) == 3 for d in answer.documents)
    assert all(len({p.summary for p in d.points}) == 1 for d in answer.documents)
    assert detailed_proposals(answer.focus, answer.documents)
    answer.revision = "signed-brief-2"
    claims = proposal_claims(answer)
    assert len(claims) == 6
    assert [c.quotes for c in claims] == [p.quotation for d in answer.documents for p in d.points]
    for c, doc in zip(claims, [d for d in answer.documents for _ in d.points], strict=True):
        assert doc.source.identity in c.labels
    assert not detailed_proposals(answer.focus.model_copy(update={"origin": "continued"}), answer.documents)
    assert not detailed_proposals(answer.focus, answer.documents[:1])


def preceding():
    docs = pair()
    _, a = run(docs, "两家对 PS7 有哪些建议？")
    a.focus = a.focus.model_copy(update={"facets": (), "target": None})
    return a


def test_generic_comparison_needs_an_actual_cited_proposal_on_every_side():
    prev = preceding()
    request = ReadRequest(version_ids=prev.effective_ids, question="还有演出时间呢？")
    assert short_topic(request, prev, {}) == "演出时间"
    for attr, value in (
        ("documents", prev.documents[:1]),
        ("documents", (prev.documents[0], prev.documents[1].model_copy(update={"points": ()}))),
        ("claims", prev.claims[:1]),
        ("focus", prev.focus.model_copy(update={"purpose": "find"})),
        ("focus", prev.focus.model_copy(update={"origin": "continued"})),
    ):
        assert short_topic(request, SimpleNamespace(**{**vars(prev), attr: value}), {}) is None


@pytest.mark.parametrize(
    "bad", ["那入场条件被采纳了吗？", "还有其他人呢？", "那原文呢？", "换个话题", "那为什么呢？"]
)
def test_new_term_cannot_take_over_an_action_or_anaphora(bad):
    prev = preceding()
    assert not short_topic(ReadRequest(version_ids=prev.effective_ids, question=bad), prev, {})


def test_only_bound_positions_decide_if_a_comparison_is_of_proposals():
    prev = preceding()
    request = ReadRequest(version_ids=prev.effective_ids, question="还有演出时间呢？")
    first, second = prev.documents
    note = first.points[1].model_copy(update={"category": "observation"})
    prev.documents = (first.model_copy(update={"points": (first.points[0], note)}), second)
    assert short_topic(request, prev, {}) == "演出时间"

    # A nearby observation only matters once it is part of what the user saw.
    cited = prev.claims[0].model_copy(update={"labels": note.labels, "quotes": note.quotation})
    for claim in (cited, cited.model_copy(update={"quotes": ()})):
        mixed = SimpleNamespace(**{**vars(prev), "claims": (*prev.claims, claim)})
        assert short_topic(request, mixed, {}) is None
    # One quote cannot identify two points, even with the same byline.
    prev.documents = (first.model_copy(update={"points": (first.points[0], first.points[0])}), second)
    assert short_topic(request, prev, {}) is None


def test_continued_comparison_must_preserve_the_object_and_every_filter():
    docs = tuple(
        paper(
            "建议：K7 的费用按季度结算。",
            "建议：K7 的费用单列运输开支。",
            "建议：K8 的费用按月结算。",
            author=name,
        )
        for name in ("Lake", "Field")
    )
    _, first = run(docs, "两家对 K7 有哪些建议？")
    _, current = run(docs, "那费用方面呢？", prior=first)
    f = current.focus
    assert f.origin == "continued" and f.turn_id == first.id
    assert len(f.facets) == 2 and f.refinements == ("费用",)
    assert all(len(d.points) == 2 for d in current.documents)
    assert detailed_proposals(f, current.documents)
    current.revision = "signed-brief-2"
    assert len(proposal_claims(current)) == 4
    for change in (
        {"turn_id": None},
        {"refinements": ()},
        {"refinements": ("预算",)},
        {"topic": "K8"},
        {"terms": ("K8",)},
        {"purpose": "find"},
        {"origin": "returned"},
    ):
        assert not detailed_proposals(f.model_copy(update=change), current.documents)
