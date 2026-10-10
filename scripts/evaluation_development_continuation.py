"""Two preregistered new-candidate turns; reuse one small source, not historical Runs."""

import argparse
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from evaluation_development_recovery import (
    PREPARED,
    ROOT_RUN,
    ingest,
    retrieval_ablations,
)
from evaluation_e4bc import load
from evaluation_e4bc_pilot import (
    PRICE_URL,
    LocalStore,
    cleanup_indices,
    fresh_output,
    load_admin_config,
    model_weights,
    price_identity,
    snapshot_collections,
)

from citeweave import catalog, conversations, schemas
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.development_policy import development_stop, planned_status
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import ExecutionLimits, execute_task
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.index import QdrantIndex
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT, settings
from citeweave.trace import runtime_config


def run(output, source_commit):
    old = load(ROOT_RUN / "pilot-04/manifest.json")
    prior = load(ROOT_RUN / "pilot-04/pilot-summary.json")
    if prior["planned"] != 10 or prior["attempted"] > 10:
        raise ValueError("development_turn_ceiling_identity_conflict")
    parent = CampaignBudget(
        ROOT_RUN / "pilot-04/budget", CampaignGrant.model_validate(load(ROOT_RUN / "pilot-04/grant.json"))
    )
    parent_rows = parent.evidence()
    if any(s in {"RESERVED", "DISPATCHED", "UNKNOWN"} for s in parent.summary()["states"].values()):
        raise ValueError("development_prior_transport_unresolved")
    reservations = [r for r in parent_rows if r["kind"] == "RESERVED" and not r["judge"]]
    generation_risk = sum((Decimal(r["reserved_yuan"]) for r in reservations), Decimal(0))
    remaining = Decimal(16) - generation_risk
    if remaining <= 0:
        raise ValueError("development_generation_envelope_exhausted")
    dataset = Dataset.model_validate(old["dataset"])
    ids = ("e2-normative-must", "e2-normative-must-followup")
    dataset = dataset.model_copy(
        update={
            "id": "development-recovery-continuation-20261010",
            "tasks": tuple(t for t in dataset.tasks if t.id in ids),
            "sources": tuple(s for s in dataset.sources if s.id == "rfc2119"),
        }
    )
    manifest = {
        **load(ROOT_RUN / "continuation-preregistration.json"),
        "dataset": dataset.model_dump(mode="json"),
        "order": ids,
        "prerequisites": {ids[1]: ids[0]},
        "modes": {t: old["modes"][t] for t in ids},
        "parent_manifest_sha256": digest(old),
        "parent_journal_sha256": digest(parent_rows),
        "parent_generation_reservations_cny": str(generation_risk),
        "child_generation_envelope_cny": str(remaining),
        "combined_generation_ceiling_cny": 16,
        "judge_ceiling_cny": 4,
        "combined_ceiling_cny": 20,
        "candidate_source": source_commit,
        "baseline_pool": 60,
        "candidate_pool": 60,
        "continuation": True,
        "maximum_new_turns": 2,
    }
    store = LocalStore(fresh_output(output))
    store.write("manifest", manifest)
    q = load(ROOT_RUN / "qdrant-owned.json")
    identity = json.loads(subprocess.check_output(["docker", "inspect", q["id"]]))[0]
    if identity["Id"] != q["id"] or identity["Config"]["Labels"]["cw.recovery.owner"] != q["owner"]:
        raise ValueError("development_qdrant_ownership_drift")
    settings().qdrant_url = q["url"]
    settings().structural_rerank_pool_size = 60
    settings().structural_fallback_line_continuation = True
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    with httpx.Client(trust_env=False, timeout=20) as c:
        response = c.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
        store.bytes("official-price.html", response.content)
        health = c.get(settings().model_url + "/health").json()
        if health["status"] != "ready":
            raise ValueError("development_models_not_ready")
    config = {
        "id": "development-continuation-configuration",
        "version": "1",
        "runtime": runtime_config("telecom-structural-v1"),
        "rerank_pool": 60,
        "fallback_line_continuation": True,
        "model_health": health,
        "model_weights": model_weights(),
        "tokenizer": accounting.identity,
        "price": price,
    }
    config_ref = ArtifactRef(id=config["id"], version="1", sha256=digest(config))
    store.write("configuration", config)
    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=source_commit,
            profile="E2_REAL_RAG",
            adapter="production-runtime-e2-v1",
            fixture_sha256=digest(manifest),
            dataset_sha256=digest(dataset),
            rubric_sha256=load(PREPARED / "pilot-manifest.json")["rubric"]["sha256"],
            configuration_sha256=digest(config),
        ),
    )
    store.write("certificate", certificate)
    original_blobs = settings().blob_root
    settings().blob_root = store.root / "blobs"
    external = QdrantIndex()
    before = snapshot_collections(external.client)
    if before:
        raise ValueError("development_fresh_owned_qdrant_required")
    store.write("collections-before", before)
    records = []
    jobs = []
    budget = None
    stop = None
    try:
        with owned_database() as owner:
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            migrate()
            workspace = uuid4()
            kb, _ = catalog.create_kb(
                workspace, schemas.KnowledgeBaseCreate(name="Development Continuation"), uuid4().hex
            )
            try:
                bindings = ingest(dataset, workspace, kb, store, external, jobs)
                for enabled, name in ((False, "ablation-before"), (True, "ablation-after")):
                    settings().structural_fallback_line_continuation = enabled
                    retrieval_ablations(dataset, bindings, LocalStore(store.root / name), config_ref)
                settings().structural_fallback_line_continuation = True
                budget = CampaignBudget(
                    store.root / "budget",
                    CampaignGrant(
                        id=manifest["id"] + "-" + uuid4().hex,
                        manifest_sha256=digest(manifest),
                        journal_directory=store.root / "budget",
                        owned_database=owner.name,
                        expires_at=datetime.now(timezone.utc) + timedelta(minutes=60),
                        rag_calls=24 - len(reservations),
                        judge_calls=0,
                        input_tokens=288000 - sum(r["input_tokens"] for r in reservations),
                        output_tokens=147456 - sum(r["output_tokens"] for r in reservations),
                        max_yuan=remaining,
                        judge_yuan=Decimal(0),
                        pilot_calls=24 - len(reservations),
                        pilot_yuan=remaining,
                    ),
                )
                store.write("grant", budget.grant)
                limits = ExecutionLimits.model_validate(
                    {k: old["limits"][k] for k in ExecutionLimits.model_fields}
                )

                def guard():
                    verify_identity(ROOT, certificate)
                    if (
                        not settings().structural_fallback_line_continuation
                        or settings().structural_rerank_pool_size != 60
                    ):
                        raise ValueError("development_configuration_drift")
                    if digest(parent.evidence()) != manifest["parent_journal_sha256"]:
                        raise ValueError("development_parent_budget_drift")
                    with transaction() as db:
                        require_owned_database(db.connection())

                previous = {}
                for tid in ids:
                    prereq = manifest["prerequisites"].get(tid)
                    status, reason = planned_status(prereq, previous, stop)
                    if status:
                        record = {"task_id": tid, "status": status, "accepted": False, "reason": reason}
                        store.write("execution-" + tid, record)
                    else:
                        prior_row = previous.get(prereq)
                        guard()
                        conversation = (
                            UUID(prior_row["conversation_id"])
                            if prior_row
                            else conversations.create(workspace, "dev-continuation-" + uuid4().hex).id
                        )
                        task = next(t for t in dataset.tasks if t.id == tid)
                        record = execute_task(
                            task,
                            {
                                "mode": manifest["modes"][tid],
                                "previous_task_id": prereq,
                                "gold_status": "DEVELOPMENT_REFERENCE_GOLD",
                            },
                            bindings,
                            conversation_id=conversation,
                            expected_head=UUID(prior_row["acceptance_id"]) if prior_row else None,
                            store=store,
                            budget=budget,
                            accounting=accounting,
                            limits=limits,
                            campaign_id=budget.grant.id,
                            dataset_sha256=digest(dataset),
                            configuration=config_ref,
                            pilot=True,
                            guard=guard,
                        )
                        stop = development_stop(record)
                    records.append(record)
                    previous[tid] = record
                    print(
                        json.dumps(
                            {
                                "task": tid,
                                "status": record["status"],
                                "error": record.get("error_code"),
                                "stop": stop,
                            }
                        ),
                        flush=True,
                    )
            finally:
                cleanup_indices(owner, jobs, before, external.client, store)
        store.write(
            "cleanup-complete", {"uuid_database_removed": True, "original_collections_unchanged": True}
        )
    finally:
        settings().blob_root = original_blobs
        external.client.close()
        for tid in ids:
            if tid not in {r["task_id"] for r in records}:
                record = {
                    "task_id": tid,
                    "status": "NOT_RUN",
                    "accepted": False,
                    "reason": stop or "local_setup_failure",
                }
                store.write("execution-" + tid, record)
                records.append(record)
        store.write(
            "pilot-summary",
            {
                "manifest_sha256": digest(manifest),
                "planned": 2,
                "attempted": sum(r["status"] not in {"NOT_RUN", "SKIPPED_BY_DEPENDENCY"} for r in records),
                "accepted": sum(r["status"] == "ACCEPTED" for r in records),
                "unknown": sum(r["status"] == "UNKNOWN" for r in records),
                "failed": sum(r["status"] == "FAILED" for r in records),
                "not_run": sum(r["status"] == "NOT_RUN" for r in records),
                "skipped_by_dependency": sum(r["status"] == "SKIPPED_BY_DEPENDENCY" for r in records),
                "stop": stop,
                "budget": budget.summary() if budget else None,
                "records": [
                    {"task_id": r["task_id"], "status": r["status"], "sha256": digest(r)} for r in records
                ],
                "certification": "PENDING",
            },
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-commit", required=True)
    p.add_argument("--output", type=Path, default=ROOT_RUN / "continuation-01")
    args = p.parse_args()
    load_admin_config(ROOT_RUN / "test-admin.json")
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    try:
        run(args.output, args.source_commit)
    except Exception as exc:
        receipt = {"error_class": type(exc).__name__, "error_code": safe_error_code(exc)}
        LocalStore(args.output).write("failure", receipt)
        print(json.dumps(receipt))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
