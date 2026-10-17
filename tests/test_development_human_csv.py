"""Synthetic CSV import checks; no real Human decisions are generated."""

import runpy
import sys
from pathlib import Path

import pytest
from test_development_human import fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
cli = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/import_development_human.py"))
csv_submission, validate_csv = cli["csv_submission"], cli["validate_csv"]


def test_cohort_metrics_preserve_failed_denominators_and_separate_governance_and_runs():
    def record(position, execution, kind="RAG"):
        return dict(
            position_id=position,
            execution_name=execution,
            task_kind="SEMANTIC",
            required_aspects=[{}, {}],
            planned=dict(execution_class=kind),
            actual=dict(accepted=position != "failed"),
        )

    records = {
        p: r
        for p, r in [
            ("good", record("good", "first")),
            ("failed", record("failed", "first")),
            ("gov", record("gov", "first", "SOURCE_VERSION_GOVERNANCE")),
            ("other", record("other", "second")),
        ]
    }
    observed = dict(
        task_pass=True,
        aspect_pass=2,
        critical_support_denominator=1,
        critical_support_pass=1,
        critical_support_missing=0,
        claim_roles_incomplete=False,
        severe_errors=0,
    )
    metrics = cli["cohort_metrics"](records, {"good": observed})
    assert metrics["first"]["main_task_denominator"] == 2
    assert metrics["first"]["aspect_denominator"] == 4
    assert metrics["first"]["task_success_rate"] is None
    assert metrics["first"]["governance_positions"] == ["gov"]
    assert metrics["second"]["submitted_main"] == 0
    assert metrics["first"]["fixed33_scope"] is False


def rows_and_form():
    plan, submission, _ = fixture()
    form = submission.model_dump(mode="json")
    rows = []

    def add(kind, item, status):
        rows.append(
            dict(
                receipt_sha256="a" * 64,
                position_id=plan.id,
                item_kind=kind,
                item_id=item,
                ai_status="UNSURE",
                ai_reason="Synthetic provisional suggestion",
                decision="custom",
                custom_status=status,
                comment="Synthetic actual choice; not a real Human submission",
                reviewer_id=form["reviewer"]["id"],
                reviewed_at=form["timestamp"],
            )
        )

    for metric, ids in plan.units.items():
        for item in ids:
            add("core:" + metric, item, "PASS")
    add("task", "whole_task", "PASS")
    add("gold_candidate", "current_version", "APPROVE")
    add("dimension", "severity", "PASS")
    add("claim_role", "c1", "CRITICAL")
    return plan, form, rows


def test_actual_csv_can_bind_complete_synthetic_declaration():
    plan, form, rows = rows_and_form()
    human = csv_submission(form, plan, validate_csv(rows, rows))
    assert human.claim_roles == {"c1": "CRITICAL"}
    assert human.independent_blind is False


def test_ai_agreement_to_unsure_does_not_become_pass_or_inverse_reject():
    plan, form, rows = rows_and_form()
    for decision in ("agree", "reject"):
        changed = [
            {**r, "decision": decision, "custom_status": ""}
            if r["item_kind"] == "core:context_support"
            else r
            for r in rows
        ]
        human = csv_submission(form, plan, validate_csv(rows, changed))
        assert human.grade.labels["context_support"][0].verdict == "UNCERTAIN"


@pytest.mark.parametrize("change", ["duplicate", "missing", "identity", "ai"])
def test_all_csv_identity_failures_reject_before_any_import(change):
    _, _, rows = rows_and_form()
    changed = [dict(r) for r in rows]
    if change == "duplicate":
        changed[-1] = dict(changed[0])
    if change == "missing":
        changed.pop()
    if change == "identity":
        changed[0]["receipt_sha256"] = "b" * 64
    if change == "ai":
        changed[0]["ai_reason"] = "tampered suggestion"
    with pytest.raises(ValueError):
        validate_csv(rows, changed)


@pytest.mark.parametrize("field", ["reviewer_id", "reviewed_at", "decision"])
def test_actual_identity_timestamp_and_decision_cannot_be_inferred(field):
    plan, form, rows = rows_and_form()
    changed = [dict(r) for r in rows]
    changed[0][field] = ""
    with pytest.raises(ValueError):
        csv_submission(form, plan, validate_csv(rows, changed))
