"""Human review import, disagreement, revision and HTML blinding boundaries."""

import pytest
from test_evaluation_e1a_evidence import material, resolver

from citeweave.evaluation.foundation.contracts import ArtifactRef, Gold, Task, digest
from citeweave.evaluation.foundation.gold_workflow import (
    REQUIRED_CHECKS,
    HumanReviewer,
    ReviewDecision,
    approve_gold,
    build_packet,
    render_packet,
)
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup


def packet():
    binding, r = material(text="Original evidence <script>alert(1)</script>")
    task = Task(
        id="task",
        family_id="family",
        split="Development",
        question="Original question?",
        source_ids=("original",),
        source_groups=("original",),
        correlation_keys=("original",),
    )
    ref = ArtifactRef(id="rubric", version="1", sha256="a" * 64)
    gold = Gold(
        id="gold",
        version="1",
        task_id=task.id,
        status="PROVISIONAL",
        answerable=True,
        required_aspects=("aspect",),
        reference="Proposed answer",
    )
    return build_packet(
        resolver=resolver(binding),
        task=task,
        dataset=ref,
        gold=gold,
        groups=(SupportGroup(group_id="group", alternatives=[[r]]),),
        aspects=(Aspect(aspect_id="aspect", description="Necessary condition", required_groups=["group"]),),
        rubric=ref,
        instructions="Original rubric",
        author_id="author",
        answerability="ANSWERABLE",
        scope_limitations="Original test scope",
        packet_id="packet",
    )


def decision(p, reviewer, **updates):
    return ReviewDecision(
        packet_sha256=digest(p),
        gold_sha256=digest(p.proposed_gold),
        rubric_sha256=p.rubric.sha256,
        reviewer_id=reviewer,
        decision="APPROVE",
        checked_items=REQUIRED_CHECKS,
        rationale="Synthetic test declaration, never real Human evidence",
        timestamp="2026-10-09",
        independent_blind=True,
        **updates,
    )


def roster(*names):
    return tuple(
        HumanReviewer(
            id=n, owner_attestation=ArtifactRef(id="synthetic-test-attestation", version="1", sha256="a" * 64)
        )
        for n in names
    )


def test_blind_html_hides_gold_and_injection_is_escaped():
    p = packet()
    html = render_packet(p, blind=True)
    assert "Proposed answer" not in html and "Necessary condition" not in html
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "Proposed answer" in render_packet(p)


def test_two_independent_reviews_and_receipt_bind_approved_gold():
    p = packet()
    approved, receipt = approve_gold(
        p, (decision(p, "h1"), decision(p, "h2")), roster("h1", "h2"), independent_required=True
    )
    assert approved.review_receipt.sha256 == digest(receipt)
    assert approved.status == "HUMAN_REVIEWED" and p.proposed_gold.status == "PROVISIONAL"


def test_one_author_model_or_duplicate_human_cannot_meet_independence():
    p = packet()
    for decisions, people in (
        ((decision(p, "h1"),), roster("h1")),
        ((decision(p, "author"), decision(p, "h2")), roster("author", "h2")),
        ((decision(p, "h1"), decision(p, "h1")), roster("h1")),
    ):
        with pytest.raises(ValueError):
            approve_gold(p, decisions, people, independent_required=True)


def test_changed_gold_or_rubric_and_incomplete_checks_cannot_reuse_review():
    p = packet()
    for update in ({"gold_sha256": "b" * 64}, {"rubric_sha256": "b" * 64}, {"checked_items": ()}):
        with pytest.raises(ValueError):
            approve_gold(p, (decision(p, "h1").model_copy(update=update),), roster("h1"))


def test_disagreement_requires_third_human_exact_decision_chain():
    p = packet()
    left = decision(p, "h1")
    right = decision(p, "h2").model_copy(update={"decision": "DISAGREE"})
    with pytest.raises(ValueError, match="unresolved"):
        approve_gold(p, (left, right), roster("h1", "h2"), independent_required=True)
    adjudication = decision(p, "h3", adjudicates=(digest(left), digest(right)))
    gold, _ = approve_gold(
        p, (left, right), roster("h1", "h2", "h3"), independent_required=True, adjudication=adjudication
    )
    assert gold.status == "ADJUDICATED"
    with pytest.raises(ValueError, match="adjudication"):
        approve_gold(
            p,
            (left, right),
            roster("h1", "h2", "h3"),
            independent_required=True,
            adjudication=adjudication.model_copy(update={"reviewer_id": "h1"}),
        )
