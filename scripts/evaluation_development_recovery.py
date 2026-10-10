"""New bounded Development campaign. Historical runners and UNKNOWNs are never resumed."""

import argparse
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from evaluation_development_reuse import reuse_owned_database
from evaluation_e4bc import ORDER, fresh_output, load
from evaluation_e4bc_pilot import (
    PRICE_URL,
    LocalStore,
    cleanup_indices,
    load_admin_config,
    model_weights,
    price_identity,
    snapshot_collections,
    validate_manifest,
    write_bindings,
)

from citeweave import catalog, conversations, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import migrate, transaction
from citeweave.document_profiles import PARSER_REVISION
from citeweave.domain import IndexRow, IngestionJobRow, VersionRow
from citeweave.evaluation.foundation.component_observation import observe_components
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.development_policy import development_stop, planned_status
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import ExecutionLimits, execute_task, observe_retrieval
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.live_observation import RecordingGateway
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, load_pg_binding
from citeweave.index import QdrantIndex
from citeweave.ingestion import run_ingestion
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT, settings
from citeweave.structural_ingestion import load_published
from citeweave.trace import runtime_config

ROOT_RUN = ROOT / ".runtime/evaluation/e3/recovery-20261010"
PREPARED = ROOT / ".runtime/evaluation/e3/e4bc-20261010/review-03"
CONTROL = "dev-context-budget-rejection"
PLAN = (CONTROL, *ORDER[2:8], ORDER[0], ORDER[8], ORDER[1])


def make_manifest():
    old = load(PREPARED / "pilot-manifest.json")
    dataset = validate_manifest(PREPARED, old)
    control = dataset.tasks[0].model_copy(
        update={
            "id": CONTROL,
            "variant_of": (dataset.tasks[0].id,),
            "dimensions": (*dataset.tasks[0].dimensions, "deterministic_budget_rejection_control"),
        }
    )
    dataset = dataset.model_copy(
        update={"id": "development-recovery-20261010", "tasks": (*dataset.tasks, control)}
    )
    return dict(
        id="development-recovery-20261010",
        version="1",
        dataset=dataset.model_dump(mode="json"),
        order=PLAN,
        prerequisites=old["prerequisites"],
        modes={**old["modes"], CONTROL: "single_turn"},
        gold_status="DEVELOPMENT_REFERENCE_GOLD",
        certification="PENDING",
        historical_e2_manifest=load(ROOT / ".runtime/evaluation/e2/session-20261010/e2-manifest.json")
        if (ROOT / ".runtime/evaluation/e2/session-20261010/e2-manifest.json").exists()
        else None,
        historical_e4bc_manifest_sha256=digest(old),
        historical_unknown_retry=False,
        limits={**old["limits"], "planned_turns": len(PLAN), "judge_calls": 2},
        candidate_rerank_pool=60,
        baseline_rerank_pool=20,
        context_max_bytes=65536,
        control_context_max_bytes=1024,
        judge_status="UNCALIBRATED",
        stop_policy="ISOLATE_LOCAL_FAILURES; STOP_DEPENDENCY_CHAIN; STOP_SAFETY_OR_UNRESOLVED_TRANSPORT",
        batches=[list(PLAN[:4]), list(PLAN[4:7]), list(PLAN[7:])],
        source_reuse="Frozen licensed PDF bytes reused; old UUID DB/index were deleted. Reingest once because durable READY identity and structure hints cannot be safely reused. Same new snapshot shared by all offline ablations and paid tasks.",
        requested_model="deepseek-flash",
        thinking="disabled",
        no_retry=True,
    )


