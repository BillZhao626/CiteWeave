"""Scope denominators, actual Owner boundary and portable review risk controls.

All answers/labels in these tests are supplied fixtures, never model-quality data.
"""

import copy
import hashlib
import json
import runpy
import sys
from pathlib import Path

import pytest
from test_dataset_preparation import prepared as prepared
from test_evaluation_foundation_reporting import experiment, receipt

from citeweave.evaluation.foundation.contracts import ArtifactRef, Source, digest
from citeweave.evaluation.foundation.corpus_alignment import (
    ScopeBinding,
    ScopeManifest,
    scope_inventory,
    scoped_reports,
    validate_review_plan,
    validate_scopes,
)
from citeweave.evaluation.foundation.dataset_preparation import Preparation, core_inputs, validate_preparation
from citeweave.evaluation.foundation.dataset_review import export_review, verify_review
from citeweave.evaluation.foundation.gold_policy import evidence_groups_satisfied, validate_policy
from citeweave.evaluation.foundation.reporting import aggregate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from evaluation_dataset_recovery import make_case, make_range, material  # noqa: E402
from evaluation_dataset_seed import FIXTURE_BLOCKS  # noqa: E402
from primary_domain_alignment import case_policy, final_decisions  # noqa: E402


def scope_for(data, scope="PRIMARY_DOMAIN_QUALITY", provenance="OFFICIAL_TECHNICAL_DOCUMENT"):
    return ScopeManifest(
        dataset_sha256=digest(data),
        bindings=tuple(
            ScopeBinding(
                case=ArtifactRef(id=c.task.id, version=c.version, sha256=digest(c)),
                scope=scope,
                provenance=provenance,
                reason="Synthetic contract test only, no real corpus admission",
            )
            for c in data.cases
        ),
    )


def test_scope_inventory_never_pools_or_invents_gold_or_runs(prepared):
    scopes = scope_for(prepared)
    report = scope_inventory(prepared, scopes)
    assert report["overall_accuracy"] is None
    assert report["scopes"]["PRIMARY_DOMAIN_QUALITY"]["planned_views"] == 1
    assert report["scopes"]["PRIMARY_DOMAIN_QUALITY"]["human_gold_imported"] == 0
    assert report["scopes"]["PRIMARY_DOMAIN_QUALITY"]["real_executions"] == 0
    assert report["independent_test"]["content"] == 0


@pytest.mark.parametrize("mutation", ["dataset", "duplicate", "case_version", "missing"])
def test_scope_membership_and_identity_are_complete(prepared, mutation):
    raw = scope_for(prepared).model_dump(mode="json")
    if mutation == "dataset":
        raw["dataset_sha256"] = "0" * 64
    elif mutation == "duplicate":
        raw["bindings"].append(raw["bindings"][0])
    elif mutation == "missing":
        raw["bindings"] = []
    else:
        raw["bindings"][0]["case"]["version"] = "unreviewed"
    with pytest.raises(ValueError):
        validate_scopes(prepared, raw)


def test_synthetic_cannot_be_scored_as_primary_even_if_development(prepared):
    raw = prepared.model_dump(mode="json")
    raw["materials"][0]["source"]["domain"] = "synthetic_mechanism"
    data = Preparation.model_validate(raw)
    with pytest.raises(ValueError, match="synthetic_cannot_enter_domain_quality"):
        validate_scopes(data, scope_for(data, provenance="ORIGINAL_SYNTHETIC_MECHANISM"))
    assert validate_scopes(data, scope_for(data, "MECHANISM_REGRESSION", "ORIGINAL_SYNTHETIC_MECHANISM"))


def test_old_exposed_case_cannot_become_new_primary_by_relabel(prepared):
    raw = prepared.model_dump(mode="json")
    raw["cases"][0]["reused"] = True
    data = Preparation.model_validate(raw)
    with pytest.raises(ValueError, match="primary_requires_new"):
        validate_scopes(data, scope_for(data))


def test_report_slice_keeps_original_identity_and_missing_denominator():
    exp = experiment()
    accepted = receipt(exp, 0)
    unknown = receipt(exp, 1, "UNKNOWN")
    report = aggregate(exp, (accepted, unknown), (), task_ids={"t2"})
    assert report.manifest_sha256 == digest(exp)
    assert report.arms["control"].planned == 1
    assert report.arms["control"].status_counts == {"UNKNOWN": 1}
    assert report.arms["candidate"].status_counts == {"NOT_RUN": 1}
    assert report.arms["control"].metrics["necessary_evidence_recall@1"].missing == 1
    # A receipt outside the displayed slice must still fail validation if forged.
    with pytest.raises(ValueError, match="receipt_identity_mismatch"):
        aggregate(
            exp, (accepted.model_copy(update={"manifest_sha256": "c" * 64}), unknown), (), task_ids={"t2"}
        )
    for ids in (set(), {"unknown-task"}):
        with pytest.raises(ValueError, match="report_slice_unknown_or_empty"):
            aggregate(exp, (), (), task_ids=ids)


