"""Authored controls and exact historical Judge replay; no Provider or Human import."""

import copy
import json

import pytest
from test_evaluation_core_v1 import review_plan

from citeweave.agent_closure import RecoveryClosureTools, SemanticClosureTools
from citeweave.evaluation.foundation.answer_quality import diagnose_answer
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.hybrid import JudgeIdentity, JudgeProviderAdapter, StructuredGrade
from citeweave.evaluation.foundation.judge_partition import bind_batch_output
from citeweave.settings import ROOT, Settings


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import socket

    def forbidden(*a, **kw):
        raise AssertionError("semantic_closure_network_forbidden")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)


def observation(**changes):
    values = dict(
        necessary_aspects={"mechanism": "PASS", "condition": "PASS"},
        conclusion_consistency="PASS",
        supported_subset_retained="PASS",
        party_direction="PASS",
        premise_rule_example_separation="PASS",
    )
    return dict(values, **changes)


@pytest.mark.parametrize(
    "check",
    [
        "conclusion_consistency",
        "supported_subset_retained",
        "party_direction",
        "premise_rule_example_separation",
    ],
)
def test_core_contradiction_refusal_direction_and_example_errors_cap_task(check):
    raw = observation(**{check: "FAIL"})
    before = copy.deepcopy(raw)
    result = diagnose_answer(raw)
    assert result["task_diagnostic"] == "FAIL"
    assert result["critical_failures"] == [check]
    assert raw == before and not result["execution_state_changed"]
    assert result["observations"]["necessary_aspects"]["mechanism"] == "PASS"


def test_missing_condition_partial_and_missing_assessment_never_pass():
    assert (
        diagnose_answer(observation(necessary_aspects={"main": "PASS", "end_condition": "FAIL"}))[
            "task_diagnostic"
        ]
        == "PARTIAL"
    )
    assert diagnose_answer(dict(necessary_aspects={"main": "PASS"}))["task_diagnostic"] == "PENDING"
    assert diagnose_answer(observation(necessary_aspects={}))["task_diagnostic"] == "PENDING"


def test_given_parameter_correct_main_and_additional_attribution_severity_separate():
    raw = observation(supplemental_claims={"universal_parameter_attribution": "FAIL"})
    assert diagnose_answer(raw)["task_diagnostic"] == "PENDING"
    assert diagnose_answer(dict(raw, supplemental_materially_misleading="PASS"))["task_diagnostic"] == "PASS"
    assert diagnose_answer(dict(raw, supplemental_materially_misleading="FAIL"))["task_diagnostic"] == "FAIL"


def test_new_prompts_are_opt_in_and_preserve_protocol_sources_and_scope():
    for base, new in (
        ("answer-quality-recovery-v3", "answer-semantic-closure-v1"),
        ("agent-quality-recovery-v3", "agent-semantic-closure-v1"),
    ):
        old = (ROOT / "prompts" / (base + ".txt")).read_bytes()
        candidate = (ROOT / "prompts" / (new + ".txt")).read_bytes()
        assert candidate.startswith(old)
        assert b"cw-primary" not in candidate and b"255ms" not in candidate
        assert b"SAME proposition" in candidate and b"sent/received direction" in candidate
    assert SemanticClosureTools.final_answer is RecoveryClosureTools.final_answer
    assert SemanticClosureTools.working_set is RecoveryClosureTools.working_set
    assert Settings.model_fields["telecom_answer_prompt"].default == "answer-telecom-v1"
    assert Settings.model_fields["conversation_citation_presentation"].default == "strict-inline-v1"


def adapter(plan):
    return JudgeProviderAdapter(
        JudgeIdentity(
            id="synthetic-closure-control",
            version="1",
            model="authored-control",
            provider="offline",
            prompt=plan.judge_input.prompt,
            rubric=plan.judge_input.rubric,
            origin="SYNTHETIC_PROVIDER_FREE",
        )
    )


@pytest.mark.parametrize(
    "mutation", ["extra_metric", "missing_metric", "wrong_unit", "duplicate_unit", "wrong_plan"]
)
def test_judge_identity_failures_remain_invalid_with_no_assessment(mutation):
    plan = review_plan()
    raw = dict(
        plan_sha256=digest(plan),
        labels={
            m: [dict(item_id=i, verdict="PASS", reference="Authored control") for i in ids]
            for m, ids in plan.units.items()
        },
    )
    assert adapter(plan).grade(plan, json.dumps(raw)).status == "SCORED"
    metric = next(iter(raw["labels"]))
    if mutation == "extra_metric":
        raw["labels"]["invented_metric"] = []
    elif mutation == "missing_metric":
        del raw["labels"][metric]
    elif mutation == "wrong_unit":
        raw["labels"][metric][0]["item_id"] = "invented"
    elif mutation == "duplicate_unit":
        raw["labels"][metric].append(raw["labels"][metric][0])
    else:
        raw["plan_sha256"] = "0" * 64
    result = adapter(plan).grade(plan, json.dumps(raw))
    assert result.status == "INVALID" and result.assessment is None


def test_batch_schema_fixes_hash_metrics_positions_and_leaves_verdict_unknown():
    plan = review_plan()
    original = dict(output_schema=StructuredGrade.model_json_schema())
    bound = bind_batch_output(plan, original)
    props = bound["output_schema"]["properties"]
    assert props["plan_sha256"]["const"] == digest(plan)
    assert "const" not in original["output_schema"]["properties"]["plan_sha256"]
    for metric, ids in plan.units.items():
        schema = props["labels"]["properties"][metric]
        assert schema["items"] is False
        assert schema["minItems"] == schema["maxItems"] == len(ids)
        assert [x["properties"]["item_id"]["const"] for x in schema["prefixItems"]] == list(ids)
        assert all(x["verdict"].startswith("<") for x in bound["output_template"]["labels"][metric])


@pytest.mark.parametrize("kind", ["duplicate_plan", "duplicate_metric", "duplicate_verdict", "nonfinite"])
def test_judge_ambiguous_json_cannot_silently_overwrite_an_identity_or_verdict(kind):
    plan = review_plan()
    raw = json.dumps(
        dict(
            plan_sha256=digest(plan),
            labels={
                m: [dict(item_id=i, verdict="PASS", reference="Authored control") for i in ids]
                for m, ids in plan.units.items()
            },
        )
    )
    if kind == "duplicate_plan":
        raw = raw.replace('"plan_sha256":', '"plan_sha256":"' + "0" * 64 + '","plan_sha256":', 1)
    elif kind == "duplicate_metric":
        metric = next(iter(plan.units))
        raw = raw.replace('"' + metric + '":', '"' + metric + '":[],"' + metric + '":', 1)
    elif kind == "duplicate_verdict":
        raw = raw.replace('"verdict": "PASS"', '"verdict":"FAIL","verdict":"PASS"', 1)
    else:
        raw = raw.replace('"reference": "Authored control"', '"reference": NaN', 1)
    result = adapter(plan).grade(plan, raw)
    assert result.status == "INVALID" and result.assessment is None
