"""Project bound A1 Core scores into the existing authenticated read-only workspace."""

import argparse
import json
from pathlib import Path

from evaluation_a1 import CASES, RUN, plan
from evaluation_e4bc import load
from evaluation_e5b import Store

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.core import MetricDefinition
from citeweave.evaluation.foundation.development_projection import (
    DevelopmentAIView,
    DevelopmentDiagnosticView,
    DevelopmentLabelView,
)
from citeweave.evaluation.foundation.workspace import (
    CalibrationView,
    EvidenceView,
    TaskView,
    TraceView,
    WorkspaceSnapshot,
)
from citeweave.settings import settings


def ref(identity, value):
    return ArtifactRef(id=identity, version="1-a1", sha256=digest(value))


def project(root, output):
    if output.exists():
        raise ValueError("a1_fresh_projection_required")
    bindings = {b["document_version_id"]: b["source"] for b in load(root / "bindings.json")}
    configuration = load(root / "configuration.json")
    rows, definitions, statuses = [], [], {}
    for identity, category, goal, sources, aspects in CASES:
        raw = load(root / ("agent-" + identity + ".json"))
        view = raw.get("view")
        evaluated = load(root / ("evaluation-" + identity + ".json")) if view else None
        lifecycle = raw["status"]
        state = (
            "ACCEPTED"
            if lifecycle in {"COMPLETED", "REFUSED"}
            else "UNKNOWN"
            if lifecycle == "UNKNOWN"
            else "NOT_RUN"
            if lifecycle == "NOT_RUN"
            else "FAILED"
        )
        statuses[state] = statuses.get(state, 0) + 1
        score = evaluated["score_revision"] if evaluated else None
        observation = evaluated["input"] if evaluated else None
        definitions = evaluated["definitions"] if evaluated else definitions
        trace = view["trace"] if view else []
        evidence = []
        for citation in view["citations"] if view else []:
            span = citation["span"]
            version = span["scope"]["revision_id"]
            evidence.append(
                EvidenceView(
                    source_id=bindings[version]["id"],
                    source_version=bindings[version]["version"],
                    document_version_id=version,
                    block_id=span["block_id"],
                    start=span["start_offset"],
                    end=span["end_offset"],
                    sha256=span["quote_sha256"],
                )
            )
        notes = [
            "Human0; Core A4 MISSING; AI provisional, not semantic certification.",
            "Independent ceiling: 8 tasks /30 physical requests /3 CNY; no UNKNOWN reissue.",
            "Necessary aspects: " + "; ".join(aspects),
            "Actual final answer: " + ((view or {}).get("final_answer") or "MISSING"),
        ]
        ai = None
        if (root / ("ai-assessment-" + identity + ".json")).exists():
            assessment = load(root / ("ai-assessment-" + identity + ".json"))
            labels = []
            for metric, verdict in assessment["final_quality"].items():
                if metric != "human":
                    labels.append(
                        DevelopmentLabelView(
                            metric=metric,
                            item_id=identity,
                            verdict=verdict
                            if verdict in {"PASS", "FAIL"}
                            else "UNCERTAIN"
                            if verdict == "PARTIAL"
                            else "PENDING",
                            rationale=assessment["rationale"],
                        )
                    )
            ai = DevelopmentAIView(
                plan=ref("a1-assessment-" + identity, assessment),
                labels=tuple(labels),
                limitations=(
                    "AI provisional only; Human0/Core A4 MISSING.",
                    "Missing finals or contexts never count as semantic success.",
                ),
            )
            notes.append(assessment["rationale"])
        rows.append(
            TaskView(
                id="a1-" + identity,
                family="a1-" + identity,
                kind="AGENT",
                question=goal,
                dimensions=(category, "AUTONOMOUS_GOAL_NO_TOOL_STEPS"),
                source_clusters=sources,
                difficulty="development",
                execution_status=state,
                evidence_level="REAL_DEVELOPMENT",
                gold_status="PROVISIONAL",
                output_available=bool((view or {}).get("final_answer")),
                execution=ArtifactRef.model_validate(observation["execution"]) if observation else None,
                score_revision=ArtifactRef(id=score["id"], version=score["version"], sha256=digest(score))
                if score
                else None,
                rubric=ArtifactRef.model_validate(score["rubric"]) if score else None,
                scores=tuple(score["scores"]) if score else (),
                failure_categories=tuple(filter(None, ((view or {}).get("error_code"),))),
                trace=(
                    TraceView(
                        stage="native full trace bound in five-format review",
                        complete=lifecycle not in {"UNKNOWN", "NOT_RUN"},
                        candidate_count=sum(e["kind"] == "tool_result" for e in trace),
                        necessary_groups=aspects,
                        trace_sha256=digest(trace),
                    ),
                ),
                evidence=tuple(evidence),
                elapsed_ms=raw.get("elapsed_ms"),
                estimated_cny=sum(float(p["estimated_yuan"] or 0) for p in view["provider"])
                if view
                else None,
                provider_calls=len(view["provider"]) if view else 0,
                task=ArtifactRef.model_validate(score["task"]) if score else None,
                dataset=ref(plan()["id"], plan()),
                experiment=ref("a1-experiment", load(root / "summary.json")),
                development=DevelopmentDiagnosticView(
                    source_commit=raw["source_commit"],
                    configuration=ref("a1-configuration", configuration),
                    result_kind=lifecycle,
                    root_causes=tuple(filter(None, ((view or {}).get("error_code"),))),
                    repair_candidate="No product strategy change; assess independent task evidence first",
                    context_budget=tuple(
                        dict(
                            step=e["step"],
                            actual_wire_bytes=len(e["wire_body"].encode("utf8")),
                            reserved_input_tokens=e["reserved_input_tokens"],
                        )
                        for e in trace
                        if e["kind"] == "model_request"
                    ),
                    ai_review=ai,
                    blank_human_form_json=json.dumps(
                        load(root / ("blank-owner-form-" + identity + ".json")), ensure_ascii=False
                    ),
                    notes=tuple(notes),
                ),
            )
        )
    snapshot = WorkspaceSnapshot(
        workspace_id=settings().workspace_id,
        id="a1-autonomous-workspace",
        version="1",
        dataset=ref(plan()["id"], plan()),
        experiment=ref("a1-experiment", load(root / "summary.json")),
        real_planned=8,
        real_families=8,
        real_statuses=statuses,
        scientific_status="PROVISIONAL_DIAGNOSTICS_ONLY",
        tasks=tuple(rows),
        comparisons=(),
        metrics=tuple(MetricDefinition.model_validate(d) for d in definitions),
        calibration=CalibrationView(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            status="NOT_MEASURED",
            protocol=ref("a1-no-human-no-calibration", {"human": 0}),
            blind_queue=(),
        ),
    )
    Store(output).write("workspace", snapshot)
    print("A1_WORKSPACE_PROJECTED", len(rows), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--output", type=Path, default=RUN / "projection-01")
    args = p.parse_args()
    project(args.attempt, args.output)
