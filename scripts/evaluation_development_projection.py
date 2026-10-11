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
from citeweave.evaluation.foundation.hybrid import SEMANTIC_LAYERS, ReviewPlan, semantic_vector
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.workspace import ComparisonView, TraceView, WorkspaceSnapshot
from citeweave.evaluation.metrics import ranking_metrics
from citeweave.evaluation.telecom_dataset import SupportGroup
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e3/recovery-20261010"
PILOT = RUN / "pilot-06"
PREPARED = ROOT / ".runtime/evaluation/e3/e4bc-20261010/review-03"
CONTROL = "dev-context-budget-rejection"
PREFIX = "recovery-"
ATOMIC = RUN / "atomic-segmentation-main.json"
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


def actual_review_plan(a, tid, rubric, out, packet):
    """Accepted control results may omit Pack DTO; retain actual sent context."""
    plan = existing.review_plan(a, tid, rubric, out, packet)
    row = a.records[tid]
    generation = next(
        (p for p in row.get("provider", ()) if p["purpose"] == "generation" and p["status"] == "COMPLETED"),
        None,
    )
    if generation is None:
        return plan
    wire = load(PILOT / ("request-" + generation["call_id"] + ".json"))
    trace = row["component_traces"][0]
    if digest(wire["messages"]) != trace["generation_messages_sha256"]:
        raise ValueError("development_review_generation_wire_mismatch")
    prompt = json.loads(wire["messages"][1]["content"].split("\n", 1)[1])
    stage = next(s for s in trace["stages"] if s["stage"] == "generation_context")
    ids = [c["candidate_id"] for c in stage["candidates"]]
    if not stage["complete"] or len(ids) != len(prompt["evidence"]):
        raise ValueError("development_review_generation_membership_mismatch")
    originals = {s["id"]: s for b in a.manifest["bindings"] for s in b["spans"]}
    versions = {s["source"]: s["version"] for s in prompt["sources"]}
    result = row["readback"]["accepted"]["result"]
    cited = {c["evidence_id"] for c in result.get("answer", {}).get("citations", ())}
    excerpts = []
    for eid, item in zip(ids, prompt["evidence"], strict=True):
        source = originals[eid]
        if source["quote"] != item["text"] or source["scope"]["revision_id"] != versions[item["source"]]:
            raise ValueError("development_review_generation_source_mismatch")
        excerpts.append(
            dict(
                evidence_id=eid,
                document_version_id=source["scope"]["revision_id"],
                block_id=source["block_id"],
                start=source["start_offset"],
                end=source["end_offset"],
                quote=source["quote"],
                cited=eid in cited,
            )
        )
    plan = plan.model_copy(
        update={
            "judge_input": plan.judge_input.model_copy(
                update={
                    "authorized_excerpts": tuple(excerpts),
                    "evidence": ArtifactRef(
                        id=PREFIX + tid + "-actual-context", version="2", sha256=digest(excerpts)
                    ),
                    "context_assessment_status": "ACTUAL_ACCEPTED_OUTPUT_ACTUAL_PACK",
                }
            )
        }
    )
    if ATOMIC and ATOMIC.exists():
        atomic = load(ATOMIC).get(tid)
        if atomic:
            text = plan.judge_input.candidate_output
            if atomic["output_sha256"] != digest(text) or any(
                text[c["start_offset"] : c["end_offset"]] != c["output_quote"] for c in atomic["claims"]
            ):
                raise ValueError("development_atomic_output_binding_mismatch")
            claims = {c["id"]: c["text"] for c in atomic["claims"]}
            if len(claims) != len(atomic["claims"]):
                raise ValueError("development_atomic_duplicate_claim")
            units = {
                n: tuple(claims)
                if n
                in {
                    "claim_correctness",
                    "context_support",
                    "cited_span_support",
                    "faithfulness",
                    "source_attribution",
                    "unsupported_claims",
                }
                else items
                for n, items in plan.units.items()
            }
            plan = plan.model_copy(
                update={
                    "version": "2-ai-atomic",
                    "units": units,
                    "judge_input": plan.judge_input.model_copy(
                        update={
                            "planned_claims": claims,
                            "segmentation": ArtifactRef(
                                id=PREFIX + tid + "-atomic-segmentation",
                                version="2",
                                sha256=digest(dict(claims=claims, aspects=plan.judge_input.planned_aspects)),
                            ),
                        }
                    ),
                }
            )
            write(out / ("atomic-segmentation-" + tid + ".json"), atomic)
    return ReviewPlan.model_validate(plan.model_dump(mode="json"))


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
        version="2",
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
        plan = actual_review_plan(a, tid, rubric, out, packet) if row["accepted"] else None
        if plan:
            # Existing exact review/Gold/rubric/segmentation contract; distinct plan identity.
            plan = plan.model_copy(
                update={
                    "id": PREFIX + tid + "-review",
                    "origin": "REAL_DEVELOPMENT",
                    "author_id": "AI_DEVELOPMENT",
                }
            )
            # Save a new exact plan and regenerate its blind request; previous proposal retained.
            write(out / ("review-plan-final-" + tid + ".json"), plan)
            write(out / ("human-form-final-" + tid + ".json"), answer_form(plan))
            write(out / ("judge-request-final-" + tid + ".json"), existing.blind_judge_request(plan, rubric))
            (out / ("answer-review-final-" + tid + ".html")).write_text(
                existing.answer_html(plan), encoding="utf8"
            )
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
            version="2",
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
                necessary_aspects=plan.judge_input.planned_aspects,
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
                "evidence_level": "REAL_DEVELOPMENT",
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
        not_run=counts["NOT_RUN"],
        skipped_by_dependency=counts["SKIPPED_BY_DEPENDENCY"],
        scoped_abstention=sum(
            (r.get("readback", {}).get("accepted") or {}).get("result", {}).get("kind")
            == "evidence_insufficient"
            for r in a.records.values()
        ),
        budget_scope="Shared recovery generation16CNY + Judge4CNY = combined20CNY; parent/child ceilings are not additive.",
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
            basis="CONTROLLED_RETRIEVAL",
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
            body += f"<a href='answer-review-final-{tid}.html'>Actual answer/source/context</a> · <a href='human-form-final-{tid}.json'>Bound blank Human form</a> · <a href='judge-request-final-{tid}.json'>Blind exploratory Judge request</a>"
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
    parser.add_argument("--atomic", type=Path, default=ATOMIC)
    args = parser.parse_args()
    PILOT, BASE_SNAPSHOT, PREFIX = args.pilot, args.snapshot, args.prefix
    ATOMIC = args.atomic
    existing.SCORER = (
        "3-development-continuation" if PREFIX != "recovery-" else "2-development-recovery-atomic-context"
    )
    project(args.output)
