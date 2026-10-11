"""Additive diagnostic integrity; synthetic views never create Human/Judge evidence."""

import json

import pytest
from pydantic import ValidationError

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.development_projection import (
    DevelopmentDiagnosticView,
    DevelopmentJudgeView,
)
from citeweave.evaluation.foundation.expert_projection import CampaignView
from citeweave.evaluation.foundation.hybrid import JudgeIdentity, JudgeResult


def reference():
    return ArtifactRef(id="synthetic", version="1", sha256="0" * 64)


def judge_view():
    ref = reference()
    form = dict(
        id="",
        timestamp="",
        independent_blind=False,
        reviewer=dict(id=""),
        grade=dict(
            plan_sha256=ref.sha256,
            labels={"claim_correctness": [dict(item_id="c1", verdict="PENDING", reference="")]},
        ),
    )
    result = JudgeResult(
        id="synthetic",
        version="1",
        judge=JudgeIdentity(
            id="synthetic",
            version="1",
            provider="fake",
            model="none",
            prompt=ref,
            rubric=ref,
            origin="SYNTHETIC_PROVIDER_FREE",
        ),
        plan=ref,
        status="INVALID",
        raw_sha256=digest("{}"),
    )
    return dict(
        plan=ref,
        result=result,
        transport="COMPLETED",
        call_id="synthetic",
        raw_output="{}",
        actual_models=("none",),
        reserved_cny=0,
        blank_human_form_json=json.dumps(form),
        limitations=("Synthetic contract test; no provider call.",),
    )


@pytest.mark.parametrize("conflict", ["raw_output", "plan", "human_identity", "human_label"])
def test_diagnostic_rejects_mixed_output_plan_or_prepopulated_human(conflict):
    value = judge_view()
    assert DevelopmentJudgeView(**value).human_labels == 0
    if conflict == "raw_output":
        value["raw_output"] = "different"
    elif conflict == "plan":
        value["plan"] = reference().model_copy(update={"sha256": "1" * 64})
    else:
        form = json.loads(value["blank_human_form_json"])
        if conflict == "human_identity":
            form["reviewer"]["id"] = "not-a-blank-form"
        else:
            form["grade"]["labels"]["claim_correctness"][0]["verdict"] = "PASS"
        value["blank_human_form_json"] = json.dumps(form)
    with pytest.raises(ValidationError):
        DevelopmentJudgeView(**value)


def test_skipped_is_exclusive_and_abstention_is_an_accepted_subset():
    value = dict(
        id="synthetic",
        manifest=reference(),
        status="TEST",
        planned=3,
        accepted=1,
        failed=1,
        unknown=0,
        not_run=0,
        skipped_by_dependency=1,
        scoped_abstention=1,
        provider_calls=0,
        reserved_cny=0,
    )
    assert CampaignView(**value).planned == 3
    with pytest.raises(ValidationError, match="denominator"):
        CampaignView(**{**value, "not_run": 1})
    with pytest.raises(ValidationError, match="subset"):
        CampaignView(**{**value, "scoped_abstention": 2})


def test_refusal_text_cannot_invent_a_scoped_abstention_state():
    value = dict(
        source_commit="0" * 40,
        configuration=reference(),
        repair_candidate="synthetic",
        result_kind="documentary_answer",
        scoped_abstention=True,
    )
    with pytest.raises(ValidationError, match="requires_product_state"):
        DevelopmentDiagnosticView(**value)


def test_format_probe_preserves_raw_output_and_cannot_supply_a_fake_normalization():
    from citeweave.evaluation.foundation.development_format import json_format_probe

    value = judge_view()
    probe = json_format_probe(value["raw_output"])
    assert DevelopmentJudgeView(**value, format_probe_json=json.dumps(probe)).result.status == "INVALID"
    probe["normalized"] = '{"fabricated":"grade"}'
    with pytest.raises(ValidationError, match="format_probe_mismatch"):
        DevelopmentJudgeView(**value, format_probe_json=json.dumps(probe))


@pytest.mark.parametrize("field", ["estimated_cny", "reserved_cny"])
def test_five_yuan_projection_rejects_over_ceiling_even_with_valid_denominator(field):
    value = dict(
        id="e5-synthetic",
        manifest=reference(),
        status="TEST",
        planned=12,
        accepted=10,
        unknown=1,
        failed=1,
        not_run=0,
        provider_calls=28,
        judge_calls=6,
        ceiling_cny=5,
        reserved_cny=1,
    )
    assert CampaignView(**value).ceiling_cny == 5
    with pytest.raises(ValidationError, match="ceiling_mismatch"):
        CampaignView(**{**value, field: 5.01})
