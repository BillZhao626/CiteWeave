"""Read frozen E2 outputs, retain missingness and export an actual Human queue.

No inference, experiment edits or Human decisions. Outputs are new ignored folders.
"""

import argparse
import csv
import html
import json
from pathlib import Path

from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Gold, digest
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_reporting import durable_cost_report, retrieval_report, system_report
from citeweave.evaluation.foundation.e2_runtime import ReceiptStore
from citeweave.evaluation.foundation.e2_scoring import bind_gold_applicability
from citeweave.evaluation.foundation.gold_workflow import build_packet
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup


def ref(value):
    return ArtifactRef(id=value.id, version=value.version, sha256=digest(value))


def report(manifest_path, grant_path, execution, output, review_queue):
    manifest = json.loads(manifest_path.read_bytes())
    grant = CampaignGrant.model_validate_json(grant_path.read_bytes())
    if digest(manifest) != grant.manifest_sha256:
        raise ValueError("e2_report_manifest_conflict")
    if Path(execution).resolve() != Path(manifest["output_directory"]).resolve():
        raise ValueError("e2_report_execution_directory_conflict")
    store = ReceiptStore(output)
    data = Dataset.model_validate(manifest["dataset"])
    bindings = tuple(ProductEvidenceBinding.model_validate(b) for b in manifest["bindings"])
    resolver = EvidenceResolver(bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id)
    gold = tuple(Gold.model_validate(g) for g in manifest["gold"])
    groups = {k: tuple(SupportGroup.model_validate(g) for g in v) for k, v in manifest["groups"].items()}
    aspects = {k: tuple(Aspect.model_validate(a) for a in v) for k, v in manifest["aspects"].items()}
    rows = [json.loads(p.read_bytes()) for p in sorted(execution.glob("execution-*.json"))]
    for row in rows:
        if (
            row.get("manifest_sha256") != digest(manifest)
            or row.get("campaign_id") != manifest["campaign_id"]
        ):
            raise ValueError("e2_report_execution_manifest_conflict")
    stages = retrieval_report(rows, resolver, groups, aspects, gold)
    budget = CampaignBudget(Path(manifest["budget_directory"]), grant)
    result = system_report(
        data,
        rows,
        planned_task_ids=manifest["development_task_ids"],
        metadata=manifest["metadata"],
        budget_summary=budget.summary(),
        budget_evidence=budget.evidence(),
        stage_diagnostics=stages,
    )
    result["cost"] = durable_cost_report(rows)
    result["source_dependence"] = dict(
        source_documents=len(data.sources),
        publisher_clusters=manifest["benchmark_summary"]["publisher_clusters"],
        source_connected_components=manifest["benchmark_summary"].get("source_connected_components"),
        warning="Family count, publisher clusters and connected components are distinct",
    )
    store.write("system-quality", result)
    store.write("retrieval-attribution", stages)
    store.write("cost", result["cost"])
    if review_queue:
        by_gold = {g.task_id: g for g in gold}
        rubric = ArtifactRef.model_validate(manifest["rubric"]["reference"])
        queue = []
        for task in data.tasks:
            selected = tuple(b for b in bindings if b.source.id in task.source_ids)
            local = EvidenceResolver(selected, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id)
            meta = manifest["metadata"][task.id]
            packet = build_packet(
                resolver=local,
                task=task,
                dataset=ref(data),
                gold=by_gold[task.id],
                groups=groups[task.id],
                aspects=aspects[task.id],
                rubric=rubric,
                instructions=manifest["rubric"]["text"],
                author_id="AI_CANDIDATE_AUTHOR",
                packet_id=task.id,
                answerability=meta["answerability"],
                scope_limitations="Public authored text only; images excluded. Full scoped absence/alternatives, causal dependency and semantic sufficiency require actual Human review.",
            )
            store.write("packet-" + task.id, packet)
            binding = bind_gold_applicability(task, data, by_gold[task.id], rubric, packet)
            store.write("applicability-" + task.id, binding)
            store.write(
                "review-form-" + task.id,
                dict(
                    packet_sha256=digest(packet),
                    gold_sha256=digest(by_gold[task.id]),
                    rubric_sha256=rubric.sha256,
                    reviewer_id=None,
                    decision=None,
                    checked_items=[],
                    rationale=None,
                    timestamp=None,
                    minutes=None,
                    independent_blind=None,
                    status="PENDING_ACTUAL_HUMAN_SUBMISSION",
                ),
            )
            queue.append(
                dict(
                    task_id=task.id,
                    family_id=task.family_id,
                    question=task.question,
                    gold_status=by_gold[task.id].status,
                    answerability=meta["answerability"],
                    aspects=[a.model_dump(mode="json") for a in aspects[task.id]],
                    unsupported_requested_aspects=meta.get("unsupported_requested_aspects", []),
                    packet_sha256=digest(packet),
                    execution_file=str(execution / ("execution-" + task.id + ".json")),
                )
            )
        store.write("human-review-queue", queue)
        with (store.root / "human-review-queue.csv").open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                [
                    "task_id",
                    "family_id",
                    "question",
                    "answerability",
                    "aspect_id",
                    "aspect_description",
                    "verdict",
                    "rationale",
                    "reviewer_id",
                ]
            )
            for row in queue:
                for aspect in row["aspects"] or [
                    dict(
                        aspect_id="answerability",
                        description="Review complete authorized scope for answerability/refusal",
                    )
                ]:
                    writer.writerow(
                        [
                            row["task_id"],
                            row["family_id"],
                            row["question"],
                            row["answerability"],
                            aspect["aspect_id"],
                            aspect["description"],
                            "PENDING",
                            "",
                            "",
                        ]
                    )
        body = "<!doctype html><meta charset='utf-8'><title>E2 Human review queue</title><h1>E2 Human review pending</h1><p>All Gold remains PROVISIONAL. No reviewer identity or decision is filled.</p><ol>"
        for row in queue:
            identity = html.escape(row["task_id"], quote=True)
            body += f"<li>{identity}: {html.escape(row['question'])} · <a href='packet-{identity}.json'>source and aspect packet</a> · <a href='review-form-{identity}.json'>empty decision form</a></li>"
        store.bytes("human-review-index.html", (body + "</ol>").encode("utf8"))
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "planned",
                    "planned_families",
                    "attempted",
                    "accepted",
                    "failed",
                    "unknown",
                    "not_run",
                )
            },
            ensure_ascii=False,
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--grant", required=True, type=Path)
    parser.add_argument("--execution", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--review-queue", action="store_true")
    args = parser.parse_args()
    report(args.manifest, args.grant, args.execution, args.output, args.review_queue)


if __name__ == "__main__":
    main()