def test_scope_report_rejects_unbound_experiment(prepared):
    with pytest.raises(ValueError, match="scope_experiment_dataset_mismatch"):
        scoped_reports(prepared, scope_for(prepared), experiment(), (), ())


def test_scope_report_accepts_actual_core_export_hash_without_rewriting_it(prepared):
    core, _ = core_inputs(prepared, purpose="development")
    raw = experiment().model_dump(mode="json")
    raw["dataset"] = dict(id=core.id, version=core.version, sha256=digest(core))
    raw["planned"] = [raw["planned"][0]]
    raw["planned"][0].update(task_id=prepared.cases[0].task.id, family_id=prepared.cases[0].task.family_id)
    from citeweave.evaluation.foundation.contracts import Experiment

    exp = Experiment.model_validate(raw)
    result = scoped_reports(prepared, scope_for(prepared), exp, (), ())
    report = result["scopes"]["PRIMARY_DOMAIN_QUALITY"]["report"]
    assert report["manifest_sha256"] == digest(exp)
    assert report["arms"]["control"]["not_run"] == 1
    assert result["scopes"]["MECHANISM_REGRESSION"]["status"] == "NOT_PLANNED"
    assert result["overall_accuracy"] is None
    raw["planned"][0]["family_id"] = "invented-independent-family"
    with pytest.raises(ValueError, match="scope_experiment_family_mismatch"):
        scoped_reports(prepared, scope_for(prepared), Experiment.model_validate(raw), (), ())


def test_review_plan_cannot_split_correlated_family(owner_cases):
    raw = owner_cases.model_dump(mode="json")
    for case in raw["cases"]:
        case["task"]["family_id"] = "shared-family"
    data = Preparation.model_validate(raw)
    plan = review_plan(data)
    plan["priority_groups"] = [
        dict(title="one", case_ids=[data.cases[0].task.id]),
        dict(title="two", case_ids=[data.cases[1].task.id]),
    ]
    with pytest.raises(ValueError, match="review_plan_family_split"):
        validate_review_plan(data, plan)


@pytest.fixture
def owner_cases():
    materials = []
    for sid in ("manual-v1", "manual-v2"):
        blocks = FIXTURE_BLOCKS[sid]
        source = Source(
            id=sid,
            family="original",
            version="1",
            sha256=digest(blocks),
            license="MIT original fixture",
            domain="synthetic_mechanism",
            structure="original",
            provenance="original project fixture",
        )
        materials.append(
            material(
                source, "original", digest(blocks), [dict(id=k, page=1, text=v) for k, v in blocks.items()]
            )
        )
    groups = [
        dict(group_id=f"support-{i + 1}", alternatives=[[make_range(m, m.blocks[0])]])
        for i, m in enumerate(materials)
    ]
    cases = []
    for name, question in [
        ("conditional_migration", "已记录许可但未停泵，能按Revision 2释放吗？"),
        ("two_source_dependencies", "列全部条件及继承关系。"),
    ]:
        cases.append(
            make_case(
                "cw-recovery-" + name,
                question,
                "OLD_UNRESOLVED_CANDIDATE",
                [m.source.id for m in materials],
                groups,
                [
                    dict(
                        aspect_id="old",
                        description="Old disputed text",
                        required_groups=["support-1", "support-2"],
                    )
                ],
                ArtifactRef(id="original", version="1", sha256="a" * 64),
                reused=False,
                split="Development",
            )
        )
    return Preparation(
        id="original-owner-contract-test",
        version="4",
        source_commit="synthetic",
        materials=tuple(materials),
        cases=tuple(cases),
        historical_inventory=(),
    )


def test_owner_current_denial_does_not_require_recording_or_guess_zero_state(owner_cases):
    before = digest(owner_cases)
    data, decisions = final_decisions(owner_cases, "b" * 64)
    case = data.cases[0]
    assert [a.aspect_id for a in case.aspects] == ["current-denial"]
    assert "不能" in case.gold.reference and "未停泵" in case.gold.reference
    assert "不能将它判定为已满足或未满足" in case.gold.reference
    assert any("不要求" in s and "全部条件" in s for s in case.alternatives)
    assert any("继承" in s for s in case.forbidden_claims)
    assert digest(owner_cases) == before
    assert case.previous_case.sha256 == digest(owner_cases.cases[0])
    assert case.gold.status == "PROVISIONAL"  # no fabricated complete approval import
    assert decisions[0]["decision_timestamp"] is None
    assert decisions[0]["external_signature"] is None


