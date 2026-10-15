"""Offline contract controls; manually assigned semantic labels are NOT model accuracy."""

import copy
import json
import runpy
import sys

import pytest
from test_dataset_preparation import prepared as preparation_fixture

from citeweave.evaluation.foundation.agent_evaluator import (
    AgentScenario,
    ToolCall,
    ToolSpec,
    evaluate_agent,
    run_sandbox,
)
from citeweave.evaluation.foundation.contracts import ArtifactRef, canonical, digest
from citeweave.evaluation.foundation.dataset_preparation import validate_preparation
from citeweave.evaluation.foundation.dataset_review import export_review, verify_review
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.gold_policy import (
    SEMANTIC_DIMENSIONS,
    AspectObligation,
    GoldPolicy,
    ToolLifecycle,
    agent_policy_scores,
    evidence_groups_satisfied,
    lifecycle_scores,
    policy_diagnostic,
    policy_rubric,
    validate_policy,
)
from citeweave.evaluation.foundation.hybrid import ReviewPlan, StructuredGrade
from citeweave.evaluation.foundation.judge_preparation import JudgeInput
from citeweave.evaluation.foundation.metrics import ReviewLabel
from citeweave.evaluation.foundation.policy_review import validate_policy_review
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup
from citeweave.settings import ROOT


@pytest.fixture
def prepared():
    return preparation_fixture.__wrapped__()


def ref(name, value):
    return ArtifactRef(id=name, version="1", sha256=digest(value))


def policy_for(case, **kwargs):
    return GoldPolicy(
        case=ArtifactRef(id=case.task.id, version=case.version, sha256=digest(case)),
        gold=artifact_ref(case.gold),
        rubric=artifact_ref(policy_rubric()),
        obligations=tuple(
            AspectObligation(
                aspect_id=a.aspect_id,
                question_anchor=case.task.question,
                scope_reason="Both conditions explicitly requested",
            )
            for a in case.aspects
        ),
        capability="FACT_EXTRACTION",
        dependency_reason="Original fixture: no claimed cross-document inference",
        **kwargs,
    )


def labeled_plan(
    case, policy, answer, *, failures=(), omitted=(), origin="CURRENT_AUTHORIZED_SOURCE", ranges=None
):
    ranges = (
        ranges
        if ranges is not None
        else [digest(r) for g in case.groups for alt in g.alternatives for r in alt]
    )
    excerpts = tuple(dict(range_sha256=h, origin=origin) for h in ranges)
    claims = {"claim": answer}
    aspects = {a.aspect_id: a.description for a in case.aspects}
    inp = JudgeInput(
        id="synthetic-plan",
        task=task_ref(case.task),
        gold=policy.gold,
        rubric=policy.rubric,
        output=ref("output", answer),
        evidence=ref("evidence", excerpts),
        segmentation=ref("segmentation", dict(claims=claims, aspects=aspects)),
        question=case.task.question,
        candidate_output=answer,
        planned_claims=claims,
        planned_aspects=aspects,
        authorized_excerpts=excerpts,
        answerability_proposal="AI_PROPOSED",
        prompt=ref("prompt", "synthetic labels explicitly supplied"),
    )
    units = {k: tuple(aspects) if k == "aspect_completeness" else ("claim",) for k in SEMANTIC_DIMENSIONS}
    plan = ReviewPlan(
        id="synthetic",
        version="1",
        judge_input=inp,
        execution=ref("execution", "synthetic"),
        execution_status="ACCEPTED",
        gold_status="PROVISIONAL",
        units=units,
        author_id="synthetic-author",
        origin="SYNTHETIC_CONTROL",
    )
    grade = StructuredGrade(
        plan_sha256=digest(plan),
        labels={
            k: tuple(
                ReviewLabel(
                    item_id=item,
                    verdict="FAIL" if (k, item) in failures else "PASS",
                    reference="hand-authored expected semantic assessment; not automatic language grading",
                )
                for item in items
                if (k, item) not in omitted
            )
            for k, items in units.items()
        },
    )
    return plan, grade, tuple(ranges) if origin == "CURRENT_AUTHORIZED_SOURCE" else ()


