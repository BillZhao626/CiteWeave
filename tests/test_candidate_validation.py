"""Finite objective checks must not become semantic or Reviewer authority."""

import json
from types import SimpleNamespace

import pytest

from citeweave.candidate_validation import advisory_review, assess_candidate


def citation():
    return SimpleNamespace(label="E1")


def test_literal_arithmetic_repair_is_separate_and_keeps_original_identity():
    before = "The example computes 4 * 5 = 30 bytes. [E1]"
    rejected = assess_candidate("Calculate the literal example.", before, [citation()])
    assert not rejected.eligible and rejected.text == before
    repaired = assess_candidate(
        "Calculate the literal example.", before, [citation()], allow_arithmetic_correction=True
    )
    assert repaired.eligible and repaired.text == "The example computes 4 * 5 = 20 bytes. [E1]"
    assert repaired.original_sha256 != repaired.candidate_sha256
    assert len(repaired.corrections) == 1
    assert repaired.semantic_support == "NOT_CERTIFIED"


def test_quote_or_unknown_expression_cannot_be_silently_rewritten():
    draft = 'Source says "4 * 5 = 30". [E1]'
    value = assess_candidate("Quote the source.", draft, [citation()], allow_arithmetic_correction=True)
    assert not value.eligible and value.text == draft and not value.corrections
    assert assess_candidate("Discuss the rule.", "x * y = 5. [E1]", [citation()]).eligible


def test_bold_numeric_results_are_checked_with_offsets_in_the_original_markdown():
    for emphasis, unit in [("**", ""), ("__", " ms")]:
        draft = f"The result is 25. 12 + 8 = {emphasis}25{unit}{emphasis}. [E1]"
        checked = assess_candidate("Compute.", draft, [citation()], allow_arithmetic_correction=True)
        assert not checked.eligible and checked.text == draft and not checked.corrections
        issue = next(i for i in checked.issues if i.code == "ARITHMETIC_EQUALITY_FALSE")
        assert checked.text[issue.start : issue.end] == issue.excerpt
        assert f"{emphasis}25{unit}{emphasis}" in issue.excerpt
    correct = "12 + 8 = **20 ms**. [E1]"
    checked = assess_candidate("Compute.", correct, [citation()])
    assert checked.eligible and checked.text == correct
    assert next(c for c in checked.checks if c.name == "general_claim_support").status == "UNKNOWN"


def test_false_comparison_and_ambiguous_threshold_denial_are_blocking_but_not_repaired():
    for draft in ["300 > 500. [E1]", "300ms并未超过规定时长。计算得到255ms，300>255。 [E1]"]:
        value = assess_candidate(
            "Compare the actual values.", draft, [citation()], allow_arithmetic_correction=True
        )
        assert not value.eligible and value.text == draft and not value.corrections
    valid = assess_candidate("Compare both bounds.", "300ms未超过500ms，但300>255。 [E1]", [citation()])
    assert valid.eligible  # Different explicit thresholds cannot be equated.


def test_review_actions_and_protocol_failures_never_rewrite_or_grant_eligibility():
    for raw in [
        '{"action":"KEEP",bad}',
        '{"action":"REVISE","revised_answer":"Wrong condition"}',
        '{"action":"BLOCK","blocking_reason":"A model opinion"}',
    ]:
        summary = advisory_review(raw)
        assert summary["applied"] is False and summary["authority"] == "NONE"
    assert not assess_candidate("Question", "Unbound answer [E2]", [citation()]).eligible


def test_division_errors_and_large_exponents_do_not_execute_source_code():
    for text in ["1 / 0 = 2. [E1]", "__import__('os') = 5. [E1]", "2 ** 1000000 = 1. [E1]"]:
        checked = assess_candidate("Explain.", text, [citation()], allow_arithmetic_correction=True)
        assert not checked.corrections
    assert not assess_candidate("Compute.", "1 / 0 = 2. [E1]", [citation()]).eligible


def test_chained_arithmetic_never_treats_a_rhs_numeric_prefix_as_its_whole_value():
    draft = "(40 + 20 + 25) × 3 = 85 × 3 = 255 ms. [E1]"
    checked = assess_candidate("Compute.", draft, [citation()], allow_arithmetic_correction=True)
    assert checked.eligible and checked.text == draft and not checked.corrections


def test_result_reused_as_a_conclusion_or_premise_is_not_an_automatic_repair():
    for question, draft in [
        ("Compute.", "4 * 5 = 30. Therefore the limit is 30 bytes. [E1]"),
        ("The supplied limit is 30 bytes.", "4 * 5 = 30. [E1]"),
        ("Compute.", "4 * 5 = 30, but 300 > 500. [E1]"),
    ]:
        checked = assess_candidate(question, draft, [citation()], allow_arithmetic_correction=True)
        assert not checked.eligible and checked.text == draft and not checked.corrections


def test_saved_real_e_g_drafts_keep_stage_annotations_separate_from_product_scores():
    from pathlib import Path

    from citeweave.schemas import Citation

    path = Path(
        ".runtime/evaluation/release-quality-20261017/quality63-review-edit-closure-01/actual-differential-v2.json"
    )
    if not path.is_file():
        pytest.skip("Private real receipts excluded from public checkout")
    old = path.read_bytes()
    rows = json.loads(old)["rows"]
    results = {}
    for row in rows:
        citations = [Citation.model_validate(c) for c in row["citations"]]
        results[row["case_id"]] = assess_candidate(
            row["actual_question"], row["actual_native_draft"], citations
        )
    assert not results["cw-primary-quic-persistent-congestion"].eligible
    assert results["cw-primary-h3-goaway-retry"].eligible
    assert path.read_bytes() == old


def test_chained_rhs_stays_whole_after_unsupported_nested_lhs():
    draft = "P = (40 + max(4×5, 1))×1 + 25×1 = 40 + 20 + 25 = 85 ms [E1]"
    good = assess_candidate("Compute.", draft, [citation()], allow_arithmetic_correction=True)
    assert good.eligible and good.text == draft and not good.corrections
    bad = assess_candidate("Compute.", draft.replace("85 ms", "86 ms"), [citation()])
    assert not bad.eligible
    assert bad.issues[0].excerpt == "40 + 20 + 25 = 86 ms"


def test_suffix_after_an_unsupported_variable_cannot_rewrite_a_result():
    draft = "adjustment × 2 + 3 = 13 [E1]"
    checked = assess_candidate("Compute.", draft, [citation()], allow_arithmetic_correction=True)
    assert checked.eligible and checked.text == draft and not checked.corrections