def ingest(dataset, workspace, kb, store, external, jobs):
    recipes = {
        s["id"]: s
        for s in load(ROOT / ".runtime/evaluation/e2/session-20261010/sources/source-manifest.json")
    }
    bindings = []
    for source in dataset.sources:
        recipe = recipes[source.id]
        path = Path(recipe["path"]).resolve()
        if (
            not path.is_relative_to((ROOT / ".runtime/evaluation").resolve())
            or path.is_symlink()
            or hashlib.sha256(path.read_bytes()).hexdigest() != source.sha256
        ):
            raise ValueError("development_frozen_source_required")
        upload = catalog.upload(
            workspace,
            kb.id,
            path.read_bytes(),
            path.name,
            recipe["license_tag"],
            uuid4().hex,
            None,
            "general-text-pdf-v1",
        )
        jobs.append(str(upload.job.id))
        store.write(
            "upload-" + source.id,
            dict(
                job=str(upload.job.id), version=str(upload.version.id), source=source.model_dump(mode="json")
            ),
        )
        run_ingestion(str(upload.job.id))
        with transaction() as db:
            require_owned_database(db.connection())
            version, job = db.get(VersionRow, upload.version.id), db.get(IngestionJobRow, upload.job.id)
            store.write(
                "ingestion-" + source.id,
                dict(status=job.status, error_code=job.error_code, events=job.events),
            )
            if job.status != "READY" or version.status != "READY":
                raise ValueError("development_ingestion_not_ready")
            binding = load_pg_binding(
                db,
                LocalBlobStore(settings().blob_root),
                source,
                workspace_id=workspace,
                kb_id=kb.id,
                version_id=version.id,
                expected_index=version.index_collection,
                expected_canonical=version.canonical_key,
                expected_parser=PARSER_REVISION,
            )
            index = db.get(IndexRow, version.index_collection)
            draft = load_published(db, index.artifact_id)
            external.verify_children(
                index.name,
                draft["children"],
                dict(
                    unit_kind=index.unit_kind,
                    artifact_id=str(index.artifact_id),
                    index_profile_hash=index.index_profile_hash,
                    embedding_identity=index.embedding_identity,
                    bm25_hash=index.bm25_hash,
                ),
                dict(workspace_id=str(workspace), kb_id=str(kb.id), version_id=str(version.id)),
            )
        bindings.append(binding)
        store.write("binding-" + source.id, binding)
        store.write(
            "index-verification-" + source.id,
            dict(
                collection=index.name,
                children=len(draft["children"]),
                authority="POSTGRESQL_READY_AND_EXACT_EXTERNAL_CHILD_VERIFICATION",
            ),
        )
        print(json.dumps(dict(source=source.id, status="READY", children=len(draft["children"]))), flush=True)
    write_bindings(store, bindings)
    return bindings


def retrieval_ablations(dataset, bindings, store, config_ref):
    for task in dataset.tasks:
        if task.id == CONTROL:
            continue
        selected = [b for b in bindings if b.source.id in task.source_ids]
        workspace, kb = UUID(selected[0].workspace_id), UUID(selected[0].kb_id)
        resolver = EvidenceResolver(selected, workspace_id=workspace, kb_id=kb)
        for pool in (20, 60):
            settings().structural_rerank_pool_size = pool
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
                trace_ref=f"ablation-{pool}-{task.id}",
                successful_retrieval=True,
            )
            store.write(
                f"ablation-{pool}-{task.id}",
                dict(
                    task_id=task.id,
                    query=task.question,
                    pool=pool,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    material=material.model_dump(mode="json"),
                    trace=trace.model_dump(mode="json"),
                    local_model_calls=model.observations,
                ),
            )
            print(
                json.dumps(dict(ablation=task.id, pool=pool, pack_chars=material.pack.serialized_chars)),
                flush=True,
            )


