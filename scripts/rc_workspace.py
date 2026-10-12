"""Project actual RC receipts into existing read-only Evaluation Workspace."""

import json

from evaluation_e4bc import load
from evaluation_e5b import Store
from rc_readiness import CASES, RUN, plan

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.core import MetricDefinition
from citeweave.evaluation.foundation.development_projection import DevelopmentDiagnosticView
from citeweave.evaluation.foundation.workspace import (
    CalibrationView,
    EvidenceView,
    TaskView,
    TraceView,
    WorkspaceSnapshot,
)
from citeweave.settings import settings


def ref(name, value):
    return ArtifactRef(id=name, version="1-rc", sha256=digest(value))


def project():
    rows, states, definitions = [], {}, []
    for identity, category, goal, sources, aspects in CASES:
        amendment = RUN / ("amendment-" + identity + ".json")
        if amendment.exists():
            a = load(amendment)
            goal, sources, aspects = a["goal"], a["sources"], a["necessary_aspects"]
        root = RUN / ("actual-" + identity)
        path = root / ("agent-" + identity + ".json")
        raw = load(path if path.exists() else RUN / "unrun" / (identity + ".json"))
        view = raw.get("view")
        lifecycle = raw["status"]
        state = "ACCEPTED" if lifecycle in {"COMPLETED", "REFUSED"} else lifecycle
        states[state] = states.get(state, 0) + 1
        evaluated = load(root / ("evaluation-" + identity + ".json")) if view else None
        score = evaluated["score_revision"] if evaluated else None
        observation = evaluated["input"] if evaluated else None
        definitions = evaluated["definitions"] if evaluated else definitions
        trace = view["trace"] if view else []
        evidence = []
        bindings = (
            {b["document_version_id"]: b["source"] for b in load(root / "bindings.json")} if view else {}
        )
        for c in view["citations"] if view else []:
            span = c["span"]
            version = span["scope"]["revision_id"]
            source = bindings[version]
            evidence.append(
                EvidenceView(
                    source_id=source["id"],
                    source_version=source["version"],
                    document_version_id=version,
                    block_id=span["block_id"],
                    start=span["start_offset"],
                    end=span["end_offset"],
                    sha256=span["quote_sha256"],
                )
            )
        blank = dict(
            task_id=identity,
            execution_id=(view or {}).get("id"),
            receipt_sha256=digest(raw),
            reviewer=None,
            reviewed_at=None,
            independence=None,
            exposure=None,
            verdict=None,
            rationale=None,
            status="PENDING",
        )
        form = RUN / "blank-forms" / (identity + ".json")
        if not form.exists():
            Store(form.parent).write(identity, blank)
        rows.append(
            TaskView(
                id="rc-" + identity,
                family="rc-" + identity,
                kind="AGENT",
                question=goal,
                dimensions=(category,),
                source_clusters=tuple(sources),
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
                        stage="actual native Trace bound in same-receipt review",
                        complete=lifecycle not in {"UNKNOWN", "NOT_RUN"},
                        candidate_count=sum(e["kind"] == "tool_result" for e in trace),
                        necessary_groups=tuple(aspects),
                        trace_sha256=digest(trace),
                    ),
                ),
                evidence=tuple(evidence),
                elapsed_ms=raw.get("elapsed_ms"),
                estimated_cny=sum(float(p["estimated_yuan"] or 0) for p in view["provider"])
                if view
                else None,
                provider_calls=len(view["provider"]) if view else 0,
                development=DevelopmentDiagnosticView(
                    source_commit=raw.get("source_commit") or plan()["baseline"],
                    configuration=ref("rc-plan", plan()),
                    result_kind=lifecycle,
                    root_causes=tuple(filter(None, ((view or {}).get("error_code"),))),
                    repair_candidate="Read RC report; no automatic paid retry",
                    blank_human_form_json=json.dumps(blank, ensure_ascii=False),
                    notes=(
                        "Human0/Judge0; Core A4 MISSING. AI nonblind development only.",
                        "Independent ceiling6tasks/30physicalrequests/5CNY; immutable original failures.",
                        "Actual final: " + ((view or {}).get("final_answer") or "MISSING"),
                    ),
                ),
            )
        )
    snapshot = WorkspaceSnapshot(
        workspace_id=settings().workspace_id,
        id="rc-readiness-workspace",
        version="1",
        dataset=ref(plan()["id"], plan()),
        experiment=ref("rc-actual", load(RUN / "actual-metrics.json")),
        real_planned=6,
        real_families=6,
        real_statuses=states,
        scientific_status="PROVISIONAL_DIAGNOSTICS_ONLY",
        tasks=tuple(rows),
        comparisons=(),
        metrics=tuple(MetricDefinition.model_validate(d) for d in definitions),
        calibration=CalibrationView(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            status="NOT_MEASURED",
            protocol=ref("rc-no-human", {"human": 0}),
            blind_queue=(),
        ),
    )
    Store(RUN / "projection-02").write("workspace", snapshot)
    print("RC_WORKSPACE", len(rows), flush=True)


if __name__ == "__main__":
    project()
