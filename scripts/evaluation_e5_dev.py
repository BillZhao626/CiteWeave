"""One owned snapshot, twelve preregistered new turns, one combined 5 CNY grant."""

import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from evaluation_development_recovery import ingest
from evaluation_e4bc import load
from evaluation_e4bc_pilot import (
    PRICE_URL,
    cleanup_indices,
    load_admin_config,
    model_weights,
    price_identity,
    snapshot_collections,
    write_bindings,
)

from citeweave import catalog, conversations, schemas
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.component_observation import observe_components
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.development_policy import development_stop, planned_status
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import (
    ExecutionLimits,
    ReceiptStore,
    execute_task,
    observe_retrieval,
)
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.live_observation import RecordingGateway
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver
from citeweave.index import QdrantIndex
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT, settings
from citeweave.trace import runtime_config

RUN = ROOT / ".runtime/evaluation/e5/dev-20261011"
OLD = ROOT / ".runtime/evaluation/e3/recovery-20261010/pilot-06"
BEFORE = ("e2-normative-must", "e2-normative-must-followup", "e2-source-ownership")
AFTER = (
    "e2-normative-must",
    "e2-normative-must-followup",
    "e2-usgs-provenance",
    "e2-combine-partials",
    "e2-future-leap-absence",
    "e2-source-ownership",
    "e2-version-invalidation-boundary",
    "e2-cloud-counts",
    "e2-cloud-gpu-absence",
)


class E5Store(ReceiptStore):
    def __init__(self, root):
        root = Path(root).resolve()
        if not root.is_relative_to((ROOT / ".runtime/evaluation/e5").resolve()) or any(
            p.is_symlink() or p.is_junction() for p in (root, *root.parents)
        ):
            raise ValueError("e5_ignored_receipt_path_required")
        self.root = root
        root.mkdir(parents=True, exist_ok=True)


def manifest():
    old = load(OLD / "manifest.json")
    dataset = Dataset.model_validate(old["dataset"])
    dataset = dataset.model_copy(
        update={"id": "e5-dev-20261011", "tasks": tuple(t for t in dataset.tasks if t.id in AFTER)}
    )
    return dict(
        id="e5-dev-20261011",
        version="1",
        dataset=dataset.model_dump(mode="json"),
        groups={"before": BEFORE, "after": AFTER},
        limits={**old["limits"], "total_cny": 5, "new_rag_turns": 12, "judge_calls": 6},
        prerequisites={"e2-normative-must-followup": "e2-normative-must"},
        modes=old["modes"],
        gold_status="DEVELOPMENT_REFERENCE_GOLD",
        candidate_interpretation="relevance-v2",
        candidate_refusal="terminal-optional-v2",
        pool=60,
        before_pack="bounded_single_line",
        after_pack="physical-paragraph-v1",
        answer_prompt="answer-telecom-v1",
        judge_status="UNCALIBRATED",
        no_retry=True,
        historical_unknown_retry=False,
        combined_reservation_cny=5,
        retrieval_ablations=("pool20", "pool60", "line60", "paragraph60"),
        paired_answer_tasks=BEFORE,
        quality_scoring="Same frozen necessary aspects and source ranges; AI development diagnoses, no Human accuracy",
        local_failure_policy="ISOLATE_INDEPENDENT_CHAINS_STOP_UNRESOLVED_SAFETY_BUDGET",
    )


def configure(pool, line, paragraph):
    settings().structural_rerank_pool_size = pool
    settings().structural_fallback_line_continuation = line
    settings().structural_fallback_paragraph_completion = paragraph
    settings().interpretation_contract = "relevance-v2"
    settings().refusal_protocol = "terminal-optional-v2"


def ablations(dataset, bindings, store, config_ref):
    for task in dataset.tasks:
        selected = [b for b in bindings if b.source.id in task.source_ids]
        workspace, kb = UUID(selected[0].workspace_id), UUID(selected[0].kb_id)
        resolver = EvidenceResolver(selected, workspace_id=workspace, kb_id=kb)
        for name, pool, line, paragraph in (
            ("pool20", 20, False, False),
            ("pool60", 60, False, False),
            ("line60", 60, True, False),
            ("paragraph60", 60, False, True),
        ):
            configure(pool, line, paragraph)
            model, observations = RecordingGateway(), []
            retriever = StructuralEvidenceRetriever(model=model)
            scope = Scope(kb_id=kb, version_ids=tuple(UUID(b.document_version_id) for b in selected))
            started = time.perf_counter()
            with observe_retrieval(observations):
                material = retriever.retrieve(workspace, scope, task.question)
            observed = observations[0]["retriever"]
            trace = observe_components(
                observed.snapshot,
                observed.candidates,
                observed.pack,
                resolver,
                configuration=config_ref,
                trace_ref=name + task.id,
                successful_retrieval=True,
            )
            result = dict(
                task_id=task.id,
                query=task.question,
                pool=pool,
                policy=name,
                elapsed_ms=(time.perf_counter() - started) * 1000,
                material=material.model_dump(mode="json"),
                trace=trace.model_dump(mode="json"),
                local_model_calls=model.observations,
                prompt_bytes=len(material.pack.prompt_json.encode("utf8")),
            )
            store.write("ablation-" + name + "-" + task.id, result)
            print(json.dumps(dict(ablation=task.id, policy=name, bytes=result["prompt_bytes"])), flush=True)


