"""Synthetic final-cohort admission boundaries; no live grant, database or Provider."""

from pathlib import Path

import pytest
from test_release_quality_authority import grant, isolate_unknowns, unknown_budget

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
from citeweave.evaluation.foundation.release_authority import ReleaseQualityBudget
from citeweave.evaluation.foundation.release_validation import FinalCohortTask, FinalValidationCohort


def test_full33_requires_explicit_cohort_lane_before_resources_or_admission(monkeypatch, tmp_path):
    import importlib
    import sys

    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    runner = importlib.import_module("release_quality_run")
    monkeypatch.setattr(runner, "RUN", tmp_path / "unused")
    monkeypatch.setattr(
        sys, "argv", ["release_quality_run.py", "--phase", "no-admission", "--generation", "full33"]
    )
    with pytest.raises(ValueError, match="full33_requires_explicit_final_validation"):
        runner.main()
    assert not list(tmp_path.iterdir())


def test_original_pto_task_is_targetable_without_changing_default_subset_or_admitting_work(
    monkeypatch, tmp_path
):
    import importlib
    import sys

    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    runner = importlib.import_module("release_quality_run")
    monkeypatch.setattr(runner, "RUN", tmp_path / "unused")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "release_quality_run.py",
            "--phase",
            "local-guard",
            "--generation",
            "targeted",
            "--case",
            "cw-primary-quic-pto-calculation",
        ],
    )
    # The exact original task reaches ownership validation, rather than failing
    # argparse. Nothing reaches resource, Provider or logical-budget admission.
    with pytest.raises(ValueError, match="explicit_release_quality_root_required"):
        runner.main()
    assert "cw-primary-quic-pto-calculation" not in runner.TARGETS
    assert not list(tmp_path.iterdir())


def cohort(name="final01", candidate="a" * 64):
    counts = dict(
        SINGLE_TURN_RETRIEVAL=24, MULTI_TURN_RETRIEVAL=4, AGENT_TOOL_TASK=4, SOURCE_VERSION_GOVERNANCE=1
    )
    tasks = tuple(
        FinalCohortTask(task_id=name + ":" + kind + str(i), execution_class=kind)
        for kind, n in counts.items()
        for i in range(n)
    )
    return FinalValidationCohort(
        cohort_id=name, candidate_sha256=candidate, execution_manifest_sha256="b" * 64, tasks=tasks
    )


def values(call, task):
    return dict(call_id=call, task_id=task, request_sha256="c" * 64, input_tokens=100, output_tokens=100)


def test_only_whole_exact_classified_cohort_is_eligible():
    from pydantic import ValidationError

    c = cohort()
    for changed in [
        dict(tasks=c.tasks[:-1]),
        dict(tasks=c.tasks[:-1] + c.tasks[:1]),
        dict(fresh_interpretation=False),
    ]:
        with pytest.raises(ValidationError):
            FinalValidationCohort.model_validate(dict(c.model_dump(mode="json"), **changed))


