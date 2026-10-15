"""Provider-free dataset, custody, evidence and immutable Human review risk controls."""

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from citeweave.evaluation.foundation.contracts import ArtifactRef, Gold, Source, Task, canonical, digest
from citeweave.evaluation.foundation.dataset_preparation import (
    Material,
    Preparation,
    PreparedCase,
    TextBlock,
    core_inputs,
    import_decisions,
    load_preparation,
    planned_inputs,
    validate_preparation,
)
from citeweave.evaluation.foundation.dataset_review import decision_template, export_review, verify_review
from citeweave.evaluation.foundation.gold_workflow import REQUIRED_CHECKS
from citeweave.evaluation.telecom_dataset import Aspect, SourceRange, SupportGroup

PROOF = b"SYNTHETIC IMPORTER CONTROL ONLY; NO ACTUAL HUMAN REVIEW"
ATTESTATIONS = {hashlib.sha256(PROOF).hexdigest(): PROOF}


@pytest.fixture
def prepared():
    text = "A valve release requires stopped flow AND zero pressure."
    h = hashlib.sha256(text.encode()).hexdigest()
    source = Source(
        id="original",
        family="original",
        version="1",
        sha256=h,
        license="MIT original",
        domain="fixture",
        structure="original_paragraph",
        provenance="original fixture",
    )
    block = TextBlock(id="paragraph-1", page=1, text=text)
    material = Material(
        source=source,
        parser_revision="literal-v1",
        canonical_sha256=h,
        text_sha256=digest([block.model_dump(mode="json")]),
        blocks=(block,),
        authority="FILE_ONLY",
        rights="MIT original",
    )
    span = SourceRange(
        source_id=source.id,
        source_sha256=h,
        source_version="1",
        parser_revision="literal-v1",
        canonical_sha256=h,
        block_id=block.id,
        start_offset=0,
        end_offset=len(text),
        quote_sha256=h,
        page_number=1,
    )
    group = SupportGroup(group_id="release", alternatives=[[span]])
    task = Task(
        id="case-1",
        family_id="case-1",
        split="Development",
        question="Which two conditions precede release?",
        source_ids=(source.id,),
        source_groups=(source.id,),
        correlation_keys=("valve-release",),
        dimensions=("conditions",),
        difficulty="basic",
    )
    gold = Gold(
        id="gold-1",
        version="1",
        task_id=task.id,
        status="PROVISIONAL",
        answerable=True,
        required_aspects=("flow", "pressure"),
        reference="Stop flow and confirm zero pressure.",
        evidence_refs=(digest(group),),
    )
    aspects = tuple(
        Aspect(aspect_id=k, description=v, required_groups=[group.group_id])
        for k, v in [("flow", "Stopped flow"), ("pressure", "Zero pressure")]
    )
    case = PreparedCase(
        task=task,
        version="1",
        split="Development",
        category="A",
        case_kind="SEMANTIC",
        objective="both prerequisites",
        difficulty_reason="two explicit conjuncts",
        origin=ArtifactRef(id="original", version="1", sha256=h),
        reused=False,
        gold=gold,
        groups=(group,),
        aspects=aspects,
        aspect_reasons={a.aspect_id: "Question asks both" for a in aspects},
        alternatives=("faithful paraphrase",),
        forbidden_claims=("pressure alone is sufficient",),
        answerability="ANSWERABLE",
        refusal_boundary="No evidence outside original fixture",
        review_risks=("semantic support awaits Human review",),
        correlation_note="original fixture",
    )
    return Preparation(
        id="fixture",
        version="1",
        source_commit="synthetic",
        materials=(material,),
        cases=(case,),
        historical_inventory=(),
    )


def decision(data, **updates):
    value = decision_template(data, data.cases[0])
    value.update(
        decision="APPROVE",
        reviewer_id="synthetic-human-declaration",
        reviewer_class="HUMAN",
        timestamp="2026-10-15T12:00:00+08:00",
        attestation={
            "id": "synthetic-only-not-real-human",
            "version": "1",
            "sha256": hashlib.sha256(PROOF).hexdigest(),
        },
        checked_items=list(REQUIRED_CHECKS),
        comment="Synthetic importer control, not an actual label.",
        source_record="original synthetic fixture only",
    )
    value.update(updates)
    return value


def test_valid_dataset_core_roundtrip_and_denominators(prepared):
    data, summary = validate_preparation(prepared)
    core, gold = core_inputs(data)
    assert core.tasks == (data.cases[0].task,) and gold == (data.cases[0].gold,)
    assert summary["pending"] == 1 and summary["new_human_approved"] == 0
    assert summary["evidence_occurrences"] == 1