def run(output, commit):
    expected = manifest()
    gates = load(ROOT / ".runtime/evaluation/e3/e5-dev-gates-01/gates.json")
    if len(gates["results"]) != 9 or not all(r["passed"] for r in gates["results"]):
        raise ValueError("e5_provider_free_gates_required")
    if load(RUN / "preregistration.json") != json.loads(json.dumps(expected)):
        raise ValueError("e5_preregistration_drift")
    if output.exists():
        raise ValueError("e5_fresh_attempt_required")
    store = E5Store(output)
    store.write("manifest", expected)
    dataset = Dataset.model_validate(expected["dataset"])
    # Serialize every DTO/config before expensive ingestion and before side effects.
    limits = ExecutionLimits.model_validate({k: expected["limits"][k] for k in ExecutionLimits.model_fields})
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    q = load(RUN / "environment-01/qdrant-owned.json")
    settings().qdrant_url = q["url"]
    configure(60, False, True)
    with httpx.Client(trust_env=False, timeout=20) as c:
        price_response = c.get(PRICE_URL)
        price_response.raise_for_status()
        price = price_identity(price_response.content)
        store.bytes("official-price.html", price_response.content)
        health = c.get(settings().model_url + "/health").json()
        if health["status"] != "ready":
            raise ValueError("e5_models_not_ready")
    config = dict(
        id="e5-development-configuration",
        version="1",
        runtime=runtime_config("telecom-structural-v1"),
        model_health=health,
        model_weights=model_weights(),
        tokenizer=accounting.identity,
        price=price,
        interpretation="relevance-v2",
        refusal="terminal-optional-v2",
        pack="physical-paragraph-v1",
        pool=60,
    )
    config_ref = ArtifactRef(id=config["id"], version="1", sha256=digest(config))
    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=commit,
            profile="E2_REAL_RAG",
            adapter="production-runtime-e2-v1",
            fixture_sha256=digest(expected),
            dataset_sha256=digest(dataset),
            rubric_sha256=load(OLD / "certificate.json")["binding"]["rubric_sha256"],
            configuration_sha256=digest(config),
        ),
    )
    store.write("configuration", config)
    store.write("certificate", certificate)
    original_blobs = settings().blob_root
    settings().blob_root = store.root / "blobs"
    external = QdrantIndex()
    before = snapshot_collections(external.client)
    if before:
        raise ValueError("e5_empty_owned_index_required")
    records, jobs, budget, stop = [], [], None, None
    try:
        with owned_database() as owner:
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            migrate()
            workspace = uuid4()
            kb, _ = catalog.create_kb(
                workspace, schemas.KnowledgeBaseCreate(name="E5 Development"), uuid4().hex
            )
            try:
                bindings = ingest(dataset, workspace, kb, store, external, jobs)
                ablations(dataset, bindings, store, config_ref)
                budget = CampaignBudget(
                    store.root / "budget",
                    CampaignGrant(
                        id="e5-dev-" + uuid4().hex,
                        manifest_sha256=digest(expected),
                        journal_directory=store.root / "budget",
                        owned_database=owner.name,
                        expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
                        rag_calls=24,
                        judge_calls=6,
                        input_tokens=1_000_000,
                        output_tokens=150000,
                        max_yuan=Decimal(5),
                        judge_yuan=Decimal(2),
                        pilot_calls=24,
                        pilot_yuan=Decimal(3),
                    ),
                )
                store.write("grant", budget.grant)
                for group, order in (("before", BEFORE), ("after", AFTER)):
                    group_store = E5Store(store.root / group)
                    subset = dataset.model_copy(
                        update={
                            "id": dataset.id + "-" + group,
                            "tasks": tuple(t for t in dataset.tasks if t.id in order),
                        }
                    )
                    group_manifest = dict(
                        expected,
                        id=expected["id"] + "-" + group,
                        dataset=subset.model_dump(mode="json"),
                        order=order,
                    )
                    group_store.write("manifest", group_manifest)
                    write_bindings(group_store, bindings)
                    for task in subset.tasks:
                        for phase, name in (("before", "line60"), ("after", "paragraph60")):
                            E5Store(group_store.root / ("ablation-" + phase)).write(
                                "ablation-60-" + task.id,
                                load(store.root / ("ablation-" + name + "-" + task.id + ".json")),
                            )
                    group_config = dict(
                        config,
                        id=config["id"] + "-" + group,
                        pack="bounded_single_line" if group == "before" else "physical-paragraph-v1",
                    )
                    group_store.write("configuration", group_config)
                    group_ref = ArtifactRef(id=group_config["id"], version="1", sha256=digest(group_config))
                    prior_rows, group_rows = {}, []
                    configure(60, group == "before", group == "after")

                    def guard():
                        verify_identity(ROOT, certificate)
                        if (
                            settings().interpretation_contract != "relevance-v2"
                            or settings().refusal_protocol != "terminal-optional-v2"
                            or settings().structural_rerank_pool_size != 60
                            or settings().structural_fallback_paragraph_completion != (group == "after")
                        ):
                            raise ValueError("e5_candidate_configuration_drift")
                        with transaction() as db:
                            require_owned_database(db.connection())

                    for tid in order:
                        prerequisite = expected["prerequisites"].get(tid)
                        status, reason = planned_status(prerequisite, prior_rows, stop)
                        if status:
                            record = dict(task_id=tid, status=status, accepted=False, reason=reason)
                            group_store.write("execution-" + tid, record)
                        else:
                            prior = prior_rows.get(prerequisite)
                            conversation = (
                                UUID(prior["conversation_id"])
                                if prior
                                else conversations.create(workspace, "e5-" + uuid4().hex).id
                            )
                            task = next(t for t in subset.tasks if t.id == tid)
                            record = execute_task(
                                task,
                                dict(
                                    mode=expected["modes"][tid],
                                    previous_task_id=prerequisite,
                                    gold_status="DEVELOPMENT_REFERENCE_GOLD",
                                ),
                                bindings,
                                conversation_id=conversation,
                                expected_head=UUID(prior["acceptance_id"]) if prior else None,
                                store=group_store,
                                budget=budget,
                                accounting=accounting,
                                limits=limits,
                                campaign_id=budget.grant.id,
                                dataset_sha256=digest(subset),
                                configuration=group_ref,
                                pilot=True,
                                guard=guard,
                            )
                            stop = development_stop(record)
                        group_rows.append(record)
                        records.append(dict(group=group, record=record))
                        prior_rows[tid] = record
                        print(
                            json.dumps(
                                dict(
                                    group=group,
                                    task=tid,
                                    status=record["status"],
                                    error=record.get("error_code"),
                                    stop=stop,
                                )
                            ),
                            flush=True,
                        )
                    group_store.write(
                        "pilot-summary",
                        dict(
                            manifest_sha256=digest(group_manifest),
                            planned=len(order),
                            attempted=sum(
                                r["status"] not in {"NOT_RUN", "SKIPPED_BY_DEPENDENCY"} for r in group_rows
                            ),
                            budget=budget.summary(),
                            records=[dict(task_id=r["task_id"], status=r["status"]) for r in group_rows],
                        ),
                    )
            finally:
                cleanup_indices(owner, jobs, before, external.client, store)
        store.write("cleanup-complete", dict(uuid_database_removed=True, original_collections_unchanged=True))
    finally:
        settings().blob_root = original_blobs
        external.client.close()
        for group, order in (("before", BEFORE), ("after", AFTER)):
            for tid in order:
                if not any(r["group"] == group and r["record"]["task_id"] == tid for r in records):
                    record = dict(
                        task_id=tid, status="NOT_RUN", accepted=False, reason=stop or "local_setup_failure"
                    )
                    E5Store(store.root / group).write("execution-" + tid, record)
                    records.append(dict(group=group, record=record))
        store.write(
            "summary",
            dict(
                planned=12,
                attempted=sum(
                    r["record"]["status"] not in {"NOT_RUN", "SKIPPED_BY_DEPENDENCY"} for r in records
                ),
                rows=[
                    dict(group=r["group"], task_id=r["record"]["task_id"], status=r["record"]["status"])
                    for r in records
                ],
                setup_incomplete=len(records) != 12,
                budget=budget.summary() if budget else None,
                stop=stop,
                scientific_certification="PENDING",
            ),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preregister", action="store_true")
    p.add_argument("--source-commit")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.preregister:
        E5Store(RUN).write("preregistration", manifest())
    else:
        load_admin_config(RUN / "environment-01/test-admin.json")
        os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
        try:
            run(args.output, args.source_commit)
        except Exception as exc:
            receipt = dict(error_class=type(exc).__name__, error_code=safe_error_code(exc))
            E5Store(args.output).write("failure", receipt)
            print(json.dumps(receipt), flush=True)
            raise SystemExit(1) from None
