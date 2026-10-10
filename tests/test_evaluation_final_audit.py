"""Independent E3-Final adversarial controls; synthetic, never Human certification."""

import pytest
from test_evaluation_core_v1 import observation, ref, revision

from citeweave.evaluation.foundation.agent_evaluator import (
    agent_control_scenarios,
    evaluate_agent,
    run_sandbox,
)
from citeweave.evaluation.foundation.comparison_v1 import ExecutionView, ExperimentView, compare_experiments
from citeweave.evaluation.foundation.contracts import Dataset, PlannedExecution
from citeweave.evaluation.foundation.core import regrade, rule_score
from citeweave.evaluation.foundation.platform_run import definitions


def view():
    obs = observation()
    task = obs.task
    return ExperimentView(
        id="audit-view",
        manifest=ref("manifest"),
        execution_kind="CONTROLLED_PRODUCT",
        dataset=Dataset(
            id="audit",
            version="1",
            exposure="PUBLIC",
            license="MIT",
            provenance="original synthetic audit",
            tasks=(task,),
        ),
        rows=(
            ExecutionView(
                planned=PlannedExecution(
                    execution_id="e",
                    task_id=task.id,
                    family_id=task.family_id,
                    arm_id="a",
                    repeat=1,
                    mode="single_turn",
                ),
                receipt=obs.execution,
                status="ACCEPTED",
                score=revision(obs),
            ),
        ),
    )


def test_invalid_comparison_status_rejected():
    with pytest.raises(ValueError):
        ExecutionView.model_validate({**view().rows[0].model_dump(), "status": "PASS", "score": None})


@pytest.mark.parametrize("field", ["elapsed_ms", "estimated_cny"])
def test_negative_runtime_observations_rejected(field):
    with pytest.raises(ValueError):
        ExecutionView.model_validate({**view().rows[0].model_dump(), field: -1})


def test_approved_gold_has_distinct_version():
    from test_evaluation_core_v1 import packet
    from test_evaluation_e1a_gold import decision, roster

    from citeweave.evaluation.foundation.gold_workflow import approve_gold

    p = packet()
    approved, _ = approve_gold(p, (decision(p, "audit-human"),), roster("audit-human"))
    assert approved.version != p.proposed_gold.version


@pytest.mark.parametrize(
    "dsn",
    [
        None,
        "postgresql://localhost/citeweave",
        "postgresql://localhost/cw_conversation_test_" + "a" * 32,
        "postgresql://remote/postgres",
        "postgresql://localhost/postgres?host=remote",
    ],
)
def test_admin_configuration_fails_before_connect(monkeypatch, dsn):
    from citeweave.evaluation.foundation import database_safety as safety

    monkeypatch.delenv("CW_TEST_POSTGRES_ADMIN_URL", raising=False)
    monkeypatch.setattr(safety, "create_engine", lambda *a, **k: pytest.fail("must not connect"))
    with pytest.raises(ValueError):
        with safety.owned_database(dsn):
            pytest.fail("must not enter")