def test_owner_all_conditions_separates_old_recording_and_new_ambiguity(owner_cases):
    data, _ = final_decisions(owner_cases, "b" * 64)
    case = data.cases[1]
    aspects = {a.aspect_id: a for a in case.aspects}
    assert aspects["historical-recording"].required_groups == ["revision-1-checks"]
    assert aspects["recording-ambiguity"].required_groups == [
        "revision-1-checks",
        "revision-2-retention-permit-scope",
    ]
    assert {"pump-stopped", "zero-pressure", "new-permit", "migration-scope"} <= aspects.keys()
    assert "不能断言必然继承" in aspects["recording-ambiguity"].description
    assert "不能断言已取消" in aspects["recording-ambiguity"].description
    assert data.materials == owner_cases.materials
    assert validate_preparation(data)
    policy = case_policy(case, "JOINT_REASONING", "Actual Owner decision test")
    assert validate_policy(case, policy)
    assert not all(evidence_groups_satisfied(case, [digest(case.groups[0].alternatives[0][0])]).values())


def review_plan(data):
    proof = "SYNTHETIC_OWNER_SOURCE_NOT_A_REAL_APPROVAL"
    synthetic = all(m.source.domain == "synthetic_mechanism" for m in data.materials)
    scopes = (
        scope_for(data, "MECHANISM_REGRESSION", "ORIGINAL_SYNTHETIC_MECHANISM")
        if synthetic
        else scope_for(data)
    )
    return dict(
        dataset_sha256=digest(data),
        priority_groups=[dict(title="Primary", case_ids=[c.task.id for c in data.cases])],
        owner_decisions=[],
        scope_inventory=scope_inventory(data, scopes),
        owner_request_source=dict(
            filename="owner-request-original.txt",
            text=proof,
            sha256=hashlib.sha256(proof.encode()).hexdigest(),
        ),
        case_notes={
            c.task.id: dict(scope="PRIMARY_DOMAIN_QUALITY", actual_status="NOT_RUN", actual_answer=None)
            for c in data.cases
        },
    )


def test_review_plan_full_provenance_and_same_receipt_formats(prepared, tmp_path):
    plan = review_plan(prepared)
    output = tmp_path / "review"
    export_review(prepared, output, review_plan=plan)
    from citeweave.evaluation.foundation.contracts import canonical

    reloaded = json.loads(canonical(plan))
    repeated = tmp_path / "reloaded"
    export_review(prepared, repeated, review_plan=reloaded)
    assert {str(p.relative_to(output)): p.read_bytes() for p in output.rglob("*") if p.is_file()} == {
        str(p.relative_to(repeated)): p.read_bytes() for p in repeated.rglob("*") if p.is_file()
    }
    assert verify_review(output)["verified"]
    bound = json.loads((output / "review-data.json").read_bytes())
    assert bound["review_plan"] == plan
    assert bound["rows"][0]["execution"]["raw_answer"] is None
    assert bound["rows"][0]["alignment_review"] == plan["case_notes"][prepared.cases[0].task.id]
    for mutation in ("proof", "missing", "duplicate"):
        raw = copy.deepcopy(plan)
        if mutation == "proof":
            raw["owner_request_source"]["text"] += "tampered"
        elif mutation == "missing":
            raw["priority_groups"][0]["case_ids"] = []
        else:
            raw["priority_groups"][0]["case_ids"] *= 2
        with pytest.raises(ValueError):
            validate_review_plan(prepared, raw)


def test_existing_core_cli_reports_missing_scopes_without_dispatch(prepared, tmp_path, monkeypatch):
    from citeweave.evaluation.foundation.contracts import canonical

    core, _ = core_inputs(prepared)
    raw = experiment().model_dump(mode="json")
    raw["dataset"] = dict(id=core.id, version=core.version, sha256=digest(core))
    raw["planned"] = [raw["planned"][0]]
    raw["planned"][0].update(task_id=prepared.cases[0].task.id, family_id=prepared.cases[0].task.family_id)
    for name, value in {
        "dataset": prepared,
        "scopes": scope_for(prepared),
        "experiment": raw,
        "receipts": [],
        "scores": [],
    }.items():
        (tmp_path / (name + ".json")).write_bytes(canonical(value))
    (tmp_path / "dataset.admission.json").write_bytes(
        canonical(
            dict(custody="DEVELOPMENT_EXPOSED", dataset_filename="dataset.json", sha256=digest(prepared))
        )
    )
    root = Path(__file__).resolve().parents[1]
    cli = runpy.run_path(str(root / "scripts/evaluation_core.py"))
    monkeypatch.setitem(cli["main"].__globals__, "ROOT", tmp_path)
    output = tmp_path / ".runtime/evaluation/recovery-20261015/scope-report"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluation_core.py",
            "scope-report",
            "--preparation",
            str(tmp_path / "dataset.json"),
            "--scope-manifest",
            str(tmp_path / "scopes.json"),
            "--experiment",
            str(tmp_path / "experiment.json"),
            "--receipts",
            str(tmp_path / "receipts.json"),
            "--scores",
            str(tmp_path / "scores.json"),
            "--output",
            str(output),
        ],
    )
    cli["main"]()
    results = [json.loads(p.read_bytes()) for p in output.rglob("*.json")]
    report = next(r for r in results if "scopes" in r)
    assert report["overall_accuracy"] is None
    assert report["scopes"]["PRIMARY_DOMAIN_QUALITY"]["report"]["arms"]["control"]["not_run"] == 1
