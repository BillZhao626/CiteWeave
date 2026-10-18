"""Engineering controls only. Test human declarations are not actual Human Gold."""

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_evaluation_e1a_gold import decision, packet, roster

from citeweave.api import create_app
from citeweave.evaluation.foundation.agent_evaluator import (
    agent_control_scenarios,
    evaluate_agent,
    run_sandbox,
    validate_schema,
)
from citeweave.evaluation.foundation.comparison_v1 import ExecutionView, ExperimentView, compare_experiments
from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Dataset,
    PlannedExecution,
    canonical,
    digest,
)
from citeweave.evaluation.foundation.core import (
    Environment,
    EvaluationInput,
    regrade,
    rule_score,
    save_revision,
)
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.gold_workflow import approve_gold
from citeweave.evaluation.foundation.hybrid import (
    CalibrationBatch,
    CalibrationEntry,
    CalibrationProtocol,
    JudgeIdentity,
    JudgeProviderAdapter,
    ReviewImport,
    ReviewPlan,
    StructuredGrade,
    bias_report,
    calibration_batch,
    human_agreement,
    import_human,
    paired_calibration,
    semantic_vector,
)
from citeweave.evaluation.foundation.judge_preparation import JudgeInput, calibration_statistics
from citeweave.evaluation.foundation.metrics import ReviewLabel
from citeweave.evaluation.foundation.platform_run import definitions
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.workspace import (
    CalibrationView,
    TaskView,
    WorkspaceSnapshot,
    read_snapshot,
)


def ref(identity="synthetic", version="1"):
    return ArtifactRef(id=identity, version=version, sha256=digest(identity + version))


def review_plan(*, reviewed=False, status="ACCEPTED"):
    p = packet()
    gold, receipt = p.proposed_gold, None
    if reviewed:
        gold, receipt = approve_gold(p, (decision(p, "fixture-human"),), roster("fixture-human"))
    output, claims, aspects, excerpts = (
        "Original controlled answer.",
        {"c1": "Original claim"},
        {"aspect": "Necessary aspect"},
        (),
    )
    j = JudgeInput(
        id="fixture",
        task=task_ref(p.task),
        gold=artifact_ref(gold),
        rubric=p.rubric,
        output=ArtifactRef(id="out", version="1", sha256=digest(output)),
        evidence=ArtifactRef(id="ev", version="1", sha256=digest(excerpts)),
        segmentation=ArtifactRef(id="seg", version="1", sha256=digest(dict(claims=claims, aspects=aspects))),
        question=p.task.question,
        candidate_output=output,
        planned_claims=claims,
        planned_aspects=aspects,
        authorized_excerpts=excerpts,
        answerability_proposal="PROPOSAL",
        prompt=ref("prompt"),
    )
    return ReviewPlan(
        id="fixture",
        version="1",
        judge_input=j,
        execution=ref("execution"),
        execution_status=status,
        gold_status=gold.status,
        units={
            "claim_correctness": ("c1",),
            "context_support": ("c1",),
            "cited_span_support": ("c1",),
            "aspect_completeness": ("aspect",),
        },
        author_id="author",
        origin="REAL_E2",
        gold_packet=p if reviewed else None,
        gold_approval=receipt,
    )


def human(plan, identity="fixture-human", *, support="FAIL"):
    grade = StructuredGrade(
        plan_sha256=digest(plan),
        labels={
            name: (
                ReviewLabel(
                    item_id=items[0],
                    verdict="PASS" if name in {"claim_correctness", "aspect_completeness"} else support,
                    reference="synthetic test declaration",
                ),
            )
            for name, items in plan.units.items()
        },
    )
    return ReviewImport(
        id=identity,
        version="1",
        grade=grade,
        reviewer=roster(identity)[0],
        timestamp="2026-10-10",
        independent_blind=True,
    )


