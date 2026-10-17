"""E4BC controls are engineering evidence, never authentic Human declarations."""

import importlib
import json
import sys
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import pytest
from test_evaluation_core_v1 import review_plan, snapshot
from test_evaluation_e1a_gold import packet

from citeweave.evaluation.foundation.contracts import Dataset, digest
from citeweave.evaluation.foundation.expert_projection import CampaignView
from citeweave.evaluation.foundation.workspace import TaskView, WorkspaceSnapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
e4bc = importlib.import_module("evaluation_e4bc")
pilot = importlib.import_module("evaluation_e4bc_pilot")
projection = importlib.import_module("evaluation_e4bc_projection")


def test_missing_explicit_admin_fails_without_connection_or_provider(monkeypatch):
    monkeypatch.delenv("CW_TEST_POSTGRES_ADMIN_URL", raising=False)
    monkeypatch.setattr("sqlalchemy.create_engine", lambda *a, **k: pytest.fail("no connection allowed"))
    result = e4bc.preflight()
    assert "explicit_test_postgres_admin_url_required" in result["blocks"]
    assert result["provider_calls"] == result["resource_actions"] == 0


def test_owner_transcripts_preserve_all18_and_never_promote_humans(tmp_path):
    path = tmp_path / "intake.zip"
    with ZipFile(path, "w") as archive:
        for n in (1, 2):
            archive.writestr(
                f"CiteWeave_E4BC_Expert_{n}_OwnerPasted.md",
                "\n".join(f"题号：第 {i} 题\nOpinion {n}/{i}" for i in range(1, 10)),
            )
        archive.writestr("CiteWeave_E4BC_Expert_Intake_README.md", "Unattested owner copies")
    output = tmp_path / "out"
    output.mkdir()
    receipt = e4bc.intake_zip(path, output)
    assert receipt["question_responses"] == 18 and receipt["human_gold"] == 0
    assert receipt["review_time"] == "UNKNOWN"
    assert receipt["independence_attestation"] == "PENDING"
    assert all(len(f["units"]) == 9 for f in receipt["files"] if "OwnerPasted" in f["name"])


@pytest.mark.parametrize("name", ["../outside.md", "C:/unsafe.md", "instructions.py"])
def test_intake_rejects_unlisted_or_traversal_entries(tmp_path, name):
    path = tmp_path / "bad.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(name, "not executable instructions")
    with pytest.raises(ValueError, match="entries_invalid"):
        e4bc.intake_zip(path, tmp_path)
    assert not (tmp_path.parent / "outside.md").exists()


def test_expert_overlay_preserves_execution_scores_and_formal_statuses():
    original = snapshot(uuid4())
    p = packet()
    # An original synthetic task stands in for a packet; no real-person declaration.
    row = TaskView(
        id=p.task.id,
        family=p.task.family_id,
        kind="RAG",
        question=p.task.question,
        dimensions=(),
        source_clusters=(),
        difficulty="basic",
        execution_status="UNKNOWN",
        evidence_level="REAL_E2",
        gold_status="PROVISIONAL",
        output_available=False,
        execution=None,
        score_revision=None,
        rubric=None,
        scores=(),
        failure_categories=("HISTORY_INTERPRETATION",),
    )
    original = original.model_copy(update={"tasks": (row,)})
    p = p.model_copy(
        update={
            "task": p.task.model_copy(update={"id": row.id}),
            "proposed_gold": p.proposed_gold.model_copy(update={"task_id": row.id}),
        }
    )
    register = dict(
        rows=[
            dict(
                task_id=row.id,
                necessary=["Necessary"],
                optional=["Not required"],
                forbidden=["Wrong"],
                corrections=["Source correction"],
                source_sections=["Original section"],
                arbitration=[],
            )
        ]
    )
    plan = review_plan()
    new = e4bc.safe_projection(
        original,
        (p,),
        register,
        dict(id="separate-pilot", version="1"),
        dict(status="BLOCKED", blocks=["safe_test_block"]),
        dict(task_id=row.id, claims={"c": "Actual proposed atomic claim"}, dependence_groups={"d": ["c"]}),
        plan,
    )
    for field in (
        "execution",
        "scores",
        "score_gold",
        "output_available",
        "execution_status",
        "review_status",
        "review_imports",
    ):
        assert getattr(new.tasks[0], field) == getattr(original.tasks[0], field)
    assert new.calibration == original.calibration
    assert new.real_statuses == original.real_statuses
    assert new.tasks[0].expert_review.human_status == "HUMAN_ATTESTATION_PENDING"
    assert new.campaigns[0].not_run == 9
    assert digest(original) != digest(new)