def test_engineering_controls_have_provider_free_separate_admission(prepared):
    raw = prepared.model_dump(mode="json")
    raw["cases"][0].update(case_kind="ENGINEERING", category="G", split="Safety")
    raw["cases"][0]["task"]["split"] = "Challenge"
    with pytest.raises(ValueError, match="engineering_control_fixture"):
        validate_preparation(raw)
    raw["cases"][0]["fixture_inputs"] = dict(
        kind="DETERMINISTIC_ENGINEERING_CONTROL",
        provider_calls_allowed=0,
        initial="dispatched",
        events=["worker loss"],
        expected="UNKNOWN; no redispatch",
        tests=["explicit fixture control"],
    )
    data, _ = validate_preparation(raw)
    assert len(core_inputs(data, purpose="engineering")[0].tasks) == 1
    assert planned_inputs(data, purpose="engineering")[0]["model_input"] is None
    with pytest.raises(ValueError, match="split_empty"):
        core_inputs(data, purpose="safety")
    raw["cases"][0]["fixture_inputs"]["provider_calls_allowed"] = 1
    with pytest.raises(ValueError, match="engineering_control_fixture"):
        validate_preparation(raw)


def test_planned_model_input_excludes_gold_and_legacy_seed_oracles(prepared):
    raw = prepared.model_dump(mode="json")
    case = raw["cases"][0]
    case["origin"]["id"] = "citeweave-v02a-development-v3"
    case["task"]["history_turns"] = 1
    case["history"] = [
        dict(
            id="T1",
            role="user",
            content=json.dumps(
                dict(question="Earlier user question", signals="SEED_ORACLE_NOT_PROMPT", state=[])
            ),
        )
    ]
    case["gold"]["reference"] = "GOLD_REFERENCE_MUST_NOT_ENTER_MODEL_INPUT"
    data, _ = validate_preparation(raw)
    row = planned_inputs(data)[0]
    text = canonical(row["model_input"]).decode()
    assert "SEED_ORACLE" not in text and "GOLD_REFERENCE" not in text
    assert row["model_input"]["history"][0]["content"] == "Earlier user question"
    assert (
        row["fixture_environment"]["original_prefix_seed_metadata"][0]["signals"] == "SEED_ORACLE_NOT_PROMPT"
    )


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("page_number", 2, "source_version_page"),
        ("source_version", "2", "source_version_page"),
        ("end_offset", 999, "source_span_or_quote"),
        ("quote_sha256", "b" * 64, "source_span_or_quote"),
        ("canonical_sha256", "c" * 64, "source_material_missing"),
        ("source_id", "unauthorized", "out_of_scope"),
    ],
)
def test_bad_evidence_rejected(prepared, field, value, match):
    raw = prepared.model_dump(mode="json")
    group = raw["cases"][0]["groups"][0]
    group["alternatives"][0][0][field] = value
    raw["cases"][0]["gold"]["evidence_refs"] = [digest(group)]
    with pytest.raises(ValueError, match=match):
        validate_preparation(raw)


def test_changed_or_missing_source(prepared):
    raw = prepared.model_dump(mode="json")
    raw["materials"][0]["blocks"][0]["text"] = "Modified source"
    with pytest.raises(ValueError, match="material_text_identity"):
        validate_preparation(raw)
    raw = prepared.model_dump(mode="json")
    raw["materials"] = []
    with pytest.raises(ValueError, match="case_source_missing"):
        validate_preparation(raw)


def test_duplicate_case_evidence_and_missing_aspect_group(prepared):
    raw = prepared.model_dump(mode="json")
    raw["cases"].append(copy.deepcopy(raw["cases"][0]))
    with pytest.raises(ValueError, match="duplicate_case"):
        validate_preparation(raw)
    raw = prepared.model_dump(mode="json")
    group = raw["cases"][0]["groups"][0]
    group["alternatives"][0] *= 2
    raw["cases"][0]["gold"]["evidence_refs"] = [digest(group)]
    with pytest.raises(ValueError, match="duplicate_evidence"):
        validate_preparation(raw)
    raw = prepared.model_dump(mode="json")
    raw["cases"][0]["aspects"][0]["required_groups"] = ["missing"]
    with pytest.raises(ValueError, match="aspect_without_evidence"):
        validate_preparation(raw)