def test_evaluation_lifespan_rejects_missing_ownership_before_migration(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from citeweave.api import create_app

    monkeypatch.setattr("citeweave.api.migrate", lambda: pytest.fail("must not migrate"))
    with pytest.raises(RuntimeError, match="ownership_required"):
        with TestClient(create_app("audit-synthetic-token-not-a-secret", evaluation_root=tmp_path)):
            pytest.fail("must not start")


def test_dataset_task_cannot_disappear_from_plan():
    v = view()
    data = v.dataset.model_copy(
        update={"tasks": (*v.dataset.tasks, v.dataset.tasks[0].model_copy(update={"id": "omitted"}))}
    )
    with pytest.raises(ValueError, match="plan"):
        ExperimentView.model_validate({**v.model_dump(), "dataset": data})


def test_same_execution_revisions_are_identified_as_regrading():
    v = view()
    report = compare_experiments(v, v)
    assert report["rows"][0]["pair_kind"] == "SAME_EXECUTION_REGRADING"
    assert report["independent_execution_pairs"] == 0


def test_receipt_cannot_count_as_two_repeat_executions():
    v = view()
    row = v.rows[0]
    duplicate = row.model_copy(
        update={"planned": row.planned.model_copy(update={"execution_id": "e2", "repeat": 2})}
    )
    with pytest.raises(ValueError, match="reused_execution"):
        ExperimentView.model_validate({**v.model_dump(), "rows": (row, duplicate)})


def test_nonblind_human_declaration_rejected():
    from test_evaluation_core_v1 import human, review_plan

    from citeweave.evaluation.foundation.hybrid import import_human

    plan = review_plan(reviewed=True)
    review = human(plan).model_copy(update={"independent_blind": False})
    with pytest.raises(ValueError, match="independent_blind"):
        import_human(plan, review)


def test_approved_status_and_hashes_alone_cannot_forge_semantic_score():
    obs = observation().model_copy(
        update={
            "gold_status": "HUMAN_REVIEWED",
            "materials": {"review_plan": ref("plan"), "human_review": ref("human")},
        }
    )
    score = rule_score(
        "context_support", 1, 1, refs=tuple(r.sha256 for r in obs.materials.values())
    ).model_copy(update={"method": "HUMAN"})
    with pytest.raises(ValueError, match="replayable_review"):
        regrade(
            obs,
            rubric=ref("rubric"),
            definitions=definitions((score,)),
            evaluator=lambda _: (score,),
            identity="forged",
            version="1",
            reason="audit",
        )


def test_metric_bytes_cannot_change_under_same_version():
    obs = observation()
    old = revision(obs)
    score = rule_score("physical_citation_validity", 1, 1)
    metrics = definitions((score,))
    changed = metrics[0].model_copy(update={"denominator": "changed denominator"})
    with pytest.raises(ValueError, match="version"):
        regrade(
            obs,
            rubric=old.rubric,
            definitions=(changed,),
            evaluator=lambda _: (score,),
            identity="audit-score",
            version="2",
            reason="audit",
            previous=old,
        )


def test_semantic_score_is_recomputed_from_bound_labels():
    from test_evaluation_core_v1 import human, review_plan

    from citeweave.evaluation.foundation.e2_scoring import artifact_ref
    from citeweave.evaluation.foundation.hybrid import import_human, semantic_vector

    plan = review_plan(reviewed=True)
    review = human(plan)
    obs = observation().model_copy(
        update={
            "gold": plan.judge_input.gold,
            "gold_status": plan.gold_status,
            "materials": {
                "review_plan": artifact_ref(plan),
                "human_review": artifact_ref(review),
                **{
                    "review_" + k: getattr(plan.judge_input, k)
                    for k in ("output", "evidence", "segmentation")
                },
            },
        }
    )
    score = next(
        s
        for s in semantic_vector(plan, import_human(plan, review), human_import=review)
        if s.metric_id == "context_support"
    )

    def grade(s):
        return regrade(
            obs,
            rubric=plan.judge_input.rubric,
            definitions=definitions((s,)),
            evaluator=lambda _: (s,),
            identity="audit-semantic",
            version="1",
            reason="synthetic audit",
            review_plan=plan,
            human_review=review,
        )

    assert grade(score).scores[0].value == 0
    with pytest.raises(ValueError, match="not_reproducible"):
        grade(score.model_copy(update={"numerator": 1, "value": 1}))


def test_recovery_requires_same_arguments_not_only_same_key():
    base = agent_control_scenarios()[0]
    first = base.calls[0].model_copy(update={"arguments": {"key": "result", "value": "wrong"}})
    second = base.calls[0].model_copy(update={"id": "c2"})
    scenario = base.model_copy(update={"calls": (first, second), "fail_once": ("write",)})
    scores = {s.metric_id: s for s in evaluate_agent(scenario, run_sandbox(scenario))}
    assert scores["failure_recovery"].value == 0
    assert scores["agent_task_success"].value == 0
