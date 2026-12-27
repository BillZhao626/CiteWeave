"""The menu is an invitation to search, not a saved claim."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_submissions import ask, numbered, paper

from citeweave.briefing import topics
from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route


def menu(docs, prior=None, *, publishers=None, aliases=None, selection=None):
    ids = tuple(d.source.version_id for d in docs)
    req = ReadRequest(version_ids=ids, question="各方如何建议？")
    if not prior:
        prior = SimpleNamespace(
            id=uuid4(),
            focus=route(req, uuid4(), None)[0],
            choice=None,
            request=req,
            effective_ids=selection or ids,
        )
    prior.thread_id = prior.id
    return topics.discover(
        docs,
        prior,
        lambda req, turn: resolve_choice(
            tuple(d.source for d in docs), req, turn, prior, publisher_aliases=publishers or {}
        ),
        aliases or {},
        linked=True,
    )


def proposals():
    return (
        paper(
            "Proposal 1: Only evaluate RD7 in summer.",
            "Proposal 2: Only evaluate RD7 in summer.",
            "Observation: RD7 risks extend through winter.",
            "Proposal: Confirm RD70 costs.",
            author="Orchard",
        ),
        paper(
            numbered("Start the RD7 evaluation with soil testing."),
            numbered("Measure costs in the second week.", level=1),
            "Proposal: Review RD7 risks before expansion.",
            author="Rain",
        ),
        paper(
            "Observation: Delay the RD7 evaluation.",
            "Proposal: Include RD7 costs in the first phase.",
            author="Soil",
        ),
    )


def test_topics_are_conjunctions_inside_one_proposal_not_adjacent_or_observed_text():
    docs = proposals()
    response = menu(docs)
    rows = {x.terms: x for x in response.rows}
    assert rows[("RD7", "评估")].counts == (2, 1, 0)
    assert rows[("RD7", "费用")].counts == (0, 1, 1)
    assert rows[("RD7",)].counts == (2, 2, 1)
    assert ("RD7", "风险") not in rows and ("RD70",) not in rows
    assert response.version_ids == tuple(d.source.version_id for d in docs)
    for item in response.rows:
        saved = ask(docs, item.question)
        assert tuple(d.source.matched for d in saved.plan.documents) == item.counts
        assert tuple(f.name for f in saved.focus.facets) == item.terms
        assert saved.effective_ids == response.version_ids


def test_draft_cannot_carry_an_old_object_invisibly_or_narrow_a_publisher():
    docs = proposals()
    first = ask(docs, "各方对 RD7 分别有什么建议？")
    assert first
    assert ("费用",) in {row.terms for row in menu(docs).rows}
    options = menu(docs, first)
    assert ("费用",) not in {row.terms for row in options.rows}
    assert ("RD7", "费用") in {row.terms for row in options.rows}
    assert not any("RD7" in x.terms for x in menu(docs, publishers={"RD7": "Rain"}).rows)


def test_no_joint_menu_on_a_changed_selection_duplicate_signature_or_missing_witness():
    a, b, c = proposals()
    altered = replace(c, source=c.source.model_copy(update={"publisher": "Someone else"}))
    for pair in [(a,), (a, altered), (a, paper("Proposal: Review RD7 costs.", author="orchard"))]:
        with pytest.raises(HTTPException, match="reading_topic_scope"):
            menu(pair)
    with pytest.raises(HTTPException, match="reading_topic_scope"):
        menu((a, b, c), selection=(a.source.version_id, b.source.version_id))


def test_repeat_support_does_not_turn_the_top_row_into_a_vote():
    a = paper(
        "Proposal: Limit CD9 costs next year.",
        *[f"Proposal {i}: Make ZZ7 available to students." for i in range(1, 7)],
    )
    b = paper(
        "Proposal: Check CD9 costs before rollout.",
        *[f"Proposal {i}: Study ZZ7 in summer." for i in range(1, 7)],
        author="Harbor",
    )
    rows = menu((a, b)).rows
    assert rows[0].terms == ("CD9", "费用")
    assert next(r.counts for r in rows if r.terms == ("ZZ7",)) == (6, 6)


def test_empty_and_resource_limited_search_never_suggest_a_truncated_comparison(monkeypatch):
    a, b, c = proposals()
    assert menu((a, paper("Observation: Review RD7 costs.", author="New"))).rows == ()
    monkeypatch.setattr(topics, "_MAX_KEYS", 1)
    with pytest.raises(HTTPException, match="reading_topic_capacity"):
        menu((a, b, c))