def test_duplicate_question_with_new_id_and_near_test_pollution(prepared):
    raw = prepared.model_dump(mode="json")
    other = copy.deepcopy(raw["cases"][0])
    other["task"]["id"] = "case-2"
    other["gold"]["task_id"] = "case-2"
    raw["cases"].append(other)
    with pytest.raises(ValueError, match="duplicate_question"):
        validate_preparation(raw)
    other["task"]["question"] = "Which two conditions must precede release?"
    other["split"] = "TestCandidate"
    other["task"]["split"] = "Diagnostic"
    with pytest.raises(ValueError, match="test_candidate_contamination"):
        validate_preparation(raw)


def test_history_dependency_and_tool_schema(prepared):
    raw = prepared.model_dump(mode="json")
    raw["cases"][0]["task"]["history_turns"] = 1
    raw["cases"][0]["history"] = [dict(id="T1", role="user", content="previous", depends_on=["T2"])]
    with pytest.raises(ValueError, match="history_order"):
        validate_preparation(raw)
    raw = prepared.model_dump(mode="json")
    raw["cases"][0]["tools"] = [dict(name="search_evidence", arguments={"query": "", "extra": True})]
    with pytest.raises(ValidationError):
        validate_preparation(raw)


def test_ai_cannot_upgrade_and_human_metadata_required(prepared, tmp_path):
    raw = prepared.model_dump(mode="json")
    raw["cases"][0]["gold"]["status"] = "HUMAN_REVIEWED"
    raw["cases"][0]["gold"]["review_receipt"] = {"id": "fake", "version": "1", "sha256": "a" * 64}
    with pytest.raises(ValueError, match="candidate_cannot_self_approve"):
        validate_preparation(raw)
    for update in [
        dict(reviewer_id=None),
        dict(reviewer_class=None),
        dict(timestamp=None),
        dict(attestation=None),
        dict(timestamp="2026-10-15T12:00:00"),
        dict(checked_items=[]),
        dict(revised_gold_text="new"),
    ]:
        with pytest.raises(ValueError):
            import_decisions(prepared, [decision(prepared, **update)], tmp_path / "events")
    assert not (tmp_path / "events").exists()


def test_import_idempotence_revisions_and_conflicting_reviewers(prepared, tmp_path):
    before = canonical(prepared)
    first = decision(prepared)
    result = import_decisions(prepared, [first], tmp_path / "events", attestations=ATTESTATIONS)
    assert result["events"] == 1 and len(result["approved_golds"]) == 1
    assert import_decisions(prepared, [first], tmp_path / "events") == result
    event = next((tmp_path / "events").glob("*.json")).stem
    revise = decision(
        prepared, decision="REVISE", comment="needs new aspect", revised_aspects=["replacement"]
    )
    with pytest.raises(ValueError, match="supersedes"):
        import_decisions(prepared, [revise], tmp_path / "events")
    revise["supersedes"] = event
    result = import_decisions(prepared, [revise], tmp_path / "events")
    assert result["events"] == 2 and result["active_decisions"] == 1 and not result["approved_golds"]
    other = decision(prepared, reviewer_id="other-synthetic-reviewer")
    assert not import_decisions(prepared, [other], tmp_path / "events")["approved_golds"]
    assert canonical(prepared) == before


def test_missing_metadata_preserved_for_unsure_and_batch_is_atomic(prepared, tmp_path):
    unsure = decision(
        prepared, decision="UNSURE", reviewer_id=None, reviewer_class=None, timestamp=None, attestation=None
    )
    result = import_decisions(prepared, [unsure], tmp_path / "events")
    event = json.loads(next((tmp_path / "events").glob("*.json")).read_bytes())
    assert event["decision"]["timestamp"] is None and not result["approved_golds"]
    with pytest.raises(ValueError, match="review_case_or_dataset"):
        import_decisions(
            prepared,
            [decision(prepared), decision(prepared, case_sha256="f" * 64)],
            tmp_path / "atomic",
            attestations=ATTESTATIONS,
        )
    assert not (tmp_path / "atomic").exists()


def test_attestation_bytes_and_event_status_revalidated(prepared, tmp_path):
    with pytest.raises(ValueError, match="human_attestation_bytes"):
        import_decisions(prepared, [decision(prepared)], tmp_path / "missing")
    result = import_decisions(prepared, [decision(prepared)], tmp_path / "events", attestations=ATTESTATIONS)
    assert result["events"] == 1
    path = next((tmp_path / "events").glob("*.json"))
    event = json.loads(path.read_bytes())
    path.unlink()
    event["status"] = "HUMAN_REJECTED"
    (path.parent / (digest(event) + ".json")).write_bytes(canonical(event))
    with pytest.raises(ValueError, match="review_event_status_or_gold_forged"):
        import_decisions(prepared, [], tmp_path / "events")


