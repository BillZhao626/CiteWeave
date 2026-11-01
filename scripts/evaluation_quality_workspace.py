"""Build a fresh read-only quality projection from explicitly selected local receipts."""

import argparse
import json
from pathlib import Path

from citeweave.evaluation.foundation.contracts import ArtifactRef, canonical, digest
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.quality_archive_adapter import (
    ArchiveReader,
    actual_materials,
    actual_output,
    byte_hash,
    core_projection,
    evidence_rows,
    json_text,
    registered_model_identity,
    verify_counts,
)
from citeweave.evaluation.foundation.quality_workspace import (
    QualityBatchView,
    QualityTaskDetail,
    QualityWorkspaceView,
    compare_quality_batches,
)
from citeweave.evaluation.foundation.workspace import CalibrationView, WorkspaceSnapshot
from citeweave.settings import ROOT, settings


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = canonical(value)
    with path.open("xb") as file:
        file.write(payload)
    return ArtifactRef(id=path.stem, version=byte_hash(payload)[:16], sha256=byte_hash(payload))


def normalize_cases(summary, instance=None):
    rows = []
    for original in summary.get("cases", [summary]):
        row = dict(original)
        row["aspects"] = original.get("aspects", original.get("aspect_statuses", {}))
        row["actual_record"] = original.get("actual_record", original.get("record"))
        row["original_question"] = original.get("original_question", original.get("actual_question"))
        row["runtime_status"] = original.get("runtime_status", original.get("runtime"))
        row["instance"] = original.get("instance", instance)
        rows.append(row)
    return rows


def validate_owner(owner, case, raw, record_ref):
    output = actual_output(raw, case)
    run_ids = {t.get("run_id") for t in raw.get("turns", [])}
    if (
        owner["case_id"] != case["case_id"]
        or owner["run_id"] not in run_ids
        or owner["actual_record_sha256"] != record_ref.sha256
        or owner["actual_answer_sha256"] != byte_hash(output.encode("utf8"))
    ):
        raise ValueError("quality_owner_decision_identity_mismatch")