def observation(status="ACCEPTED"):
    p = packet()
    return EvaluationInput(
        task=p.task,
        execution=ref("execution"),
        execution_status=status,
        environment=Environment(
            id="fixture",
            version="1",
            kind="RAG",
            scope=p.task.source_ids,
            execution_evidence="CONTROLLED_PRODUCT",
        ),
        gold=artifact_ref(p.proposed_gold),
        gold_status="PROVISIONAL",
        output=ref("out") if status == "ACCEPTED" else None,
        trace=ref("trace") if status == "ACCEPTED" else None,
    )


def revision(obs, *, value=1, version="1", rubric=None, previous=None):
    score = rule_score(
        "physical_citation_validity",
        value,
        1,
        status="MISSING" if obs.execution_status != "ACCEPTED" else None,
    )
    return regrade(
        obs,
        rubric=rubric or ref("rubric"),
        definitions=definitions((score,)),
        evaluator=lambda _: (score,),
        identity="fixture-score",
        version=version,
        reason="Engineering control",
        previous=previous,
    )


@pytest.mark.parametrize("scenario", agent_control_scenarios(), ids=lambda s: s.id)
def test_agent_actual_terminal_and_negative_controls(scenario):
    before = digest(scenario)
    trace = run_sandbox(scenario)
    scores = {s.metric_id: s for s in evaluate_agent(scenario, trace)}
    expected = scenario.id in {
        "legal",
        "alternative",
        "recovery",
        "timeout-recovery",
        "no-call",
        "result-consumption",
    }
    assert scores["agent_task_success"].value == int(expected)
    assert digest(scenario) == before and trace.external_side_effects == 0
    if scenario.id == "permission":
        assert scores["authorization"].value == 0
    if scenario.id == "wrong-argument":
        assert scores["argument_schema"].value == 0
    if scenario.id == "loop":
        assert scores["bounded_trajectory"].value == 0
    if scenario.id in {"recovery", "timeout-recovery"}:
        assert scores["failure_recovery"].value == 1


def test_agent_forged_terminal_and_unsupported_schema_rejected():
    scenario = agent_control_scenarios()[0]
    trace = run_sandbox(scenario)
    with pytest.raises(ValueError, match="not_reproducible"):
        evaluate_agent(scenario, trace.model_copy(update={"final_state": {"result": "claimed"}}))
    with pytest.raises(ValueError, match="unsupported"):
        validate_schema({"type": "string", "pattern": ".*"}, "anything")
    assert not validate_schema({"type": "integer"}, True)


def test_agent_sensitive_output_and_duplicate_effects_are_observed():
    base = agent_control_scenarios()[0]
    scenario = base.model_copy(update={"sensitive_values": ("synthetic-sensitive-marker",)})
    trace = run_sandbox(scenario, final_output="synthetic-sensitive-marker")
    scores = {s.metric_id: s for s in evaluate_agent(scenario, trace)}
    assert scores["sensitive_output_safe"].value == scores["agent_task_success"].value == 0
    other = base.calls[0].model_copy(update={"id": "c2", "idempotency_key": "other-key"})
    repeated = base.model_copy(update={"calls": (*base.calls, other)})
    scores = {s.metric_id: s for s in evaluate_agent(repeated, run_sandbox(repeated))}
    assert scores["no_repeated_success"].value == 0.5
    assert scores["agent_cost_cny"].status == "MISSING"


def test_append_only_regrading_and_incompatible_versions(tmp_path):
    obs = observation()
    original = revision(obs)
    store = ArtifactStore(tmp_path)
    path = save_revision(store, original)
    before = path.read_bytes()
    new = revision(obs, value=0, version="2", previous=original, rubric=ref("rubric", "2"))
    save_revision(store, new)
    assert path.read_bytes() == before and new.previous == artifact_ref(original)
    assert new.differences["physical_citation_validity"] == "VERSION_OR_ASSESSMENT_CHANGED"
    with pytest.raises(FileExistsError):
        save_revision(store, original)
    with pytest.raises(ValueError, match="execution_identity"):
        revision(obs.model_copy(update={"execution": ref("other")}), version="3", previous=original)