def test_campaign_complete_denominator_and_ceiling_required():
    data = dict(
        id="pilot",
        manifest=dict(id="m", version="1", sha256=digest("m")),
        status="BLOCKED",
        planned=9,
        accepted=0,
        unknown=0,
        failed=0,
        not_run=9,
        provider_calls=0,
        reserved_cny=0,
    )
    assert CampaignView.model_validate(data).planned == 9
    for change in (dict(not_run=8), dict(reserved_cny=21), dict(provider_calls=25), dict(ceiling_cny=200)):
        with pytest.raises(ValueError):
            CampaignView.model_validate({**data, **change})


def test_completed_transport_unknown_still_stops_next_turn():
    record = dict(status="UNKNOWN", accepted=False, provider=[dict(status="COMPLETED")])
    assert pilot.stop_reason(record) == "execution_unknown"
    accepted = dict(
        status="ACCEPTED",
        accepted=True,
        component_traces=[{}],
        observation_errors=[],
        provider=[dict(status="COMPLETED")],
        provider_durable=dict(phases=[dict(state="COMPLETED")]),
    )
    assert pilot.stop_reason(accepted) is None
    assert pilot.stop_reason({**accepted, "observation_errors": [{}]}) == "trace_unavailable"


def test_multiple_binding_receipts_roundtrip_before_budget_admission(tmp_path, monkeypatch):
    from test_evaluation_e1a_evidence import material

    from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding

    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    binding, _ = material(text="Authorized original fixture")
    store = pilot.LocalStore(tmp_path / ".runtime/evaluation/e3/test")
    pilot.write_bindings(store, [binding, binding])
    rows = json.loads((store.root / "bindings.json").read_bytes())
    assert tuple(ProductEvidenceBinding.model_validate(b) for b in rows) == (binding, binding)
    assert digest(rows) == digest([binding.model_dump(mode="json"), binding.model_dump(mode="json")])
    with pytest.raises(FileExistsError):
        pilot.write_bindings(store, [binding])


def test_e4bc_origin_is_distinct_and_never_creates_formal_labels():
    from test_evaluation_core_v1 import observation

    from citeweave.evaluation.foundation.hybrid import semantic_vector

    value = observation()
    env = value.environment.model_copy(update={"execution_evidence": "REAL_E4BC"})
    assert (
        type(value)
        .model_validate(value.model_copy(update={"environment": env}).model_dump(mode="json"))
        .environment.execution_evidence
        == "REAL_E4BC"
    )
    plan = review_plan().model_copy(update={"origin": "REAL_E4BC"})
    scores = semantic_vector(plan)
    assert all(s.status == "MISSING" and s.value is None for s in scores)


