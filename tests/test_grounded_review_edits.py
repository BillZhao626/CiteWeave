"""Original minimal edit controls, not semantic or real-model certificates."""

from types import SimpleNamespace

import pytest

from citeweave.grounded_review_edits import audit_review_edits


def finding(old, category="SOURCE_CONTRADICTION"):
    return SimpleNamespace(draft_excerpt=old, category=category, evidence=())


def test_reported_numeric_correction_preserves_other_actors_and_conditions():
    draft = "客户端仅当确认后发送。超时为15ms。服务器 MAY 继续等待。"
    revised = "客户端仅当确认后发送。超时为25ms。服务器 MAY 继续等待。"
    proof = audit_review_edits(draft, revised, [finding("超时为15ms")])
    assert proof["edits"][0]["before"] == "超时为15ms"
    assert proof["edits"][0]["after"] == "超时为25ms"
    assert proof["edits"][0]["changed_signal_categories"] == ["numeric"]
    assert proof["semantic_entailment"].startswith("UNVERIFIED")


@pytest.mark.parametrize(
    "unreported",
    ["服务器 MUST 继续等待。", "客户端 MAY 继续等待。", "服务器 MAY 不再等待。", "服务器仅当审批后等待。"],
)
def test_declaring_one_edit_does_not_authorize_other_modal_actor_or_condition_edits(unreported):
    draft = "原条件明确。错误数值15ms。服务器 MAY 继续等待。"
    with pytest.raises(ValueError, match="unreported_edit"):
        audit_review_edits(draft, "原条件明确。正确数值25ms。" + unreported, [finding("错误数值15ms")])


def test_two_disjoint_edits_are_bound_separately_in_source_order():
    draft = "前言。错误甲。保护条件和主体不变。错误乙。结束。"
    revised = "前言。正确甲。保护条件和主体不变。正确乙。结束。"
    proof = audit_review_edits(draft, revised, [finding("错误乙"), finding("错误甲")])
    assert [e["finding_index"] for e in proof["edits"]] == [1, 0]
    assert [e["after"] for e in proof["edits"]] == ["正确甲", "正确乙"]


@pytest.mark.parametrize(
    "draft,edits,code",
    [
        ("相同。相同。", [finding("相同")], "ambiguous"),
        ("甲乙丙", [finding("甲乙"), finding("乙丙")], "overlap"),
        ("甲乙", [finding("甲"), finding("乙")], "overlap"),
        ("甲乙丙", [finding("不存在")], "ambiguous"),
    ],
)
def test_ambiguous_overlapping_or_missing_report_regions_fail_closed(draft, edits, code):
    with pytest.raises(ValueError, match=code):
        audit_review_edits(draft, "replacement", edits)


def test_unchanged_findings_cannot_launder_an_unreported_change():
    with pytest.raises(ValueError, match="finding_without_edit"):
        audit_review_edits("甲。间隔。乙。", "甲。间隔。丙。", [finding("甲"), finding("乙")])


def test_changed_critical_signals_are_explicit_without_claiming_they_are_correct():
    proof = audit_review_edits(
        "client MUST send if x=1", "server MAY receive unless x=2", [finding("client MUST send if x=1")]
    )
    assert set(proof["edits"][0]["changed_signal_categories"]) == {
        "normative",
        "condition",
        "actor_direction",
        "numeric",
    }


def test_reported_removal_keeps_unmodified_answer_and_whitespace():
    proof = audit_review_edits(
        "  Supported [E1]\nUnsupported addendum.\n",
        "  Supported [E1]\n\n",
        [finding("Unsupported addendum.")],
    )
    assert proof["edits"][0]["after"] == ""


def test_repeated_protected_anchor_in_the_revision_is_not_guessed():
    with pytest.raises(ValueError, match="ambiguous"):
        audit_review_edits("甲#稳定#乙", "丙#稳定#伪造#稳定#丁", [finding("甲"), finding("乙")])


def test_fixed_edit_bound_is_enforced_before_scanning():
    with pytest.raises(ValueError, match="edit_bound"):
        audit_review_edits("x" * 20001, "y", [finding("x")])