def run(output, source_commit, reuse=None):
    manifest = load(ROOT_RUN / "preregistered-manifest.json")
    if digest(manifest) != digest(make_manifest()):
        raise ValueError("development_preregistration_drift")
    if reuse is not None:
        previous = load(reuse / "pilot-summary.json")
        if previous["attempted"] != 0 or previous["budget"] is not None:
            raise ValueError("development_reuse_requires_zero_paid_setup_failure")
        manifest = dict(
            manifest,
            id=manifest["id"] + "-engine-recovery",
            version="2",
            reused_manifest_sha256=digest(load(reuse / "manifest.json")),
            reuse_reason="Owner-confirmed accidental Docker exit; exact UUID/OID/marker and READY bindings reverified; no historical Run reuse",
        )
    dataset = Dataset.model_validate(manifest["dataset"])
    store = LocalStore(fresh_output(output))
    store.write("manifest", manifest)
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    q = load(ROOT_RUN / "qdrant-owned.json")
    import subprocess

    identity = json.loads(subprocess.check_output(["docker", "inspect", q["id"]]))[0]
    if identity["Id"] != q["id"] or identity["Config"]["Labels"]["cw.recovery.owner"] != q["owner"]:
        raise ValueError("development_qdrant_ownership_drift")
    settings().qdrant_url = q["url"]
    settings().structural_rerank_pool_size = 60
    with httpx.Client(trust_env=False, timeout=20) as transport:
        response = transport.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
        store.bytes("official-price.html", response.content)
        health = transport.get(settings().model_url + "/health").json()
        if health["status"] != "ready":
            raise ValueError("development_models_not_ready")
    configuration = dict(
        id="development-recovery-configuration",
        version="1",
        runtime=runtime_config("telecom-structural-v1"),
        rerank_pool=60,
        context_budget="GENERATION_WIRE_AND_PINNED_TOKENS",
        prompt=settings().telecom_answer_prompt,
        model=settings().deepseek_model,
        model_health=health,
        model_weights=model_weights(),
        tokenizer=accounting.identity,
        price=price,
    )
    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=source_commit,
            profile="E2_REAL_RAG",
            adapter="production-runtime-e2-v1",
            fixture_sha256=digest(manifest),
            dataset_sha256=digest(dataset),
            rubric_sha256=load(PREPARED / "pilot-manifest.json")["rubric"]["sha256"],
            configuration_sha256=digest(configuration),
        ),
    )
    store.write("certificate", certificate)
    store.write("configuration", configuration)
    config_ref = ArtifactRef(id=configuration["id"], version="1", sha256=digest(configuration))
    original_blobs = settings().blob_root
    settings().blob_root = reuse / "blobs" if reuse else store.root / "blobs"
    external = QdrantIndex()
    before = snapshot_collections(external.client)
    if before and reuse is None:
        raise ValueError("development_fresh_owned_qdrant_required")
    store.write("collections-before", before)
    records, jobs, budget, stop = [], [], None, None
    try:
        with reuse_owned_database(load(reuse / "owner.json")) if reuse else owned_database() as owner:
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            migrate()
            workspace, kb = None, None
            if reuse is None:
                workspace = uuid4()
                kb, _ = catalog.create_kb(
                    workspace, schemas.KnowledgeBaseCreate(name="Development Recovery"), uuid4().hex
                )
            try:
                if reuse is None:
                    bindings = ingest(dataset, workspace, kb, store, external, jobs)
                else:
                    from citeweave.evaluation.foundation.real_evidence import (
                        ProductEvidenceBinding,
                        verify_pg_binding,
                    )

                    bindings = [
                        ProductEvidenceBinding.model_validate(b) for b in load(reuse / "bindings.json")
                    ]
                    workspace = UUID(bindings[0].workspace_id)
                    expected = set()
                    with transaction() as db:
                        require_owned_database(db.connection())
                        for binding in bindings:
                            verify_pg_binding(db, LocalBlobStore(settings().blob_root), binding)
                            version = db.get(VersionRow, UUID(binding.document_version_id))
                            index = db.get(IndexRow, binding.index_name)
                            job = db.get(IngestionJobRow, index.job_id)
                            if version.status != "READY" or job.status != "READY":
                                raise ValueError("development_reuse_not_durable_ready")
                            draft = load_published(db, index.artifact_id)
                            external.verify_children(
                                index.name,
                                draft["children"],
                                dict(
                                    unit_kind=index.unit_kind,
                                    artifact_id=str(index.artifact_id),
                                    index_profile_hash=index.index_profile_hash,
                                    embedding_identity=index.embedding_identity,
                                    bm25_hash=index.bm25_hash,
                                ),
                                dict(
                                    workspace_id=str(workspace),
                                    kb_id=binding.kb_id,
                                    version_id=binding.document_version_id,
                                ),
                            )
                            jobs.append(str(job.id))
                            expected.add(index.name)
                    if expected != set(before):
                        raise ValueError("development_reuse_external_identity_drift")
                    write_bindings(store, bindings)
                    store.write(
                        "reuse-verification",
                        dict(
                            previous_owner=load(reuse / "owner.json"),
                            binding_sha256=digest([b.model_dump(mode="json") for b in bindings]),
                            durable_ready=True,
                            external_children_verified=True,
                            source_parsing_repeated=False,
                        ),
                    )
                retrieval_ablations(dataset, bindings, store, config_ref)
                settings().structural_rerank_pool_size = 60
                budget = CampaignBudget(
                    store.root / "budget",
                    CampaignGrant(
                        id=manifest["id"] + "-" + uuid4().hex,
                        manifest_sha256=digest(manifest),
                        journal_directory=store.root / "budget",
                        owned_database=owner.name,
                        expires_at=datetime.now(timezone.utc) + timedelta(minutes=60),
                        rag_calls=24,
                        judge_calls=2,
                        input_tokens=288000,
                        output_tokens=147456,
                        max_yuan=Decimal(20),
                        judge_yuan=Decimal(4),
                        pilot_calls=24,
                        pilot_yuan=Decimal(16),
                    ),
                )
                store.write("grant", budget.grant)
                lim = manifest["limits"]
                limits = ExecutionLimits.model_validate({k: lim[k] for k in ExecutionLimits.model_fields})

                def guard():
                    verify_identity(ROOT, certificate)
                    if (
                        settings().structural_rerank_pool_size != 60
                        or settings().deepseek_model != "deepseek-flash"
                    ):
                        raise ValueError("development_configuration_drift")
                    if (
                        datetime.now(timezone.utc) - datetime.fromisoformat(price["checked_at"])
                    ).total_seconds() > 7200:
                        raise ValueError("development_price_verification_expired")
                    with transaction() as db:
                        require_owned_database(db.connection())

                previous, tasks = {}, {t.id: t for t in dataset.tasks}
                for task_id in PLAN:
                    prerequisite = manifest["prerequisites"].get(task_id)
                    status, reason = planned_status(prerequisite, previous, stop)
                    if status:
                        record = dict(task_id=task_id, status=status, accepted=False, reason=reason)
                        store.write("execution-" + task_id, record)
                    else:
                        prior = previous.get(prerequisite)
                        guard()
                        conversation_id = (
                            UUID(prior["conversation_id"])
                            if prior
                            else conversations.create(workspace, "dev-recovery-" + uuid4().hex).id
                        )
                        record = execute_task(
                            tasks[task_id],
                            dict(
                                mode=manifest["modes"][task_id],
                                previous_task_id=prerequisite,
                                gold_status="DEVELOPMENT_REFERENCE_GOLD",
                            ),
                            bindings,
                            conversation_id=conversation_id,
                            expected_head=UUID(prior["acceptance_id"]) if prior else None,
                            store=store,
                            budget=budget,
                            accounting=accounting,
                            limits=limits.model_copy(update={"context_max_bytes": 1024})
                            if task_id == CONTROL
                            else limits,
                            campaign_id=budget.grant.id,
                            dataset_sha256=digest(dataset),
                            configuration=config_ref,
                            pilot=True,
                            guard=guard,
                        )
                        stop = development_stop(record)
                    records.append(record)
                    previous[task_id] = record
                    print(
                        json.dumps(
                            dict(
                                task=task_id,
                                status=record["status"],
                                error=record.get("error_code"),
                                stop=stop,
                            )
                        ),
                        flush=True,
                    )
                    if any(task_id == b[-1] for b in manifest["batches"]):
                        store.write(
                            "batch-review-" + str(len(records)),
                            dict(
                                completed=len(records),
                                statuses={r["task_id"]: r["status"] for r in records},
                                stop=stop,
                                budget=budget.summary(),
                            ),
                        )
                # Judge is a distinct adapter using the same append-only budget.
                # Its offline preparation follows execution; no missing Human gate here.
            finally:
                cleanup_indices(owner, jobs, {} if reuse else before, external.client, store)
        store.write("cleanup-complete", dict(uuid_database_removed=True, original_collections_unchanged=True))
    finally:
        settings().blob_root = original_blobs
        external.client.close()
        completed_ids = {r["task_id"] for r in records}
        for task_id in PLAN:
            if task_id not in completed_ids:
                record = dict(
                    task_id=task_id,
                    status="NOT_RUN",
                    accepted=False,
                    reason=stop or "campaign_local_setup_failure",
                )
                if not (store.root / ("execution-" + task_id + ".json")).exists():
                    store.write("execution-" + task_id, record)
                records.append(record)
        store.write(
            "pilot-summary",
            dict(
                manifest_sha256=digest(manifest),
                planned=len(PLAN),
                attempted=sum(r["status"] not in {"NOT_RUN", "SKIPPED_BY_DEPENDENCY"} for r in records),
                accepted=sum(r["status"] == "ACCEPTED" for r in records),
                unknown=sum(r["status"] == "UNKNOWN" for r in records),
                failed=sum(r["status"] == "FAILED" for r in records),
                not_run=sum(r["status"] == "NOT_RUN" for r in records),
                skipped_by_dependency=sum(r["status"] == "SKIPPED_BY_DEPENDENCY" for r in records),
                stop=stop,
                budget=budget.summary() if budget else None,
                records=[dict(task_id=r["task_id"], status=r["status"], sha256=digest(r)) for r in records],
                human_gold=0,
                human_assessment=0,
                judge_calls=0,
                certification="PENDING",
            ),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--source-commit")
    parser.add_argument("--reuse", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT_RUN / "pilot-01")
    args = parser.parse_args()
    if args.prepare:
        LocalStore(ROOT_RUN).write("preregistered-manifest", make_manifest())
        print(
            "10 planned / maximum12 RAG turns / combined20CNY / local failures isolated / Judge UNCALIBRATED"
        )
        return
    load_admin_config(ROOT_RUN / "test-admin.json")
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    try:
        run(args.output, args.source_commit, args.reuse)
    except Exception as exc:
        receipt = dict(error_class=type(exc).__name__, error_code=safe_error_code(exc))
        receipt["frames"] = []
        tb = exc.__traceback__
        while tb:
            file = Path(tb.tb_frame.f_code.co_filename).resolve()
            if file.is_relative_to(ROOT):
                receipt["frames"].append(dict(file=file.relative_to(ROOT).as_posix(), line=tb.tb_lineno))
            tb = tb.tb_next
        LocalStore(args.output).write("failure", receipt)
        print(json.dumps(receipt))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