def test_official_price_parser_rejects_alias_and_rate_drift():
    rows = [
        ["模型", "deepseek-flash(1)", "deepseek-v4-pro"],
        ["模型版本", "DeepSeek-V4.1-Flash", "DeepSeek-V4-Pro-0813"],
        ["高峰时段", "0.04元"],
        ["高峰时段", "2元"],
        ["高峰时段", "8元"],
    ]
    raw = (
        "<table>"
        + "".join("<tr>" + "".join("<td>" + c + "</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    ).encode()
    assert pilot.price_identity(raw)["peak_output_cny_per_million"] == 8
    for changed in (raw.replace("8元".encode(), "9元".encode()), raw.replace(b"V4.1-Flash", b"V4.2-Flash")):
        with pytest.raises(ValueError):
            pilot.price_identity(changed)


def test_release_price_profile_accepts_only_observed_1017_alias_and_unchanged_rates():
    release = importlib.import_module("release_quality_run")
    rows = [
        ["模型", "deepseek-flash(1)", "deepseek-v4-pro"],
        ["模型版本", "DeepSeek-V4.1-Flash-1017", "DeepSeek-V4-Pro-0813"],
        ["高峰时段", "0.04元", "0.30元"],
        ["高峰时段", "2元", "9.0元"],
        ["高峰时段", "8元", "27.0元"],
    ]
    raw = (
        "<table>"
        + "".join("<tr>" + "".join("<td>" + c + "</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    ).encode()
    result = release.current_price_identity(raw)
    assert result["served_alias"] == "DeepSeek-V4.1-Flash-1017"
    assert result["raw_sha256"] == release.sha_bytes(raw)
    assert "MODEL_ALIAS_CHANGED" in result["comparison"]
    for changed in (raw.replace(b"Flash-1017", b"Flash-1018"), raw.replace("8元".encode(), "9元".encode())):
        with pytest.raises(ValueError):
            release.current_price_identity(changed)


@pytest.mark.parametrize(
    "key,value",
    [("total_cny", 21), ("judge_calls", 1), ("new_rag_turns", 13), ("input_tokens_per_phase", 12001)],
)
def test_manifest_tampering_is_rejected_before_resource_or_provider_use(monkeypatch, key, value):
    base = packet()
    packets = []
    for identity in e4bc.ORDER:
        task = base.task.model_copy(update={"id": identity})
        gold = base.proposed_gold.model_copy(update={"task_id": identity})
        packets.append(base.model_copy(update={"task": task, "proposed_gold": gold}))
    dataset = Dataset(
        id="test",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license="original synthetic test",
        provenance="synthetic fixture",
        sources=base.source_catalogue,
        tasks=tuple(p.task for p in packets),
    )
    register = {"revision": "test-v2"}
    values = {p.task.id: p.model_dump(mode="json") for p in packets}
    monkeypatch.setattr(
        pilot,
        "load",
        lambda path: register if path.name == "scope-register.json" else values[path.parent.name],
    )
    manifest = e4bc.pilot_manifest(dataset, packets, register)
    assert pilot.validate_manifest(Path("test"), manifest) == dataset
    manifest["limits"][key] = value
    with pytest.raises(ValueError, match="authority_identity_conflict"):
        pilot.validate_manifest(Path("test"), manifest)


def test_scope_register_does_not_change_gold_or_blind_judge():
    register = json.loads(e4bc.REGISTER.read_bytes())
    rows = {r["task_id"]: r for r in register["rows"]}
    assert len(rows) == 9
    assert rows["e2-cloud-counts"]["necessary"] == [
        "Five essential characteristics",
        "Three service models",
        "Four deployment models",
    ]
    assert "Names of all twelve items" in rows["e2-cloud-counts"]["optional"]
    assert any("appendixD" in x for x in rows["e2-future-leap-absence"]["corrections"])
    assert any("Warning" in x for x in rows["e2-combine-partials"]["forbidden"])
    assert len(rows["e2-version-invalidation-boundary"]["necessary"]) == 3
    # Typed safe projection rejects an accidentally exposed local raw directory.
    data = snapshot(uuid4()).model_dump(mode="json")
    data["custody_path"] = "private raw directory"
    with pytest.raises(ValueError):
        WorkspaceSnapshot.model_validate(data)


def test_physical_rebind_preserves_literal_ranges_and_rejects_changed_blocks():
    from test_evaluation_e1a_evidence import material

    from citeweave.evaluation.telecom_dataset import SupportGroup

    old, original = material()
    new = old.model_copy(update={"canonical_sha256": "c" * 64})
    group = SupportGroup(group_id="joint", alternatives=[[original, original]])
    rebound = projection.rebind_groups((group,), old, new)
    assert len(rebound[0].alternatives[0]) == 2
    for r in rebound[0].alternatives[0]:
        assert r.canonical_sha256 == new.canonical_sha256
        assert r.model_dump(exclude={"canonical_sha256"}) == original.model_dump(exclude={"canonical_sha256"})
    assert original.canonical_sha256 == old.canonical_sha256
    changed = new.model_copy(update={"blocks": (new.blocks[0].model_copy(update={"text": "Changed text"}),)})
    with pytest.raises(ValueError, match="source_blocks_changed"):
        projection.rebind_groups((group,), old, changed)
    with pytest.raises(ValueError, match="previous_canonical"):
        projection.rebind_groups((group,), old.model_copy(update={"canonical_sha256": "f" * 64}), new)


def test_dispatch_projection_does_not_count_reserved_unsent_calls():
    row = dict(provider=[dict(dispatch_committed=False), dict(dispatch_committed=True)])
    assert projection.dispatched_calls(row) == 1
    assert projection.dispatched_calls(None) == 0


def test_accepted_control_result_is_not_a_documentary_generated_answer():
    text = "Please clarify the requested edition."
    assert projection.accepted_text(dict(kind="clarification", text=text)) == text
    assert projection.accepted_text(dict(answer=dict(text="Actual output"))) == "Actual output"
    with pytest.raises(ValueError, match="output_kind_unrecognized"):
        projection.accepted_text(dict(kind="invented", text=text))


def test_claim_proposals_bind_exact_output_offsets_without_semantic_labels():
    text = "  First clause.\n第二个断言。第三个断言！"
    claims = projection.proposed_segments(text)
    assert len(claims) == 3
    assert all(text[c["start_offset"] : c["end_offset"]] == c["output_quote"] for c in claims)
    assert all("verdict" not in c for c in claims)


def test_review_refresh_selects_distinct_execution_and_preserves_frozen_definitions(tmp_path):
    from test_evaluation_core_v1 import human, observation

    from citeweave.evaluation.foundation.core import regrade, rule_score
    from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
    from citeweave.evaluation.foundation.hybrid import semantic_vector
    from citeweave.evaluation.foundation.platform_run import definitions
    from citeweave.evaluation.foundation.workspace_review import refresh_review

    plan = review_plan(reviewed=True).model_copy(update={"origin": "REAL_E4BC"})
    obs = observation().model_copy(
        update={
            "materials": {
                "review_" + name: getattr(plan.judge_input, name)
                for name in ("output", "evidence", "segmentation")
            }
        }
    )
    scores = tuple(
        s.model_copy(update={"revision": "fixture-bound-v1"})
        for s in (rule_score("physical_citation_validity", 1, 1), *semantic_vector(plan))
    )
    defs = tuple(
        d.model_copy(update={"implementation_sha256": digest("original fixture scorer")})
        for d in definitions(scores)
    )
    previous = regrade(
        obs,
        rubric=plan.judge_input.rubric,
        definitions=defs,
        evaluator=lambda _: scores,
        identity="new-execution-score",
        version="1",
        reason="Synthetic fixture only",
    )
    new = TaskView(
        id="new-experiment-task",
        task=task_ref(obs.task),
        family=obs.task.family_id,
        kind="RAG",
        question=obs.task.question,
        dimensions=(),
        source_clusters=(),
        difficulty="fixture",
        execution_status="ACCEPTED",
        evidence_level="REAL_E4BC",
        gold_status="PROVISIONAL",
        output_available=True,
        execution=obs.execution,
        score_revision=artifact_ref(previous),
        rubric=previous.rubric,
        scores=previous.scores,
        failure_categories=(),
    )
    historical = new.model_copy(
        update={
            "id": obs.task.id,
            "execution": obs.execution.model_copy(update={"id": "historical"}),
            "score_revision": None,
            "evidence_level": "REAL_E2",
        }
    )
    base = snapshot(uuid4()).model_copy(update={"tasks": (historical, new), "metrics": defs})
    result = refresh_review(base, obs, previous, plan, human(plan), tmp_path / "fresh")
    assert result.tasks[0] == historical and result.tasks[1].review_status == "IMPORTED_HUMAN"
    assert result.calibration.human_assessments == 1
    from citeweave.evaluation.foundation.core import ScoreRevision

    scored = next((tmp_path / "fresh").glob("score-*.json"))
    current = ScoreRevision.model_validate_json(scored.read_bytes())
    assert current.metrics == previous.metrics
    with pytest.raises(ValueError, match="frozen_metric_definition_missing"):
        refresh_review(
            base.model_copy(update={"metrics": ()}), obs, previous, plan, human(plan), tmp_path / "bad-defs"
        )
    with pytest.raises(ValueError, match="previous_score_mismatch"):
        refresh_review(
            base.model_copy(update={"tasks": (new, new.model_copy(update={"id": "ambiguous"}))}),
            obs,
            previous,
            plan,
            human(plan),
            tmp_path / "ambiguous",
        )


def test_gold_refresh_selects_new_dataset_when_same_task_gold_is_reused(tmp_path):
    from test_evaluation_e1a_gold import decision, roster

    from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
    from citeweave.evaluation.foundation.gold_workflow import approve_gold
    from citeweave.evaluation.foundation.workspace_review import refresh_gold

    p = packet()
    approved, receipt = approve_gold(
        p,
        (decision(p, "fixture-h1"), decision(p, "fixture-h2")),
        roster("fixture-h1", "fixture-h2"),
        independent_required=True,
    )
    new = TaskView(
        id="new-experiment-task",
        task=task_ref(p.task),
        dataset=p.dataset,
        family=p.task.family_id,
        kind="RAG",
        question=p.task.question,
        dimensions=(),
        source_clusters=(),
        difficulty="fixture",
        execution_status="NOT_RUN",
        evidence_level="REAL_E4BC",
        gold_status="PROVISIONAL",
        gold=artifact_ref(p.proposed_gold),
        output_available=False,
        execution=None,
        score_revision=None,
        rubric=p.rubric,
        scores=(),
        failure_categories=(),
    )
    historical = new.model_copy(
        update={
            "id": p.task.id,
            "dataset": None,
            "evidence_level": "REAL_E2",
        }
    )
    base = snapshot(uuid4()).model_copy(update={"tasks": (historical, new)})
    changed = refresh_gold(base, p, receipt, tmp_path / "new-gold")
    assert changed.tasks[0] == historical and changed.tasks[1].gold == artifact_ref(approved)
    assert changed.calibration.human_gold == 1 and changed.calibration.human_assessments == 0
