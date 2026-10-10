"""Development projection over the existing Core, RAG scoring and review workflow."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "scripts"))
import evaluation_e4bc_projection as existing
from evaluation_e4a import answer_form, page
from evaluation_e4bc import ORDER, load, write

from citeweave.evaluation.foundation.component_observation import ComponentTrace
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Rubric, Score, digest
from citeweave.evaluation.foundation.core import (
    regrade,
    save_revision,
)
from citeweave.evaluation.foundation.e1b_reporting import diagnostic_stage_report
from citeweave.evaluation.foundation.e2_regrading import RAG_RULE_NAMES
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.expert_projection import (
    AnswerEvidenceView,
    AnswerReviewView,
    CampaignView,
)
from citeweave.evaluation.foundation.gold_workflow import ReviewPacket
from citeweave.evaluation.foundation.hybrid import SEMANTIC_LAYERS, semantic_vector
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.workspace import ComparisonView, TraceView, WorkspaceSnapshot
from citeweave.evaluation.metrics import ranking_metrics
from citeweave.evaluation.telecom_dataset import SupportGroup
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e3/recovery-20261010"
PILOT = RUN / "pilot-04"
PREPARED = ROOT / ".runtime/evaluation/e3/e4bc-20261010/review-03"
CONTROL = "dev-context-budget-rejection"
PREFIX = "recovery-"
BASE_SNAPSHOT = ROOT / ".runtime/evaluation/e3/e4bc-20261010/projection-04/workspace.json"
existing.SCORER = "1-development-recovery"


class RecoveryArchive(existing.PilotArchive):
    def __init__(self):
        self.root = PILOT
        self.receipt_manifest = load(PILOT / "manifest.json")
        self.dataset = Dataset.model_validate(self.receipt_manifest["dataset"])
        self.tasks = {t.id: t for t in self.dataset.tasks}
        self.packets = {
            t: ReviewPacket.model_validate(load(PREPARED / t / "packet.json"))
            for t in self.tasks
            if t != CONTROL
        }
        if CONTROL in self.tasks:
            base = self.packets[ORDER[0]]
            task = self.tasks[CONTROL]
            gold = base.proposed_gold.model_copy(
                update={"id": "development-control-gold", "version": "1-control", "task_id": CONTROL}
            )
            self.packets[CONTROL] = ReviewPacket.model_validate(
                base.model_copy(
                    update={
                        "id": "development-control-packet",
                        "task": task,
                        "proposed_gold": gold,
                        "previous_gold": None,
                        "revision_reason": None,
                    }
                ).model_dump(mode="json")
            )
        self.gold = {t: p.proposed_gold for t, p in self.packets.items()}
        self.records = {t: load(PILOT / ("execution-" + t + ".json")) for t in self.tasks}
        raw = load(ROOT / ".runtime/evaluation/e2/session-20261010/freeze-v2/manifest.json")
        old = {b["source"]["id"]: ProductEvidenceBinding.model_validate(b) for b in raw["bindings"]}
        current = {
            b["source"]["id"]: ProductEvidenceBinding.model_validate(b) for b in load(PILOT / "bindings.json")
        }
        self.manifest = {"bindings": load(PILOT / "bindings.json"), "groups": {}, "aspects": {}}
        self.rebindings = []
        for tid, p in self.packets.items():
            groups = p.groups
            for source in p.task.source_ids:
                groups = existing.rebind_groups(groups, old[source], current[source])
            if groups != p.groups:
                previous = artifact_ref(self.gold[tid])
                self.gold[tid] = self.gold[tid].model_copy(
                    update={
                        "version": self.gold[tid].version + "-recovery-bind1",
                        "evidence_refs": tuple(digest(g) for g in groups),
                    }
                )
                self.rebindings.append(
                    {
                        "task": tid,
                        "previous_gold": previous.model_dump(mode="json"),
                        "current_gold": artifact_ref(self.gold[tid]).model_dump(mode="json"),
                        "invariant": "All source/parser/block/geometry/text/offsets equal excluding UUID scope; Development only",
                    }
                )
            self.manifest["groups"][tid] = [g.model_dump(mode="json") for g in groups]
            self.manifest["aspects"][tid] = [a.model_dump(mode="json") for a in p.aspects]
        for tid, row in self.records.items():
            if row["status"] not in {"NOT_RUN", "SKIPPED_BY_DEPENDENCY"}:
                if (
                    row["task_sha256"] != digest(self.tasks[tid])
                    or row["dataset_sha256"] != digest(self.dataset)
                    or row["bindings_sha256"] != digest(self.manifest["bindings"])
                ):
                    raise ValueError("recovery_execution_identity_conflict")

    def observation(self, identity):
        row = self.records[identity]
        if row["status"] == "SKIPPED_BY_DEPENDENCY":
            self.records[identity] = {**row, "status": "NOT_RUN"}
        try:
            result = super().observation(identity)
        finally:
            self.records[identity] = row
        return result.model_copy(
            update={
                "execution": ArtifactRef(
                    id=PREFIX + identity, version="1", sha256=digest(self.records[identity])
                ),
                "environment": result.environment.model_copy(update={"id": "development-recovery-documents"}),
            }
        )


def definitions(scores):
    return tuple(
        d.model_copy(
            update={
                "implementation_sha256": digest(
                    (d.implementation_sha256, hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
                )
            }
        )
        for d in existing.metric_definitions(scores)
    )


def ablation_report(a, out):
    rows = []
    for tid in a.tasks:
        if tid == CONTROL:
            continue
        bindings = tuple(
            ProductEvidenceBinding.model_validate(b)
            for b in a.manifest["bindings"]
            if b["source"]["id"] in a.tasks[tid].source_ids
        )
        resolver = EvidenceResolver(
            bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id, require_ready=False
        )
        groups = tuple(SupportGroup.model_validate(g) for g in a.manifest["groups"][tid])
        aspects = a.packets[tid].aspects
        results = {}
        continuation = (PILOT / "ablation-after").exists()
        for key in ("before", "after") if continuation else ("20", "60"):
            pool = 60 if continuation else int(key)
            path = (
                PILOT / ("ablation-" + key) / f"ablation-60-{tid}.json"
                if continuation
                else PILOT / f"ablation-{pool}-{tid}.json"
            )
            record = load(path)
            trace = ComponentTrace.model_validate(record["trace"])
            diag = diagnostic_stage_report(
                trace, resolver, groups, aspects, gold_ref=artifact_ref(a.gold[tid]).sha256
            )
            witness = {
                key.span_id
                for g in groups
                for alt in g.alternatives
                for r in alt
                for key in resolver.resolve(r).witnesses
            }
            rrf = next(s for s in trace.stages if s.stage == "rrf")
            relevant = {c.candidate_id for c in rrf.candidates if witness & set(c.evidence_ids)}
            recall = ranking_metrics([c.candidate_id for c in rrf.candidates], relevant, pool)
            actual_bge = [c for c in record["local_model_calls"] if c["route"] == "/rerank"]
            results[key] = {
                "trace_sha256": digest(trace),
                "elapsed_ms": record["elapsed_ms"],
                "pack_chars": record["material"]["pack"]["serialized_chars"],
                "pack_utf8_bytes": len(record["material"]["pack"]["prompt_json"].encode()),
                "bge_pairs": sum(len(c["request"]["texts"]) for c in actual_bge),
                "bge_batch_sizes": [len(c["request"]["texts"]) for c in actual_bge],
                "finite_candidate_recall_at_pool": recall["recall"],
                "stages": diag["stages"],
                "findings": diag["findings"],
            }
        rows.append(
            {
                "task_id": tid,
                "gold": artifact_ref(a.gold[tid]).model_dump(mode="json"),
                "results": results,
                "comparison": "SAME_PHYSICAL_SNAPSHOT_AND_FINITE_REFERENCE_STANDARD",
                "semantic_certification": "PENDING",
            }
        )
    report = {
        "status": "DEVELOPMENT_REFERENCE_GOLD",
        "planned": len(rows),
        "rows": rows,
        "limitation": "Finite declared ranges, single paired retrieval observation per configuration, latency includes local scheduling; no Human semantic benchmark or independent sampling.",
    }
    write(out / "ablation-comparison.json", report)
    return report


def project(out):
    out = Path(out)
    out.mkdir()
    a = RecoveryArchive()
    snapshot = WorkspaceSnapshot.model_validate(load(BASE_SNAPSHOT))
    universal = existing.scores_version(
        tuple(
            Score(
                metric_id=n,
                revision="1",
                status="MISSING",
                unit="ratio",
                method="HUMAN" if n in SEMANTIC_LAYERS else "RULE",
            )
            for n in (*RAG_RULE_NAMES, *SEMANTIC_LAYERS)
        )
    )
    rubric = Rubric(
        id="evaluation-development-" + PREFIX.rstrip("-") + "-rubric",
        version="1",
        metric_refs=tuple(artifact_ref(d) for d in definitions(universal)),
        critical_errors=("context_support", "source_attribution"),
        review_policy=existing.core_rubric().review_policy,
    )
    write(out / "rubric.json", rubric)
    write(out / "source-rebinding.json", a.rebindings)
    report = ablation_report(a, out)
    metric_defs = {}
    rows = []
    store = ArtifactStore(out / "scores")
    plans = []
    queue = list(snapshot.calibration.blind_queue)
    for tid in a.receipt_manifest["order"]:
        observation = a.observation(tid)
        row = a.records[tid]
        packet = existing.current_packet(a, tid, rubric)
        directory = out / tid
        directory.mkdir()
        write(directory / "packet.json", packet)
        plan = existing.review_plan(a, tid, rubric, out, packet) if row["accepted"] else None
        if plan:
            # Existing exact review/Gold/rubric/segmentation contract; distinct plan identity.
            plan = plan.model_copy(update={"id": PREFIX + tid + "-review"})
            # Save a new exact plan and regenerate its blind request; previous proposal retained.
            write(out / ("review-plan-final-" + tid + ".json"), plan)
            write(out / ("human-form-final-" + tid + ".json"), answer_form(plan))
            write(out / ("judge-request-final-" + tid + ".json"), existing.blind_judge_request(plan, rubric))
            plans.append({"task_id": tid, "plan": artifact_ref(plan).model_dump(mode="json")})
            observation = observation.model_copy(
                update={
                    "materials": {
                        "review_plan": artifact_ref(plan),
                        **{
                            "review_" + n: getattr(plan.judge_input, n)
                            for n in ("output", "evidence", "segmentation")
                        },
                    }
                }
            )
        rules = tuple(
            s.model_copy(update={"status": "N/A", "reason": "empty_positive_denominator_not_absence_proof"})
            if row["accepted"]
            and s.denominator == 0
            and ("coverage" in s.metric_id or "at_20" in s.metric_id)
            else s
            for s in a.rag_scores(a.observation(tid))
        )
        semantic = (
            semantic_vector(plan)
            if plan
            else tuple(
                Score(
                    metric_id=n,
                    revision="1",
                    status="MISSING",
                    unit="ratio",
                    method="HUMAN",
                    reason="actual_answer_or_human_labels_missing",
                )
                for n in SEMANTIC_LAYERS
            )
        )
        scores = existing.scores_version((*rules, *semantic))
        defs = definitions(scores)
        revision = regrade(
            observation,
            rubric=artifact_ref(rubric),
            definitions=defs,
            evaluator=lambda _: scores,
            identity=PREFIX + tid,
            version="1",
            reason="New Development execution; fixed finite ranges; formal Human semantics missing",
        )
        save_revision(store, revision)
        write(out / ("input-" + tid + ".json"), observation)
        for d in defs:
            metric_defs[(d.id, d.version)] = d
        diagnostic = a.stage_diagnostic(tid) if row.get("component_traces") else None
        if diagnostic:
            write(out / ("diagnostic-" + tid + ".json"), diagnostic)
        traces = []
        failures = []
        for stage in (row.get("component_traces") or [{}])[0].get("stages", []):
            known = diagnostic["stages"][stage["stage"]]
            lost = tuple(
                g
                for edge in diagnostic["edges"]
                if edge["downstream"] == stage["stage"]
                for g in edge["lost_groups"] or ()
            )
            if lost:
                failures.append(stage["stage"].upper() + "_FINITE_GROUP_LOSS")
            traces.append(
                TraceView(
                    stage=stage["stage"],
                    complete=stage["complete"],
                    candidate_count=len(stage["candidates"]),
                    necessary_groups=tuple(known["covered_groups"] or ()),
                    lost_groups=lost,
                    trace_sha256=digest(row["component_traces"][0]),
                )
            )
        if row["status"] != "ACCEPTED":
            failures.append(
                row["status"] + "_" + (row.get("error_code") or row.get("reason") or "UNCLASSIFIED")
            )
        for budget in row.get("context_budget", []):
            traces.append(
                TraceView(
                    stage="context_budget:" + json.dumps(budget, separators=(",", ":")),
                    complete=True,
                    candidate_count=0,
                    trace_sha256=digest(budget),
                )
            )
        reference = next(t for t in snapshot.tasks if t.id == (ORDER[0] if tid == CONTROL else tid))
        costs = [p.get("estimated_yuan") for p in row.get("provider_durable", {}).get("phases", ())]
        review = (
            AnswerReviewView(
                plan=artifact_ref(plan),
                claims=plan.judge_input.planned_claims,
                dependence_groups={tid: tuple(plan.judge_input.planned_claims)},
                candidate_output=plan.judge_input.candidate_output,
                actual_context=tuple(
                    AnswerEvidenceView.model_validate(e) for e in plan.judge_input.authorized_excerpts
                ),
            )
            if plan
            else None
        )
        view = reference.model_copy(
            update={
                "id": PREFIX + tid,
                "task": task_ref(a.tasks[tid]),
                "dataset": artifact_ref(a.dataset),
                "experiment": ArtifactRef(
                    id=a.receipt_manifest["id"], version="1", sha256=digest(a.receipt_manifest)
                ),
                "question": a.tasks[tid].question,
                "execution_status": row["status"],
                "gold_status": "DEVELOPMENT_REFERENCE_GOLD",
                "output_available": row["accepted"],
                "execution": observation.execution
                if row["status"] not in {"NOT_RUN", "SKIPPED_BY_DEPENDENCY"}
                else None,
                "score_revision": artifact_ref(revision),
                "rubric": artifact_ref(rubric),
                "gold": observation.gold,
                "score_gold": observation.gold,
                "scores": revision.scores,
                "failure_categories": tuple(failures),
                "trace": tuple(traces),
                "evidence": (),
                "provider_calls": existing.dispatched_calls(row),
                "estimated_cny": sum(float(c) for c in costs)
                if costs and all(c is not None for c in costs)
                else None,
                "elapsed_ms": row.get("elapsed_ms"),
                "answer_review": review,
                "provisional": (),
                "review_imports": (),
            }
        )
        rows.append(view)
        if plan:
            queue.append(view.id)
    summary = load(PILOT / "pilot-summary.json")
    counts = Counter(r["status"] for r in a.records.values())
    campaign = CampaignView(
        id=a.receipt_manifest["id"],
        manifest=ArtifactRef(id=a.receipt_manifest["id"], version="1", sha256=digest(a.receipt_manifest)),
        status="DEVELOPMENT_EXECUTION_COMPLETE",
        planned=len(a.records),
        accepted=counts["ACCEPTED"],
        unknown=counts["UNKNOWN"],
        failed=counts["FAILED"],
        not_run=counts["NOT_RUN"] + counts["SKIPPED_BY_DEPENDENCY"],
        provider_calls=sum(existing.dispatched_calls(r) for r in a.records.values()),
        estimated_cny=sum(r.estimated_cny or 0 for r in rows),
        reserved_cny=float(summary["budget"]["reserved_yuan"]),
        blocks=tuple(
            r["task_id"] + ":" + r["status"] for r in a.records.values() if r["status"] != "ACCEPTED"
        ),
    )
    comparisons = (
        *snapshot.comparisons,
        ComparisonView(
            id=PREFIX + "controlled-finite-ranges",
            baseline=ArtifactRef(
                id="baseline-policy",
                version="1",
                sha256=digest(
                    [r["results"]["before" if "before" in r["results"] else "20"] for r in report["rows"]]
                ),
            ),
            candidate=ArtifactRef(
                id="candidate-policy",
                version="1",
                sha256=digest(
                    [r["results"]["after" if "after" in r["results"] else "60"] for r in report["rows"]]
                ),
            ),
            planned=len(report["rows"]),
            common=len(report["rows"]),
            compatible=len(report["rows"]),
            measured_pairs=sum(bool(a.manifest["groups"][r["task_id"]]) for r in report["rows"]),
            reason="Same source snapshot/questions/Gold finite ranges; nonempty positive-group pairs only; no certified semantic paired outputs. RRF ranking unchanged; pool/Pack retention and latency measured.",
        ),
    )
    final = snapshot.model_copy(
        update={
            "id": PREFIX + "workspace",
            "version": "1",
            "tasks": (*snapshot.tasks, *rows),
            "campaigns": (*snapshot.campaigns, campaign),
            "comparisons": comparisons,
            "metrics": (*snapshot.metrics, *metric_defs.values()),
            "calibration": snapshot.calibration.model_copy(update={"blind_queue": tuple(queue)}),
        }
    )
    final = WorkspaceSnapshot.model_validate(final.model_dump(mode="json"))
    write(out / "workspace.json", final)
    write(
        out / "report.json",
        {
            "campaign": campaign.model_dump(mode="json"),
            "plans": plans,
            "human_gold": 0,
            "human_labels": 0,
            "judge_calibration": "PENDING",
            "failures_retained": True,
        },
    )
    body = "<p>DEVELOPMENT_REFERENCE_GOLD · Human0 · certification PENDING. Historical E2 and E4BC remain frozen.</p>"
    for row in rows:
        tid = row.task.id
        body += "<article><h2>" + escape(tid) + "</h2><p>" + escape(row.execution_status) + "</p>"
        if row.answer_review:
            body += f"<a href='answer-review-{tid}.html'>Actual answer/source/context</a> · <a href='human-form-final-{tid}.json'>Bound blank Human form</a> · <a href='judge-request-final-{tid}.json'>Blind exploratory Judge request</a>"
        body += "</article>"
    (out / "owner-review.html").write_text(page("Development Recovery actual review", body), encoding="utf8")
    print(
        json.dumps(
            {"rows": len(final.tasks), "campaign": campaign.model_dump(mode="json"), "plans": len(plans)}
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", type=Path, default=PILOT)
    parser.add_argument("--snapshot", type=Path, default=BASE_SNAPSHOT)
    parser.add_argument("--prefix", default=PREFIX)
    args = parser.parse_args()
    PILOT, BASE_SNAPSHOT, PREFIX = args.pilot, args.snapshot, args.prefix
    existing.SCORER = "2-development-continuation" if PREFIX != "recovery-" else "1-development-recovery"
    project(args.output)