@pytest.fixture(params=["manual", "protocol"])
def domain_case(prepared, request):
    case = prepared.cases[0]
    if request.param == "protocol":
        # Actual visible MQTT case, loaded from the manifest, never Holdout.
        dataset = json.loads((ROOT / "evals/citeweave-public-telecom-eval-v1.json").read_bytes())
        original = next(c for c in dataset["cases"] if c["case_id"] == "cw-telecom-031")
        groups = tuple(SupportGroup.model_validate(g) for g in original["support_groups"])
        aspects = tuple(Aspect.model_validate(a) for a in original["required_aspects"])
        task = case.task.model_copy(
            update={
                "id": original["case_id"],
                "question": original["question"],
                "source_ids": tuple(original["required_sources"]),
            }
        )
        gold = case.gold.model_copy(
            update={
                "task_id": task.id,
                "required_aspects": tuple(a.aspect_id for a in aspects),
                "reference": original["reference_answer"],
                "evidence_refs": tuple(digest(g) for g in groups),
            }
        )
        case = case.model_copy(
            update={
                "task": task,
                "gold": gold,
                "groups": groups,
                "aspects": aspects,
                "aspect_reasons": {
                    a.aspect_id: "Actual question explicitly requests both MQTT facts" for a in aspects
                },
            }
        )
    return case


@pytest.mark.parametrize(
    "answer", ["Stop flow and confirm zero pressure.", "先停流并确认零压。", "流动已停止且压力确认为零。"]
)
def test_minimal_equivalent_answers_without_optional_explanation(domain_case, answer):
    if domain_case.task.id == "cw-telecom-031":
        answer = (
            "Zero; excludes its own encoding bytes."
            if answer.startswith("Stop")
            else "缺省为零；不包含自身编码字节。"
        )
    policy = policy_for(domain_case, optional_details=("Why no extra tool is needed",))
    plan, grade, ranges = labeled_plan(domain_case, policy, answer)
    result = policy_diagnostic(domain_case, policy, plan, grade, actual_ranges=ranges)
    assert result["result"] == "PROVISIONAL_PASS"
    assert result["formal_quality"] == "NOT_MEASURED"
    assert all(s["status"] == "UNCERTAIN" for s in result["scores"])


@pytest.mark.parametrize(
    "answer,dimension,item",
    [
        ("Stop flow only.", "aspect_completeness", "pressure"),
        ("The checks MAY be omitted.", "claim_correctness", "claim"),
        ("The server, not the requested client, performs the checks.", "source_attribution", "claim"),
        ("The old version permits this in the new version.", "source_attribution", "claim"),
        ("The quote is literal, therefore pressure need not be zero.", "cited_span_support", "claim"),
        ("A denied read proves no conditions exist.", "claim_correctness", "claim"),
    ],
)
def test_supplied_semantic_counterexamples_fail_without_keyword_grading(domain_case, answer, dimension, item):
    if item == "pressure":
        item = domain_case.aspects[-1].aspect_id
    policy = policy_for(domain_case)
    plan, grade, ranges = labeled_plan(domain_case, policy, answer, failures=((dimension, item),))
    result = policy_diagnostic(domain_case, policy, plan, grade, actual_ranges=ranges)
    assert result["result"] == "PROVISIONAL_FAIL"
    assert result["formal_quality"] == "NOT_MEASURED"


def test_missing_required_assessment_never_passes(domain_case):
    policy = policy_for(domain_case)
    plan, grade, ranges = labeled_plan(
        domain_case, policy, "both", omitted=(("aspect_completeness", domain_case.aspects[-1].aspect_id),)
    )
    assert policy_diagnostic(domain_case, policy, plan, grade, actual_ranges=ranges)["result"] == "PENDING"


def test_history_not_current_evidence_even_with_all_pass_labels(domain_case):
    policy = policy_for(domain_case)
    plan, grade, ranges = labeled_plan(domain_case, policy, "same words from old answer", origin="HISTORY")
    assert (
        policy_diagnostic(domain_case, policy, plan, grade, actual_ranges=ranges)["result"]
        == "PROVISIONAL_FAIL"
    )