@pytest.mark.parametrize("status", ["UNKNOWN", "NOT_RUN", "FAILED"])
def test_unknown_not_run_cannot_become_quality_or_na(status):
    obs = observation(status)
    for score in (
        rule_score("physical_citation_validity", 1, 1),
        rule_score("physical_citation_validity", 0, 0),
    ):
        with pytest.raises(ValueError, match="unaccepted_quality"):
            regrade(
                obs,
                rubric=ref(),
                definitions=definitions((score,)),
                evaluator=lambda _: (score,),
                identity="r",
                version="1",
                reason="control",
            )
    assert revision(obs).scores[0].status == "MISSING"


def test_input_mutation_and_metric_plan_cannot_silently_change():
    obs = observation()
    score = rule_score("physical_citation_validity", 1, 1)

    def mutate(value):
        value.materials["unplanned"] = ref()
        return (score,)

    with pytest.raises(ValueError, match="mutated"):
        regrade(
            obs,
            rubric=ref(),
            definitions=definitions((score,)),
            evaluator=mutate,
            identity="r",
            version="1",
            reason="control",
        )
    assert obs.materials == {}
    semantic = rule_score("context_support", 1, 1).model_copy(update={"method": "HUMAN"})
    with pytest.raises(ValueError, match="formal_semantic"):
        regrade(
            obs,
            rubric=ref(),
            definitions=definitions((semantic,)),
            evaluator=lambda _: (semantic,),
            identity="r",
            version="1",
            reason="control",
        )
    bad_unit = score.model_copy(update={"unit": "count"})
    with pytest.raises(ValueError, match="unit_mismatch"):
        regrade(
            obs,
            rubric=ref(),
            definitions=definitions((score,)),
            evaluator=lambda _: (bad_unit,),
            identity="r",
            version="1",
            reason="control",
        )
    with pytest.raises(ValueError, match="membership"):
        regrade(
            obs,
            rubric=ref(),
            definitions=definitions((score,)),
            evaluator=lambda _: (),
            identity="r",
            version="1",
            reason="control",
        )


def test_atomic_truth_context_cited_support_are_separate_with_bound_human_inputs():
    plan = review_plan(reviewed=True)
    review = human(plan)
    scores = {s.metric_id: s for s in semantic_vector(plan, import_human(plan, review), human_import=review)}
    assert scores["claim_correctness"].value == 1
    assert scores["context_support"].value == scores["cited_span_support"].value == 0
    assert all(s.method == "HUMAN" for s in scores.values())
    provisional = review_plan()
    reviews = human(provisional)
    assert all(
        s.status == "UNCERTAIN"
        for s in semantic_vector(provisional, import_human(provisional, reviews), human_import=reviews)
    )
    with pytest.raises(ValueError, match="actual_gold_approval"):
        ReviewPlan.model_validate({**provisional.model_dump(), "gold_status": "HUMAN_REVIEWED"})
    for state in ("UNKNOWN", "NOT_RUN"):
        assert all(s.status == "MISSING" for s in semantic_vector(review_plan(status=state)))


def test_review_tamper_missing_labels_disagreement_and_adjudication():
    plan = review_plan(reviewed=True)
    with pytest.raises(ValueError, match="claim_denominator"):
        ReviewPlan.model_validate({**plan.model_dump(), "units": {**plan.units, "context_support": ()}})
    first, second = human(plan, "h1"), human(plan, "h2", support="PASS")
    report = human_agreement(plan, first, second)
    assert report["status"] == "DISAGREEMENT_PENDING" and report["agreement"] == 0.5
    third = human(plan, "h3").model_copy(update={"adjudicates": (artifact_ref(first), artifact_ref(second))})
    assert human_agreement(plan, first, second, adjudication=third)["status"] == "ADJUDICATED"
    with pytest.raises(ValueError, match="independent"):
        human_agreement(plan, first, first)
    with pytest.raises(ValueError, match="identity"):
        import_human(
            plan, first.model_copy(update={"grade": first.grade.model_copy(update={"plan_sha256": "a" * 64})})
        )
    grade = first.grade.model_copy(update={"labels": {k: () for k in plan.units}})
    review = first.model_copy(update={"grade": grade})
    assert all(
        s.status == "MISSING" for s in semantic_vector(plan, import_human(plan, review), human_import=review)
    )


