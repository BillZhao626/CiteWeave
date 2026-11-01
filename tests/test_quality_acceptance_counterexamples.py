"""Authored scoring controls, never real answer gains or Human calibration.

Semantic observations here are explicit fixtures. This validates evaluation
aggregation/authority and finite checks, not an automatic prose classifier.
"""

from types import SimpleNamespace

import pytest
from test_quality_archive_adapter import fixture_raw, fixture_task_gold

from citeweave.candidate_validation import assess_candidate
from citeweave.evaluation.foundation.answer_quality import diagnose_answer
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.quality_archive_adapter import core_projection


@pytest.mark.parametrize(
    "case,changes,expected",
    [
        ("complete_supported", {}, "PASS"),
        ("correct_incomplete", {"necessary_aspects": {"rule": "PASS", "exception": "FAIL"}}, "PARTIAL"),
        ("false_extra_condition", {"conclusion_consistency": "FAIL"}, "FAIL"),
        ("unsupported_critical_fact", {"premise_rule_example_separation": "FAIL"}, "FAIL"),
        ("true_citation_wrong_entailment", {"supported_subset_retained": "FAIL"}, "FAIL"),
        ("reasonable_refusal", {}, "PASS"),
        ("excessive_refusal", {"supported_subset_retained": "FAIL"}, "FAIL"),
        ("reviewer_regression", {"conclusion_consistency": "FAIL"}, "FAIL"),
        ("tool_ok_answer_wrong", {"party_direction": "FAIL"}, "FAIL"),
    ],
)
def test_explicit_semantic_observations_do_not_lose_counterexamples(case, changes, expected):
    observation = dict(
        necessary_aspects={"rule": "PASS", "exception": "PASS"},
        conclusion_consistency="PASS",
        supported_subset_retained="PASS",
        party_direction="PASS",
        premise_rule_example_separation="PASS",
    )
    result = diagnose_answer(observation | changes)
    assert result["task_diagnostic"] == expected
    assert not result["formal_human_approval"] and not result["semantic_inference_performed"]


def test_missing_citation_and_bold_arithmetic_fail_but_legal_label_does_not_prove_entailment():
    citation = SimpleNamespace(label="E1")
    assert not assess_candidate("Explain.", "A factual answer without a citation.", [citation]).eligible
    assert not assess_candidate("Compute.", "12 + 8 = **25**. [E1]", [citation]).eligible
    legal = assess_candidate("Explain.", "An unsupported assertion. [E1]", [citation])
    assert legal.eligible  # This is finite publication eligibility, not semantic PASS.
    assert next(c for c in legal.checks if c.name == "general_claim_support").status == "UNKNOWN"


@pytest.mark.parametrize("status", ["FAILED", "UNKNOWN", "BLOCKED"])
def test_provider_complete_with_no_final_never_changes_business_success_or_denominators(status):
    task, gold = fixture_task_gold()
    raw = fixture_raw() | dict(status=status, actual_answer=None, provider=[{"status": "COMPLETED"}])
    _, score, _ = core_projection(
        task,
        gold,
        raw,
        None,
        batch_id="authored-controls",
        task_id=task["id"],
        record_ref=ArtifactRef(id="authored-receipt", version="1", sha256=digest(raw)),
    )
    scores = {s.metric_id: s for s in score.scores}
    assert scores["quality_terminal_legal"].value == 0
    assert scores["necessary_aspect_completeness"].denominator == 2
    assert scores["task_success"].status == "MISSING"
    assert scores["claim_evidence_support"].status == "MISSING"