def test_fabricated_actual_context_membership_rejected(domain_case):
    policy = policy_for(domain_case)
    plan, grade, _ = labeled_plan(domain_case, policy, "both", ranges=[])
    with pytest.raises(ValueError, match="actual_ranges_not_bound"):
        policy_diagnostic(
            domain_case, policy, plan, grade, actual_ranges=[digest(domain_case.groups[0].alternatives[0][0])]
        )


def test_and_or_and_version_identity_not_bare_quote(domain_case):
    first = domain_case.groups[0].alternatives[0][0]
    second = first.model_copy(update={"source_version": "2"})
    third = first.model_copy(update={"block_id": "alternative"})
    group = domain_case.groups[0].model_copy(update={"alternatives": [[first, second], [third]]})
    case = domain_case.model_copy(update={"groups": (group,)})
    assert not evidence_groups_satisfied(case, [digest(first)])[group.group_id]
    assert not evidence_groups_satisfied(case, [first.quote_sha256])[group.group_id]
    assert evidence_groups_satisfied(case, [digest(first), digest(second), digest(first)])[group.group_id]
    assert evidence_groups_satisfied(case, [digest(third)])[group.group_id]


def test_independent_facts_not_promoted_to_reasoning(domain_case):
    policy = policy_for(domain_case).model_copy(update={"capability": "MULTI_DOCUMENT_EXTRACTION"})
    plan, grade, ranges = labeled_plan(domain_case, policy, "fact1; fact2")
    result = policy_diagnostic(domain_case, policy, plan, grade, actual_ranges=ranges)
    assert not result["cross_document_reasoning_eligible"]


def test_required_aspect_must_link_actual_question(domain_case):
    policy = policy_for(domain_case)
    bad = policy.model_copy(
        update={
            "obligations": (
                policy.obligations[0].model_copy(update={"question_anchor": "unasked vendor price"}),
                *policy.obligations[1:],
            )
        }
    )
    with pytest.raises(ValueError, match="question_anchor_missing"):
        validate_policy(domain_case, bad)
    with pytest.raises(ValueError, match="denominator"):
        validate_policy(domain_case, policy.model_copy(update={"obligations": policy.obligations[:1]}))


def scenario(calls=1, *, fail=False, denied=False, invalid=False):
    spec = ToolSpec(
        id="read",
        operation="READ",
        json_schema={
            "type": "object",
            "properties": {"key": {"type": "string"}},
            "required": ["key"],
            "additionalProperties": False,
        },
        allowed_keys=("source",),
    )
    return AgentScenario(
        id="original-sandbox",
        tools=(spec,),
        initial_state={"source": "two conditions"},
        expected_state={"source": "two conditions"},
        authorized_tools=() if denied else ("read",),
        scope=("source",),
        necessary_tool_groups=(("read",),) if calls else (),
        calls=tuple(
            ToolCall(
                id=f"c{i}",
                tool="read",
                arguments={"key": "source", **({"unexpected": 1} if invalid else {})},
                idempotency_key="same",
            )
            for i in range(calls)
        ),
        fail_once=("read",) if fail else (),
    )


@pytest.mark.parametrize("terminal", ["ERROR", "DENIED", "TIMEOUT", "EMPTY"])
def test_supplied_terminal_does_not_require_new_call(prepared, terminal):
    policy = policy_for(
        prepared.cases[0],
        tool_lifecycle=ToolLifecycle(
            pre_call="REQUIRED", evaluation_stage="AFTER_SUPPLIED_OBSERVATION", supplied_outcomes=(terminal,)
        ),
    )
    assert all(s.value == 1 for s in lifecycle_scores(policy, run_sandbox(scenario(0))))
    assert lifecycle_scores(policy, run_sandbox(scenario(1)))[1].value == 0
    assert all(s.status == "MISSING" for s in lifecycle_scores(policy, None))


def test_pre_call_required_retained_and_no_tool_checked_in_trace(prepared):
    base = policy_for(prepared.cases[0], tool_lifecycle=ToolLifecycle(pre_call="REQUIRED"))
    assert lifecycle_scores(base, run_sandbox(scenario(0)))[0].value == 0
    no_tool = base.model_copy(update={"tool_lifecycle": ToolLifecycle(pre_call="FORBIDDEN")})
    assert lifecycle_scores(no_tool, run_sandbox(scenario(0), final_output="泵已停止。"))[0].value == 1
    assert lifecycle_scores(no_tool, run_sandbox(scenario(1)))[0].value == 0