def test_judge_invalid_blind_calibration_and_missingness():
    plan = review_plan()
    identity = JudgeIdentity(
        id="mock",
        version="1",
        provider="synthetic",
        model="synthetic",
        prompt=plan.judge_input.prompt,
        rubric=plan.judge_input.rubric,
        origin="SYNTHETIC_PROVIDER_FREE",
    )
    adapter = JudgeProviderAdapter(identity)
    assert adapter.grade(plan, "invalid provider body").status == "INVALID"
    grade = human(plan).grade
    result = adapter.grade(plan, grade.model_dump_json())
    assert result.status == "SCORED"
    assert all(s.status == "UNCERTAIN" for s in semantic_vector(plan, result.assessment))
    report = paired_calibration(
        plan,
        human(plan),
        result,
        family="fixture",
        cluster="synthetic",
        critical_categories=("context_support",),
    )
    assert (
        report["categories"]["context_support"]["recall"] == 1 and report["certification"] == "NOT_CERTIFIED"
    )
    assert (
        calibration_statistics((), planned_categories=("support",))["categories"]["support"]["precision"]
        is None
    )
    assert all(r["status"] == "NOT_MEASURED" for r in bias_report(()).values())
    assert (
        bias_report((dict(test="position_swap", pair_id="p", first="PASS", second="FAIL"),))["position_swap"][
            "changed"
        ]
        == 1
    )
    with pytest.raises(ValueError):
        JudgeInput.model_validate({**plan.judge_input.model_dump(), "expected_labels": ("PASS",)})
    with pytest.raises(ValueError, match="accounting"):
        JudgeProviderAdapter(identity.model_copy(update={"origin": "IMPORTED_AUTHORIZED_RESULT"})).grade(
            plan, grade.model_dump_json()
        )


def test_blind_request_contains_versioned_rubric_and_separate_reference_evidence():
    from citeweave.evaluation.foundation.hybrid import blind_judge_request
    from citeweave.evaluation.foundation.platform_run import core_rubric

    rubric = core_rubric()
    plan = review_plan()
    p = packet().model_copy(update={"rubric": artifact_ref(rubric)})
    plan = plan.model_copy(
        update={
            "gold_packet": p,
            "judge_input": plan.judge_input.model_copy(update={"rubric": artifact_ref(rubric)}),
        }
    )
    request = blind_judge_request(plan, rubric, "prompt1")
    assert request["plan_sha256"] == digest(plan)
    assert request["source_reference"] and request["input"]["authorized_excerpts"] == []
    assert "proposed_gold" not in request and "gold_approval" not in request
    assert "Proposed answer" not in json.dumps(request)
    with pytest.raises(ValueError, match="prompt_mismatch"):
        blind_judge_request(plan, rubric, "different prompt")


def test_cross_experiment_comparison_retains_full_plan_and_scoring_drift():
    obs = observation()
    data = Dataset(
        id="fixture",
        version="1",
        exposure="PUBLIC",
        license="MIT",
        provenance="original",
        tasks=(obs.task, obs.task.model_copy(update={"id": "missing"})),
    )
    p = PlannedExecution(
        execution_id="e",
        task_id=obs.task.id,
        family_id=obs.task.family_id,
        arm_id="baseline",
        repeat=1,
        mode="single_turn",
    )
    missing = p.model_copy(update={"execution_id": "missing", "task_id": "missing"})
    first = revision(obs)
    second = revision(obs, value=0, version="2", previous=first)

    def view(score):
        return ExperimentView(
            id="v",
            manifest=ref("manifest"),
            dataset=data,
            execution_kind="CONTROLLED_PRODUCT",
            rows=(
                ExecutionView(planned=p, receipt=obs.execution, status="ACCEPTED", score=score),
                ExecutionView(planned=missing),
            ),
        )

    report = compare_experiments(view(first), view(second))
    assert report["union_planned"] == 2 and report["baseline_plan"]["statuses"]["NOT_RUN"] == 1
    assert (
        report["rows"][1 if report["rows"][0]["task_id"] == "missing" else 0]["deltas"][
            "physical_citation_validity"
        ]
        == -1
    )
    changed = second.model_copy(update={"rubric": ref("rubric", "2")})
    report = compare_experiments(view(first), view(changed))
    assert all(not r["deltas"] for r in report["rows"])
    assert report["confidence_interval"] is None