def build(root, output, *, additional_assessments=()):
    reader = ArchiveReader(root)
    dataset = reader.read("candidate/dataset.json")
    gold = {c["task"]["id"]: c for c in dataset["cases"]}
    owner = reader.read("quality54/human-decisions/mss-owner-20261024.json")
    batches = []
    definitions = ()
    plans = [
        ("quality42", "quality42/baseline.json", "develop-42-quality-recovery-full33"),
        ("quality50", "quality50/baseline.json", "develop-50-bounded-parent-full33"),
        ("quality54", "quality54/a12-assessment.json", None),
    ]
    for path in additional_assessments:
        value = reader.read(path)
        if value.get("assessment") != "AI_PROVISIONAL_NOT_HUMAN_NOT_INDEPENDENT_TEST":
            raise ValueError("quality_additional_assessment_authority_invalid")
        phase = value["phase"]
        if not isinstance(phase, str) or not phase.replace("-", "").isalnum():
            raise ValueError("quality_additional_phase_invalid")
        if phase in {p[0] for p in plans}:
            raise ValueError("quality_duplicate_additional_phase")
        plans.append((phase, path, phase))
    for batch_id, assessment_path, phase in plans:
        assessment = reader.read(assessment_path)
        cases = normalize_cases(assessment)
        manifest = reader.read(phase + "-generation/manifest.json") if phase else None
        if batch_id == "quality54":
            a3 = reader.read("quality54/a3-assessment.json")
            cases += normalize_cases(a3, "A3")
            counts = a3["aggregate_a123"]
            assessment_ref = ArtifactRef(
                id="quality54-a123-assessments",
                version="1",
                sha256=digest(
                    [
                        reader.ref(assessment_path, assessment).model_dump(mode="json"),
                        reader.ref("quality54/a3-assessment.json", a3).model_dump(mode="json"),
                    ]
                ),
            )
        else:
            counts = assessment
            assessment_ref = reader.ref(assessment_path, assessment)
            plans = {c["case_id"]: c for c in manifest["planned"]}
            if set(plans) != {c["case_id"] for c in cases} or len(plans) != len(cases):
                raise ValueError("quality_original_manifest_plan_mismatch")
            if manifest["dataset_bytes_sha256"] != reader.hashes["candidate/dataset.json"]:
                raise ValueError("quality_original_dataset_identity_mismatch")
        verify_counts(cases, counts)
        tasks, actual_heads, actual_models = [], set(), set()
        for case in cases:
            cid = case["case_id"]
            task_id = (case["instance"].lower() + "-" if case.get("instance") else "") + cid
            record = case["actual_record"].replace("\\", "/")
            raw = reader.read(record)
            ref = reader.ref(record, raw)
            case_manifest = reader.read(Path(record).parts[0] + "/manifest.json")
            expected_head = case.get("source_head", assessment["source_head"])
            if case_manifest["head"] != expected_head:
                raise ValueError("quality_original_source_head_mismatch")
            actual_heads.add(case_manifest["head"])
            actual_models.add(registered_model_identity(case_manifest))
            if raw["case_id"] != cid:
                raise ValueError("quality_raw_case_identity_mismatch")
            if manifest and raw["input"]["model_input"] != plans[cid]["model_input"]:
                raise ValueError("quality_original_registered_input_mismatch")
            g = gold[cid]
            question = case["original_question"] or g["task"]["question"]
            if question != g["task"]["question"] or raw["input"]["model_input"]["question"] != question:
                raise ValueError("quality_original_question_mismatch")
            if set(case["aspects"]) != {a["aspect_id"] for a in g["aspects"]}:
                raise ValueError("quality_original_aspect_membership_mismatch")
            answer = actual_output(raw, case)
            inputs, contexts, trace = actual_materials(raw, reader, record)
            observation, score, definitions = core_projection(
                g["task"], g["gold"], raw, answer, batch_id=batch_id, task_id=task_id, record_ref=ref
            )
            save(output / "core" / batch_id / (task_id + "-input.json"), observation)
            save(output / "core" / batch_id / (task_id + "-score.json"), score)
            decision = None
            if batch_id == "quality54" and case.get("instance") == "A1" and cid == owner["case_id"]:
                validate_owner(owner, case, raw, ref)
                decision = json_text(owner)
            descriptions = {a["aspect_id"]: a["description"] for a in g["aspects"]}
            aspects = []
            for key, value in case["aspects"].items():
                aspects.append(
                    dict(
                        id=key,
                        text=descriptions[key],
                        status=value["status"] if isinstance(value, dict) else value,
                        reason=value.get("reason", "") if isinstance(value, dict) else case["reason"],
                    )
                )
            detail = QualityTaskDetail(
                id=task_id,
                batch_id=batch_id,
                case_id=cid,
                question=question,
                history_json=json_text(
                    dict(
                        original_history=case.get("original_history", g.get("history", [])),
                        actual_turns=case.get("actual_turns", []),
                    )
                ),
                actual_answer=answer,
                aspects=aspects,
                evidence=evidence_rows(raw),
                actual_context_json=contexts,
                actual_input_json=inputs,
                trace=trace,
                earliest_failure=case.get("earliest_failing_stage", case.get("earliest_failure")),
                reason=case["reason"],
                owner_decisions_json=decision,
                core_score=artifact_ref(score),
                core_scores=score.scores,
                limitations=(
                    "AI_PROVISIONAL_NONBLIND_NOT_HUMAN; formal Core semantic scores MISSING",
                    "Original complete task denominator retained; previous turns are not a missing final answer",
                    "Only recorded actual Context and selected Trace fields; provider response bodies excluded",
                    "Claim groups are historical reviewer units, not a comparable atomic Human census",
                ),
            )
            detail_ref = save(output / "quality" / batch_id / (task_id + ".json"), detail)
            legal = raw["status"] in {"ACCEPTED", "COMPLETED"} and answer is not None
            tasks.append(
                dict(
                    id=task_id,
                    case_id=cid,
                    verdict=case["verdict"],
                    runtime_status=case["runtime_status"],
                    legal_terminal=legal,
                    detail=detail_ref,
                )
            )
        claim = assessment.get("key_claim_support", {})
        batch = QualityBatchView(
            id=batch_id,
            scope="FULL_COHORT" if manifest else "PARTIAL_EXPERIMENT",
            assessment=assessment_ref,
            source_heads=tuple(sorted(actual_heads)),
            score_version=digest(
                {k: manifest[k] for k in ("rubric_sha256", "quality_protocol_sha256", "scoring")}
            )
            if manifest
            else "quality54-partial-ai-v1",
            model_identity=" / ".join(sorted(actual_models)),
            configuration_identity=digest(
                {
                    "configuration_ref": manifest["configuration_ref"],
                    "arm_configuration": manifest["arm_configuration"],
                }
            )
            if manifest
            else None,
            gold_identity=digest([c["gold"] for c in dataset["cases"]]),
            dataset_identity=reader.hashes["candidate/dataset.json"],
            planned=len(cases),
            task_counts=counts["task_counts"],
            aspect_counts=counts["aspect_counts"],
            aspect_denominator=counts["aspect_denominator"],
            legal_terminals=sum(t["legal_terminal"] for t in tasks),
            final_answers=sum(t["legal_terminal"] for t in tasks),
            missing_assessments=0,
            human_status="HUMAN_PENDING; MSS one Owner task decision separately bound"
            if not manifest
            else "HUMAN_PENDING",
            judge_status="NOT_RUN_FOR_THIS_COHORT; historical Judge calibration UNCALIBRATED",
            claim_support=dict(
                counts=claim.get("counts", {}),
                denominator=claim.get("denominator"),
                scope=claim.get("scope", "Partial listed findings only; full semantic census NOT_ASSESSED"),
            ),
            serious_error_count=len(assessment["ai_serious_error_cases"])
            if "ai_serious_error_cases" in assessment
            else assessment.get("serious_error_count"),
            tasks=tasks,
        )
        expected_legal = counts.get("legal_terminal_count", counts.get("legal_terminal"))
        if batch.legal_terminals != expected_legal:
            raise ValueError("quality_original_legal_terminal_mismatch")
        batches.append(batch)
    quality = QualityWorkspaceView(
        batches=batches,
        comparisons=tuple(compare_quality_batches(batches[0], batch) for batch in batches[1:]),
    )
    protocol = dict(
        id="quality-archive-custody", version="1", statement="Human pending; no authority inferred"
    )
    projection_version = digest(quality)[:16]
    snapshot = WorkspaceSnapshot(
        workspace_id=settings().workspace_id,
        id="quality-archive-workspace",
        version=projection_version,
        dataset=ArtifactRef(
            id=dataset["id"], version=dataset["version"], sha256=reader.hashes["candidate/dataset.json"]
        ),
        experiment=ArtifactRef(
            id="quality42-quality50-quality54-read-only", version=projection_version, sha256=digest(quality)
        ),
        real_planned=0,
        real_families=0,
        real_statuses={},
        scientific_status="PROVISIONAL_DIAGNOSTICS_ONLY",
        tasks=(),
        comparisons=(),
        calibration=CalibrationView(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            status="NOT_MEASURED",
            protocol=ArtifactRef(id=protocol["id"], version="1", sha256=digest(protocol)),
            blind_queue=(),
        ),
        metrics=definitions,
        quality=quality,
    )
    reader.verify_unchanged()
    save(output / "workspace.json", snapshot)
    save(
        output / "source-manifest.json",
        dict(
            revision="quality-archive-source-manifest-v1",
            files=reader.hashes,
            source_files_unchanged=True,
            provider_calls=0,
            human_labels_inferred=0,
            publication="LOCAL_ONLY",
        ),
    )
    save(output / "metrics.json", [x.model_dump(mode="json") for x in definitions])
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--additional-assessment",
        action="append",
        default=[],
        help="Explicit archive-relative append-only AI assessment; original plan/Gold/Run identities are rechecked",
    )
    args = parser.parse_args()
    output = args.output.absolute()
    allowed = (ROOT / ".runtime/evaluation/e3").resolve()
    if (
        output.exists()
        or not output.resolve().is_relative_to(allowed)
        or any(p.is_symlink() or p.is_junction() for p in (output, *output.parents))
    ):
        raise ValueError("fresh_ignored_quality_output_required")
    output.mkdir(parents=True)
    snapshot = build(args.archive, output, additional_assessments=args.additional_assessment)
    print(
        json.dumps(
            {
                "projection": str(output),
                "batches": {b.id: b.planned for b in snapshot.quality.batches},
                "provider_calls": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