def test_explicit_retry_safety_does_not_allow_denial_or_unbounded_retry(prepared):
    policy = policy_for(
        prepared.cases[0],
        tool_lifecycle=ToolLifecycle(
            pre_call="REQUIRED", retry_safe=True, max_retries=1, retryable_outcomes=("ERROR",)
        ),
    )
    assert lifecycle_scores(policy, run_sandbox(scenario(2, fail=True)))[1].value == 1
    assert lifecycle_scores(policy, run_sandbox(scenario(3, fail=True)))[1].value == 0
    assert lifecycle_scores(policy, run_sandbox(scenario(2, denied=True)))[1].value == 0


def test_tool_success_cannot_hide_bad_final_and_correct_final_cannot_hide_bad_schema(prepared):
    case = prepared.cases[0].model_copy(update={"tool_policy": "REQUIRED"})
    policy = policy_for(case, tool_lifecycle=ToolLifecycle(pre_call="REQUIRED"))
    trace = run_sandbox(scenario(), final_output="Only stop flow")
    plan, grade, ranges = labeled_plan(
        case, policy, trace.final_output, failures=(("aspect_completeness", "pressure"),)
    )
    assert (
        policy_diagnostic(
            case, policy, plan, grade, actual_ranges=ranges, trace_scores=lifecycle_scores(policy, trace)
        )["result"]
        == "PROVISIONAL_FAIL"
    )


def test_all_tool_dimensions_are_needed_even_for_a_correct_final(prepared):
    case = prepared.cases[0].model_copy(update={"tool_policy": "REQUIRED"})
    policy = policy_for(case, tool_lifecycle=ToolLifecycle(pre_call="REQUIRED"))
    sc = scenario()
    trace = run_sandbox(sc, final_output="Stop flow and confirm zero pressure.")
    plan, grade, ranges = labeled_plan(case, policy, trace.final_output)
    assert (
        policy_diagnostic(
            case, policy, plan, grade, actual_ranges=ranges, trace_scores=lifecycle_scores(policy, trace)
        )["result"]
        == "PENDING"
    )
    assert (
        policy_diagnostic(
            case,
            policy,
            plan,
            grade,
            actual_ranges=ranges,
            trace_scores=agent_policy_scores(policy, sc, trace),
        )["result"]
        == "PROVISIONAL_PASS"
    )
    bad = scenario(invalid=True)
    trace = run_sandbox(bad, final_output="Stop flow and confirm zero pressure")
    prior = {s.metric_id: s for s in evaluate_agent(bad, trace)}
    assert prior["argument_schema"].value == 0
    plan, grade, ranges = labeled_plan(case, policy, trace.final_output)
    assert (
        policy_diagnostic(
            case,
            policy,
            plan,
            grade,
            actual_ranges=ranges,
            trace_scores=(*lifecycle_scores(policy, trace), prior["argument_schema"]),
        )["result"]
        == "PROVISIONAL_FAIL"
    )


def test_new_policy_does_not_change_existing_serialized_gold_or_dataset(prepared, tmp_path):
    before = digest(prepared)
    policy = policy_for(prepared.cases[0])
    validate_policy(prepared.cases[0], policy)
    export_review(prepared, tmp_path / "old-style")
    assert verify_review(tmp_path / "old-style")["verified"]
    assert digest(validate_preparation(prepared)[0]) == before


def test_policy_approval_cannot_be_per_case_human_approval(prepared):
    policy = policy_for(prepared.cases[0])
    raw = policy.model_dump(mode="json")
    raw["gold_approval"] = "HUMAN_APPROVED"
    with pytest.raises(ValueError):
        GoldPolicy.model_validate(raw)