def test_protected_manifest_rejected_before_gold_read_and_hash_lock(prepared, tmp_path, monkeypatch):
    path = tmp_path / "protected.json"
    path.with_suffix(".admission.json").write_bytes(
        canonical(dict(custody="OWNER_SEALED", dataset_filename=path.name))
    )
    read = Path.read_bytes

    def guard(self):
        if self == path:
            raise AssertionError("protected Gold was read")
        return read(self)

    monkeypatch.setattr(Path, "read_bytes", guard)
    with pytest.raises(ValueError, match="protected_or_wrong"):
        load_preparation(path)
    with pytest.raises(ValueError, match="protected_test"):
        load_preparation(path, purpose="test")
    with pytest.raises(ValueError, match="protected_test"):
        core_inputs(prepared, purpose="test")


def test_review_reproducible_full_formats_and_tamper(prepared, tmp_path):
    first = export_review(prepared, tmp_path / "one")
    second = export_review(prepared, tmp_path / "two")
    assert first == second
    assert verify_review(tmp_path / "one")["verified"]
    assert (tmp_path / "one/owner-review-package.zip").read_bytes() == (
        tmp_path / "two/owner-review-package.zip"
    ).read_bytes()
    (tmp_path / "one/batch-01.md").write_text("truncated", encoding="utf8")
    with pytest.raises(ValueError, match="review_file_hash"):
        verify_review(tmp_path / "one")


def test_untrusted_source_id_cannot_escape_portable_directory(prepared, tmp_path):
    raw = prepared.model_dump(mode="json")
    sid = "../../outside' onclick='bad"
    raw["materials"][0]["source"]["id"] = sid
    raw["cases"][0]["task"]["source_ids"] = [sid]
    group = raw["cases"][0]["groups"][0]
    group["alternatives"][0][0]["source_id"] = sid
    raw["cases"][0]["gold"]["evidence_refs"] = [digest(group)]
    data, _ = validate_preparation(raw)
    export_review(data, tmp_path / "review")
    assert not (tmp_path / "outside").exists()
    assert all(p.name.startswith("source-") for p in (tmp_path / "review/sources").iterdir())
    assert "href='sources/../../" not in (tmp_path / "review/owner-review.html").read_text(encoding="utf8")


def test_actual_cli_import_twice_and_core_export_on_synthetic_only(prepared):
    root = Path(__file__).resolve().parents[1]
    directory = root / ".runtime/evaluation/recovery-20261015" / ("synthetic-cli-" + uuid4().hex)
    directory.mkdir(parents=True)
    (directory / "fixture.json").write_bytes(canonical(prepared))
    (directory / "fixture.admission.json").write_bytes(
        canonical(
            dict(custody="DEVELOPMENT_EXPOSED", dataset_filename="fixture.json", sha256=digest(prepared))
        )
    )
    proof = directory / "SYNTHETIC_ONLY.txt"
    proof.write_bytes(PROOF)
    value = decision(prepared, source_record=str(proof))
    (directory / "SYNTHETIC-decisions.json").write_bytes(canonical([value]))
    command = [
        sys.executable,
        "scripts/evaluation_dataset_recovery.py",
        "import",
        "--dataset",
        str(directory / "fixture.json"),
        "--decisions",
        str(directory / "SYNTHETIC-decisions.json"),
        "--output",
        str(directory / "events"),
    ]
    env = {
        **os.environ,
        "DEEPSEEK_API_KEY": "",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PYTHONIOENCODING": "utf8",
    }
    first = subprocess.run(command, cwd=root, env=env, capture_output=True, check=True, timeout=30)
    second = subprocess.run(command, cwd=root, env=env, capture_output=True, check=True, timeout=30)
    assert first.stdout == second.stdout and json.loads(first.stdout)["events"] == 1
    export = subprocess.run(
        [
            sys.executable,
            "scripts/evaluation_dataset_recovery.py",
            "core",
            "--dataset",
            str(directory / "fixture.json"),
            "--output",
            str(directory / "core"),
        ],
        cwd=root,
        env=env,
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert b"NOT_AUTHORIZED" in export.stdout
    assert json.loads((directory / "core/core-dataset.json").read_bytes())["tasks"][0]["id"] == "case-1"