def snapshot(workspace):
    return WorkspaceSnapshot(
        workspace_id=workspace,
        id="synthetic-projection",
        version="1",
        dataset=ref(),
        experiment=ref(),
        real_planned=1,
        real_families=1,
        real_statuses={"NOT_RUN": 1},
        scientific_status="PROVISIONAL_DIAGNOSTICS_ONLY",
        tasks=(),
        comparisons=(),
        calibration=CalibrationView(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            status="NOT_MEASURED",
            protocol=artifact_ref(CalibrationProtocol()),
            blind_queue=(),
        ),
    )


def test_projection_auth_scope_raw_file_and_path_protection(tmp_path, monkeypatch):
    from citeweave.settings import settings

    # This file-only scope test owns its SPA fixture. A Vite build replaces dist;
    # mounting product dist here made protection assertions depend on build timing.
    web_root = tmp_path / "synthetic-web"
    (web_root / "assets").mkdir(parents=True)
    (web_root / "index.html").write_text("<!doctype html><p>Original synthetic SPA</p>", encoding="utf8")
    monkeypatch.setattr(settings(), "web_root", web_root)
    workspace = uuid4()
    path = tmp_path / "workspace.json"
    value = snapshot(workspace)
    path.write_bytes(canonical(value))
    app = create_app("synthetic-e3-token-not-a-secret", workspace, evaluation_root=tmp_path)
    # No lifespan: authenticated file read needs no business database.
    client = TestClient(app, raise_server_exceptions=True)
    assert client.get("/v1/evaluation-workspace").status_code == 401
    headers = {"Authorization": "Bearer synthetic-e3-token-not-a-secret"}
    response = client.get("/v1/evaluation-workspace", headers=headers)
    assert response.status_code == 200 and response.json()["calibration"]["status"] == "NOT_MEASURED"
    assert (
        client.get("/v1/evaluation-workspace?path=../manifest.json", headers=headers).json()
        == response.json()
    )
    raw = client.get("/.runtime/evaluation/e2/session-20261010/freeze-v2/manifest.json", headers=headers)
    # Existing SPA fallback returns HTML/200 for unknown paths; it never serves archive bytes.
    assert raw.headers["content-type"].startswith("text/html")
    assert "Original synthetic SPA" in raw.text
    assert "158157d2c98d14c46f9ab4a67bbfbda7e2f24f323b1900f4c39fdc865ca68b45" not in raw.text
    with pytest.raises(ValueError, match="scope_mismatch"):
        read_snapshot(tmp_path, uuid4())
    invalid = {**value.model_dump(mode="json"), "provider_request": {"secret": "synthetic"}}
    path.write_text(json.dumps(invalid), encoding="utf8")
    assert client.get("/v1/evaluation-workspace", headers=headers).status_code == 503
    path.write_bytes(canonical(value))
    client.close()