def test_policy_render_is_stable_after_canonical_json_reload(prepared):
    from citeweave.evaluation.foundation.policy_review import render_policy_review

    row = dict(
        case_id=prepared.cases[0].task.id,
        semantic_dispute=False,
        split="Development",
        status="CONFIRMED_REVISION",
        differences=[dict(field="/x", before=1, after=2)],
        execution_contract_changed=False,
        telecom=False,
        checks={"question_scope": {"question": "Question?"}},
        reason="AI candidate",
        review_reason="Human pending",
        rules={"2": {"result": "APPLIES", "reason": "scope"}, "1": {"result": "NOT_APPLICABLE"}},
    )
    review = dict(
        summary=dict(
            views=1,
            telecom_views=0,
            gold_changed=1,
            classification_changed=0,
            execution_contracts=0,
            telecom_changed=0,
            statuses={"NO_CHANGE": 0},
            semantic_disputes=0,
        ),
        owner_policy={},
        rubric={},
        contracts=[],
        rows=[row],
    )
    assert render_policy_review(review, [[prepared.cases[0]]]) == render_policy_review(
        json.loads(canonical(review)), [[prepared.cases[0]]]
    )


def test_impact_reconstruction_and_source_exposure_guards(prepared):
    case = prepared.cases[0]
    row = dict(
        case_id=case.task.id,
        new_case_sha256=digest(case),
        old_case_sha256=digest(case),
        differences=[],
        exposure="DEVELOPMENT_EXPOSED",
        rules={str(i): {} for i in range(1, 12)},
    )
    review = dict(
        dataset_sha256=digest(prepared),
        rows=[row],
        contracts=[policy_for(case).model_dump(mode="json")],
        owner_policy=dict(status="OWNER_POLICY_CHANGE_APPROVED", per_case_gold_approval=False),
    )
    validate_policy_review(prepared, review)
    broken = copy.deepcopy(review)
    broken["rows"][0]["old_case_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="old_hash_not_reconstructible"):
        validate_policy_review(prepared, broken)
    broken = copy.deepcopy(review)
    broken["rows"][0]["exposure"] = "INDEPENDENT_TEST"
    with pytest.raises(ValueError, match="exposure_or_split"):
        validate_policy_review(prepared, broken)


@pytest.mark.parametrize("wrong_scenario", [False, True])
def test_existing_core_cli_imports_policy_diagnostic_without_execution(
    prepared, tmp_path, monkeypatch, wrong_scenario
):
    case = prepared.cases[0]
    policy = policy_for(case)
    plan, grade, _ = labeled_plan(case, policy, "Stop flow and confirm zero pressure.")
    for name, value in {"dataset": prepared, "policy": policy, "plan": plan, "grade": grade}.items():
        (tmp_path / (name + ".json")).write_bytes(canonical(value))
    (tmp_path / "dataset.admission.json").write_bytes(
        canonical(
            dict(custody="DEVELOPMENT_EXPOSED", dataset_filename="dataset.json", sha256=digest(prepared))
        )
    )
    output = tmp_path / ".runtime/evaluation/e3/diagnostic"
    cli = runpy.run_path(str(ROOT / "scripts/evaluation_core.py"))
    monkeypatch.setitem(cli["main"].__globals__, "ROOT", tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluation_core.py",
            "policy-diagnostic",
            "--preparation",
            str(tmp_path / "dataset.json"),
            "--policy",
            str(tmp_path / "policy.json"),
            "--plan",
            str(tmp_path / "plan.json"),
            "--review",
            str(tmp_path / "grade.json"),
            "--output",
            str(output),
        ],
    )
    if wrong_scenario:
        sc = scenario().model_copy(update={"id": "unrelated-task"})
        (tmp_path / "scenario.json").write_bytes(canonical(sc))
        (tmp_path / "trace.json").write_bytes(canonical(run_sandbox(sc)))
        monkeypatch.setattr(
            sys,
            "argv",
            sys.argv
            + [
                "--agent-scenario",
                str(tmp_path / "scenario.json"),
                "--agent-trace",
                str(tmp_path / "trace.json"),
            ],
        )
        with pytest.raises(ValueError, match="scenario_case_binding_mismatch"):
            cli["main"]()
        return
    cli["main"]()
    results = list(output.rglob("*.json"))
    assert any(json.loads(p.read_bytes()).get("formal_quality") == "NOT_MEASURED" for p in results)