def test_final_agent_does_not_reset_or_expand_exhausted_pilot(tmp_path):
    authority = grant(tmp_path)
    budget = ReleaseQualityBudget(tmp_path, authority)
    for i in range(48):
        task = "pilot:" + str(i // 8)
        if i % 8 == 0:
            budget.admit_task(task, manifest_sha256="d" * 64)
        budget.reserve(**values("pilot" + str(i), task), pilot=True)
        budget.transition("pilot" + str(i), "KNOWN_NOT_SENT")
    budget.admit_task("pilot:extra", manifest_sha256="d" * 64)
    with pytest.raises(BudgetBlocked, match="budget_exhausted"):
        budget.reserve(**values("over-pilot", "pilot:extra"), pilot=True)
    c = cohort()
    budget.register_final_cohort(c)
    task = next(t.task_id for t in c.tasks if t.execution_class == "AGENT_TOOL_TASK")
    budget.admit_task(task, manifest_sha256=c.execution_manifest_sha256)
    row = budget.reserve_final_agent(cohort_id=c.cohort_id, **values("final-agent", task))
    assert row["pilot"] is False
    budget.transition("final-agent", "KNOWN_NOT_SENT")
    restored = ReleaseQualityBudget(tmp_path, authority)
    assert restored.summary()["rag_calls"] == 49
    assert len([r for r in restored.evidence() if r["kind"] == "RESERVED" and r["pilot"]]) == 48
    assert set(restored.summary()["states"].values()) == {"KNOWN_NOT_SENT"}
    with pytest.raises(BudgetBlocked, match="already_admitted"):
        restored.register_final_cohort(c)


def test_wrong_class_manifest_and_unknown_cohort_are_rejected(tmp_path):
    budget = ReleaseQualityBudget(tmp_path, grant(tmp_path))
    c = cohort()
    budget.register_final_cohort(c)
    rag = next(t.task_id for t in c.tasks if t.execution_class == "SINGLE_TURN_RETRIEVAL")
    budget.admit_task(rag, manifest_sha256=c.execution_manifest_sha256)
    with pytest.raises(BudgetBlocked, match="task_scope"):
        budget.reserve_final_agent(cohort_id=c.cohort_id, **values("rag-bypass", rag))
    agent = next(t.task_id for t in c.tasks if t.execution_class == "AGENT_TOOL_TASK")
    budget.admit_task(agent, manifest_sha256="e" * 64)
    with pytest.raises(BudgetBlocked, match="manifest_not_admitted"):
        budget.reserve_final_agent(cohort_id=c.cohort_id, **values("wrong-manifest", agent))
    with pytest.raises(BudgetBlocked, match="cohort_not_admitted"):
        budget.reserve_final_agent(cohort_id="invented", **values("wrong-cohort", agent))
    assert budget.summary()["reserved_calls"] == 0


def test_final_lane_retains_eight_requests_and_unknown_stop(tmp_path):
    budget = ReleaseQualityBudget(tmp_path, grant(tmp_path))
    c = cohort()
    budget.register_final_cohort(c)
    task = next(t.task_id for t in c.tasks if t.execution_class == "AGENT_TOOL_TASK")
    budget.admit_task(task, manifest_sha256=c.execution_manifest_sha256)
    for i in range(8):
        budget.reserve_final_agent(cohort_id=c.cohort_id, **values(str(i), task))
        budget.transition(str(i), "KNOWN_NOT_SENT")
    with pytest.raises(BudgetBlocked, match="per_task_limit"):
        budget.reserve_final_agent(cohort_id=c.cohort_id, **values("ninth", task))
    other = next(t.task_id for t in c.tasks if t.execution_class == "AGENT_TOOL_TASK" and t.task_id != task)
    budget.admit_task(other, manifest_sha256=c.execution_manifest_sha256)
    budget.reserve_final_agent(cohort_id=c.cohort_id, **values("unknown", other))
    budget.transition("unknown", "DISPATCHED")
    budget.transition("unknown", "UNKNOWN")
    with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
        budget.reserve_final_agent(cohort_id=c.cohort_id, **values("after-unknown", other))


def test_two_runs_per_identical_candidate_not_a_new_grant(tmp_path):
    budget = ReleaseQualityBudget(tmp_path, grant(tmp_path))
    budget.register_final_cohort(cohort("final01"))
    budget.register_final_cohort(cohort("final02"))
    with pytest.raises(BudgetBlocked, match="two_runs"):
        budget.register_final_cohort(cohort("final03"))
    assert budget.summary()["reserved_calls"] == 0


@pytest.mark.parametrize("authorized", [False, True])
@pytest.mark.parametrize("state", ["RESERVED", "DISPATCHED", "UNKNOWN"])
def test_final_cohort_uses_the_authorized_unresolved_guard(tmp_path, authorized, state):
    budget = ReleaseQualityBudget(tmp_path, grant(tmp_path))
    budget.admit_task("old:task", manifest_sha256="d" * 64)
    budget.reserve(**values("old", "old:task"), pilot=False)
    if state != "RESERVED":
        budget.transition("old", "DISPATCHED")
    if state == "UNKNOWN":
        budget.transition("old", "UNKNOWN")
    if authorized:
        isolate_unknowns(budget)
    before = budget.path.read_bytes()
    occupied = budget.summary()
    if authorized and state == "UNKNOWN":
        c = cohort()
        budget.register_final_cohort(c)
        assert budget.path.read_bytes().startswith(before)
        with pytest.raises(BudgetBlocked, match="already_admitted"):
            budget.register_final_cohort(c)
    else:
        with pytest.raises(BudgetBlocked, match="outcome_unresolved"):
            budget.register_final_cohort(cohort())
        assert budget.path.read_bytes() == before
    assert budget.summary() == occupied


@pytest.mark.parametrize("boundary", ["expiry", "logical_limit"])
def test_final_cohort_isolation_keeps_expiry_and_logical_limits(tmp_path, monkeypatch, boundary):
    budget = unknown_budget(tmp_path, logical_tasks=33)
    isolate_unknowns(budget)
    if boundary == "expiry":
        from citeweave.evaluation.foundation import release_validation

        class ExpiredClock:
            @staticmethod
            def now(_timezone):
                return budget.grant.expires_at

        monkeypatch.setattr(release_validation, "datetime", ExpiredClock)
    before = budget.path.read_bytes()
    with pytest.raises(BudgetBlocked, match="expired" if boundary == "expiry" else "logical_limit"):
        budget.register_final_cohort(cohort())
    assert budget.path.read_bytes() == before
    assert budget.summary()["states"] == {"old": "UNKNOWN"}


def test_candidate_identity_ignores_only_execution_provenance():
    from copy import deepcopy

    from citeweave.evaluation.foundation.contracts import digest
    from citeweave.evaluation.foundation.release_validation import final_candidate_identity

    fields = (
        "head",
        "dataset_bytes_sha256",
        "dataset_canonical_sha256",
        "rubric_sha256",
        "inputs_bytes_sha256",
        "models",
        "source_files",
        "defaults",
        "agent",
        "tokenizer",
        "input_accounting",
        "served_model_alias",
        "bindings",
        "quality_protocol_sha256",
        "per_logical_generation_requests",
        "conversation",
        "execution_limits",
    )
    frozen = {k: "original-" + k for k in fields}
    frozen.update(
        primary_arm="final01",
        arm_configuration={"final01": dict(pool=60)},
        planned=[
            dict(
                arm="final01",
                case_id="original",
                model_input=dict(
                    question="Original instruction", history=[], scope_source_ids=["original-source"]
                ),
            )
        ],
        actual_owned_database="first-owned-db",
        remaining_reserved_cny="100",
    )
    identity = digest(final_candidate_identity(frozen))
    next_cohort = deepcopy(frozen)
    next_cohort.update(
        primary_arm="final02",
        arm_configuration={"final02": dict(pool=60)},
        actual_owned_database="second-owned-db",
        remaining_reserved_cny="90",
    )
    next_cohort["planned"][0]["arm"] = "final02"
    assert digest(final_candidate_identity(next_cohort)) == identity
    for changed in ["source_files", "models", "defaults", "served_model_alias", "execution_limits"]:
        different = deepcopy(frozen)
        different[changed] = "changed"
        assert digest(final_candidate_identity(different)) != identity
    different = deepcopy(frozen)
    different["planned"][0]["model_input"]["question"] = "changed question"
    assert digest(final_candidate_identity(different)) != identity


def test_current_judge_selection_keeps_loops_and_never_fills_missing_outputs():
    from citeweave.evaluation.foundation.release_validation import select_final_judge_rows

    c = cohort()
    planned = [dict(case_id=t.task_id.split(":", 1)[1], execution_class=t.execution_class) for t in c.tasks]
    planned[0]["case_id"] = "cw-primary-quic-reset-directions"
    rows = [
        dict(case_id=p["case_id"], accepted=True, status="ACCEPTED", actual_answer="original actual output")
        for p in planned
    ]
    manifest = dict(planned=planned, validation_lane=dict(kind="FINAL_VALIDATION"))
    selected = select_final_judge_rows(rows, manifest, 30)
    classes = {p["case_id"]: p["execution_class"] for p in planned}
    assert len(selected) == 30
    assert sum(classes[r["case_id"]] == "AGENT_TOOL_TASK" for r in selected) == 4
    assert sum(classes[r["case_id"]] == "MULTI_TURN_RETRIEVAL" for r in selected) == 4
    assert all(
        classes[r["case_id"]] != "SOURCE_VERSION_GOVERNANCE"
        and not r["case_id"].endswith("quic-reset-directions")
        for r in selected
    )
    rows[1].update(accepted=False, status="UNKNOWN")
    rows[2].update(accepted=False, status="FAILED")
    with pytest.raises(ValueError, match="insufficient_actual_outputs"):
        select_final_judge_rows(rows, manifest, 30)
    with pytest.raises(ValueError, match="protocol_required"):
        select_final_judge_rows(rows, dict(planned=planned), 30)


def test_old_or_generic_agent_budget_cannot_request_final_lane():
    from types import SimpleNamespace

    from citeweave.agent_service import AgentService

    with pytest.raises(ValueError, match="final_agent_release_authority_required"):
        AgentService(
            retriever=object(),
            budget=SimpleNamespace(grant=object()),
            source_identity={},
            provider=object(),
            final_validation_cohort="not-authorized",
        )