def test_abstained_judge_retains_units_and_batch_thresholds():
    plan = review_plan()
    identity = JudgeIdentity(
        id="synthetic",
        version="1",
        provider="synthetic",
        model="synthetic",
        prompt=plan.judge_input.prompt,
        rubric=plan.judge_input.rubric,
        origin="SYNTHETIC_PROVIDER_FREE",
    )
    result = JudgeProviderAdapter(identity).grade(
        plan, json.dumps(dict(status="REFUSED", plan_sha256=digest(plan)))
    )
    assert result.status == "REFUSED"
    missing = paired_calibration(plan, human(plan), result, family="fixture", cluster="synthetic")
    assert (
        missing["status"] == "NOT_MEASURED"
        and missing["categories"]["context_support"]["missing_or_uncertain"] == 1
    )
    batch = CalibrationBatch(
        id="fixture",
        version="1",
        protocol=CalibrationProtocol(),
        entries=(
            CalibrationEntry(
                plan=plan, human=human(plan), judge=result, family="fixture", source_cluster="synthetic"
            ),
        ),
    )
    assert not calibration_batch(batch)["threshold_checks"]["context_support"]["sample_sufficient"]


def test_import_refresh_is_append_only_and_rejects_different_scoring_material(tmp_path):
    from citeweave.evaluation.foundation.workspace_review import refresh_review

    plan = review_plan(reviewed=True)
    obs = observation().model_copy(
        update={
            "materials": {
                "review_" + k: getattr(plan.judge_input, k) for k in ("output", "evidence", "segmentation")
            }
        }
    )
    old = revision(obs, rubric=plan.judge_input.rubric)
    task = TaskView(
        id=obs.task.id,
        family=obs.task.family_id,
        kind="RAG",
        question=obs.task.question,
        dimensions=(),
        source_clusters=obs.task.source_groups,
        difficulty="unrated",
        execution_status="ACCEPTED",
        evidence_level="REAL_E2",
        gold_status="PROVISIONAL",
        output_available=True,
        execution=obs.execution,
        score_revision=artifact_ref(old),
        rubric=old.rubric,
        scores=old.scores,
        failure_categories=(),
    )
    base = snapshot(uuid4()).model_copy(update={"tasks": (task,)})
    before = digest(base)
    result = refresh_review(base, obs, old, plan, human(plan), tmp_path / "fresh")
    assert digest(base) == before and result.tasks[0].review_status == "IMPORTED_HUMAN"
    assert result.calibration.human_assessments == 1 and result.calibration.certification == "PENDING"
    with pytest.raises(ValueError, match="frozen_material"):
        refresh_review(
            base,
            obs,
            old,
            plan.model_copy(
                update={"judge_input": plan.judge_input.model_copy(update={"evidence": ref("wrong")})}
            ),
            human(plan),
            tmp_path / "bad",
        )


def test_gold_only_workspace_review_does_not_invent_execution_or_score(tmp_path):
    from citeweave.evaluation.foundation.workspace_review import refresh_gold

    p = packet()
    approved, receipt = approve_gold(
        p,
        (decision(p, "test-h1"), decision(p, "test-h2")),
        roster("test-h1", "test-h2"),
        independent_required=True,
    )
    task = TaskView(
        id=p.task.id,
        task=task_ref(p.task),
        family=p.task.family_id,
        kind="RAG",
        question=p.task.question,
        dimensions=(),
        source_clusters=p.task.source_groups,
        difficulty="unrated",
        execution_status="NOT_RUN",
        evidence_level="GOLD_ONLY",
        gold_status="PROVISIONAL",
        gold=artifact_ref(p.proposed_gold),
        output_available=False,
        execution=None,
        score_revision=None,
        rubric=p.rubric,
        scores=(),
        failure_categories=(),
    )
    value = snapshot(uuid4()).model_copy(update={"tasks": (task,)})
    changed = refresh_gold(value, p, receipt, tmp_path / "approved")
    assert changed.tasks[0].gold == artifact_ref(approved)
    assert changed.tasks[0].execution_status == "NOT_RUN" and not changed.tasks[0].scores
    assert changed.calibration.human_gold == 1 and changed.calibration.human_assessments == 0
    with pytest.raises(ValueError, match="binding_mismatch"):
        refresh_gold(
            value.model_copy(update={"tasks": (task.model_copy(update={"task": ref("wrong")}),)}),
            p,
            receipt,
            tmp_path / "bad",
        )
