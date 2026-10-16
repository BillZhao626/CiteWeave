"""Finite provider-free Development run through existing product components.

Only current fixed inputs enter retrieval. Labels are loaded after ingestion
and used only for exact projection/scoring. Owned DB lifecycle is E3's guarded
context; external cleanup requires durable version/job/fence ownership.
"""

import argparse
import hashlib
import json
import os
import subprocess
import time
import traceback
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psutil
from sqlalchemy import select

from citeweave import catalog, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.db import engine, migrate, transaction
from citeweave.document_profiles import document_profile
from citeweave.domain import IndexRow, IngestionJobRow, VersionRow
from citeweave.evaluation.foundation.component_observation import retrieve_observed
from citeweave.evaluation.foundation.contracts import ArtifactRef, canonical, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.dataset_preparation import load_preparation
from citeweave.evaluation.foundation.live_observation import RecordingBranches, RecordingGateway
from citeweave.evaluation.foundation.performance_observation import observe
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, load_pg_binding
from citeweave.index import QdrantIndex
from citeweave.ingestion import run_ingestion
from citeweave.retrieval import tokenize
from citeweave.settings import ROOT, settings
from citeweave.structural_ingestion import load_published
from citeweave.structural_repository import capture
from citeweave.structural_retrieval import StructuralRetriever
from citeweave.trace import runtime_config

DATA = ROOT / ".runtime/evaluation/recovery-20261015/precision-20261016/v6-r2"
PROFILE = "telecom-protocol-pdf-v2"


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(canonical(value))


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while part := stream.read(1024 * 1024):
            h.update(part)
    return h.hexdigest()


def model_identity():
    result = {}
    for name, row in load(ROOT / ".runtime/models.json").items():
        base = Path(row["local_path"])
        files = {
            p.relative_to(base).as_posix(): sha(p)
            for p in sorted(base.rglob("*"))
            if p.is_file() and p.suffix in {".json", ".safetensors", ".model"} and "onnx" not in p.parts
        }
        if "model.safetensors" not in files or "tokenizer.json" not in files:
            raise ValueError("model_identity_missing")
        result[name] = dict(revision=row["revision"], license=row["license"], files=files)
    return result


def execute(root, row, variant, bindings, workspace, kb, config_ref, pool=20):
    """This function takes frozen task inputs and product bindings, never labels."""
    destination = root / variant / (row["case_id"] + ".json")
    selected = [b for b in bindings if b.source.id in row["model_input"]["scope_source_ids"]]
    record = dict(
        input=row,
        variant=variant,
        status="FAILED",
        actual_answer=None,
        human_assessment=None,
        judge_assessment=None,
        provider_calls=0,
    )
    if {b.source.id for b in selected} != set(row["model_input"]["scope_source_ids"]):
        record.update(status="BLOCKED", reason="source_not_ready")
        write(destination, record)
        return record
    model, branches = RecordingGateway(), RecordingBranches()
    question = row["model_input"]["question"]
    started = time.perf_counter()
    process = psutil.Process()
    before_cpu, before_rss = process.cpu_times()._asdict(), process.memory_info().rss
    retriever = None
    try:
        with observe(engine()) as observer:
            with transaction() as db:
                require_owned_database(db.connection())
                body = schemas.QueryCreate(
                    kb_id=kb,
                    document_ids=[b.document_id for b in selected],
                    question=question,
                    profile="telecom-structural-v1",
                )
                snapshot = capture(
                    db,
                    workspace,
                    body,
                    [UUID(b.document_version_id) for b in selected],
                    model.query_tokens(question),
                )
            retriever = StructuralRetriever(
                snapshot, model=model, branch_query=branches, capture_selection=True, rerank_pool_size=pool
            )
            resolver = EvidenceResolver(selected, workspace_id=workspace, kb_id=kb)
            _, trace = retrieve_observed(
                retriever,
                question,
                [b.document_version_id for b in selected],
                resolver,
                configuration=config_ref,
                trace_ref=str(destination),
            )
            record.update(
                status="COMPLETED" if retriever.pack.degraded is None else "FAILED",
                snapshot=snapshot.model_dump(mode="json"),
                trace=trace.model_dump(mode="json"),
                pack=retriever.pack.model_dump(mode="json"),
                degraded=retriever.pack.degraded,
            )
        record["performance"] = dict(stages=observer.stages, calls=observer.calls)
    except Exception as exc:
        record.update(error_class=type(exc).__name__, exception=traceback.format_exc())
    finally:
        record.update(
            elapsed_ms=(time.perf_counter() - started) * 1000,
            model_calls=model.observations,
            branches=branches.observations,
            query_tokens_actual=tokenize(question),
            process=dict(
                cpu_before=before_cpu,
                cpu_after=process.cpu_times()._asdict(),
                rss_before=before_rss,
                rss_after=process.memory_info().rss,
            ),
            candidates=[c.model_dump(mode="json") for c in retriever.candidates] if retriever else [],
        )
    write(destination, record)
    print(variant, row["case_id"], record["status"], round(record["elapsed_ms"]), flush=True)
    return record


def main(*, root_override=None, callback=None, prepare_callback=None, authorized_root=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    root = root_override.resolve() if root_override is not None else p.parse_args().root.resolve()
    allowed = ROOT / ".runtime/evaluation" / ("real-e2e-20261016" if callback else "retrieval-20261016")
    if authorized_root is not None:
        allowed = Path(authorized_root).resolve()
        if not callback or not allowed.is_relative_to((ROOT / ".runtime/evaluation").resolve()):
            raise ValueError("owned_callback_root_required")
    if root.exists() or not root.is_relative_to(allowed.resolve()):
        raise ValueError("fresh_owned_execution_root_required")
    root.mkdir(parents=True)
    identities = {
        "dataset.json": "305045508759a8fbf81da63179cad668331cca1f1d22883b06cd7f4f18505b8c",
        "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json": "cca87ec7f44a1eeb4db8bbabce61214a4a0867dc92ef528e14cb38e7d095d71c",
        "retrieval-baseline-inputs.json": "4aef7319a971d002c5afbf2615d1bf4ca72ac5850a34a943598c13cd02d96056",
    }
    assert all(sha(DATA / name) == expected for name, expected in identities.items())
    inputs = load(DATA / "retrieval-baseline-inputs.json")
    source_rows = load(root.parent / "sources.json")
    data = load_preparation(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json", purpose="development")
    materials = {m.source.id: m for m in data.materials}
    config = settings()
    if callback is None:
        assert not config.deepseek_api_key.get_secret_value()
    config.blob_root = root / "blobs"
    config.qdrant_url = load(root.parent / "environment-01/qdrant-owned.json")["url"]
    assert config.structural_rerank_pool_size == 20
    assert not any(
        (
            config.structural_fallback_line_continuation,
            config.structural_fallback_paragraph_completion,
            config.structural_paragraph_budget_order,
        )
    )
    models = model_identity()
    frozen = dict(
        git_head=subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip(),
        sources=source_rows,
        inputs=inputs,
        identities=identities,
        models=models,
        profile=document_profile(PROFILE),
        runtime=runtime_config("telecom-structural-v1"),
        source_files={str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "src/citeweave").rglob("*.py")},
        hardware=dict(cpu=psutil.cpu_count(), ram=psutil.virtual_memory().total),
        execution=dict(
            single=24,
            multi=4,
            agent=4,
            governance=1,
            smoke=3,
            repeats=2,
            max_ablation=1,
            provider=0,
            judge=0,
            concurrency=1,
        ),
        quality="PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED",
    )
    write(root / "pre-ingestion-manifest.json", frozen)
    ext = QdrantIndex()
    original_collections = sorted(c.name for c in ext.client.get_collections().collections)
    assert original_collections == []
    write(root / "original-collections.json", original_collections)
    bindings, drafts, jobs = [], {}, []
    admin = load(root.parent / "environment-01/test-admin.json")["CW_TEST_POSTGRES_ADMIN_URL"]
    with owned_database(admin) as owner:
        write(root / "database-owner.json", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
        migrate()
        workspace = uuid4()
        kb, _ = catalog.create_kb(
            workspace, schemas.KnowledgeBaseCreate(name="Precision v6 real retrieval"), uuid4().hex
        )
        write(root / "scope.json", dict(workspace=str(workspace), kb=str(kb.id)))
        try:
            for row in source_rows:
                source = materials[row["source_id"]].source
                path = ROOT / row["raw_path"]
                assert sha(path) == source.sha256
                uploaded = catalog.upload(
                    workspace,
                    kb.id,
                    path.read_bytes(),
                    path.name,
                    "OASIS-reference" if "mqtt" in source.id else "IETF-RFC-reference",
                    uuid4().hex,
                    None,
                    PROFILE,
                )
                jobs.append(uploaded.job.id)
                write(
                    root / "uploads" / (source.id + ".json"),
                    dict(
                        job=str(uploaded.job.id),
                        version=str(uploaded.version.id),
                        source=source.model_dump(mode="json"),
                    ),
                )
                started = time.perf_counter()
                run_ingestion(str(uploaded.job.id))
                with transaction() as db:
                    job = db.get(IngestionJobRow, uploaded.job.id)
                    v = db.get(VersionRow, uploaded.version.id)
                    receipt = dict(
                        job=str(job.id),
                        version=str(v.id),
                        status=job.status,
                        version_status=v.status,
                        events=job.events,
                        error=job.error_code,
                        elapsed_ms=(time.perf_counter() - started) * 1000,
                    )
                    if job.status == v.status == "READY":
                        b = load_pg_binding(
                            db,
                            LocalBlobStore(config.blob_root),
                            source,
                            workspace_id=workspace,
                            kb_id=kb.id,
                            version_id=v.id,
                            expected_index=v.index_collection,
                            expected_canonical=v.canonical_key,
                            expected_parser=document_profile(PROFILE)["parser_revision"],
                        )
                        index = db.get(IndexRow, v.index_collection)
                        draft = load_published(db, index.artifact_id)
                        ext.verify_children(
                            index.name,
                            draft["children"],
                            dict(
                                unit_kind=index.unit_kind,
                                artifact_id=str(index.artifact_id),
                                index_profile_hash=index.index_profile_hash,
                                embedding_identity=index.embedding_identity,
                                bm25_hash=index.bm25_hash,
                            ),
                            dict(workspace_id=str(workspace), kb_id=str(kb.id), version_id=str(v.id)),
                        )
                        receipt.update(
                            binding=b.model_dump(mode="json"),
                            draft=draft,
                            qdrant=ext.client.get_collection(index.name).model_dump(mode="json"),
                            qdrant_count=ext.client.count(index.name, exact=True).count,
                            payload_verified=True,
                        )
                        bindings.append(b)
                        drafts[source.id] = draft
                    write(root / "ingestion" / (source.id + ".json"), receipt)
                    print("INGEST", source.id, job.status, job.error_code, flush=True)
            if prepare_callback is not None:
                bindings, drafts = prepare_callback(data, bindings, drafts, workspace, kb.id, jobs, root)
            from real_retrieval_metrics import map_gold, score_execution

            mapping = map_gold(data, bindings, drafts, workspace, kb.id)
            write(root / "gold-mapping.json", mapping)
            frozen.update(
                bindings=[
                    dict(
                        source=b.source.model_dump(mode="json"),
                        version=b.document_version_id,
                        canonical=b.canonical_sha256,
                        index=b.index_name,
                        index_sha=b.index_identity_sha256,
                    )
                    for b in bindings
                ],
                mapping_sha=digest(mapping),
            )
            write(root / "baseline-manifest.json", frozen)
            ref = ArtifactRef(id="precision-v6-real-baseline", version="1", sha256=digest(frozen))
            if callback is not None:
                callback(data, inputs, bindings, drafts, workspace, kb.id, owner, mapping, ref)
                return
            singles = [r for r in inputs if r["execution_class"] == "SINGLE_TURN_RETRIEVAL"]
            smoke = [
                singles[0],
                next(r for r in singles if "quic" in r["case_id"]),
                next(r for r in singles if "mqtt" in r["case_id"]),
            ]
            for row in smoke:
                execute(root, row, "smoke", bindings, workspace, kb.id, ref)
            results = []
            for row in inputs:
                if row["execution_class"] in {"MULTI_TURN_RETRIEVAL", "AGENT_TOOL_TASK"}:
                    result = dict(
                        input=row,
                        status="NOT_RUN",
                        reason="new_model_interpretation_or_tool_decision_not_authorized",
                        actual_answer=None,
                        human_assessment=None,
                        judge_assessment=None,
                    )
                    write(root / "baseline" / (row["case_id"] + ".json"), result)
                else:
                    result = execute(root, row, "baseline", bindings, workspace, kb.id, ref)
                results.append(result)
            scores = [score_execution(r, mapping) for r in results]
            write(root / "baseline-scores.json", scores)
            # Choose at most one candidate after frozen baseline, using measured loss.
            losses = [s for s in scores if s.get("rrf_lost_ranges")]
            if losses:
                hypothesis = dict(
                    factor="rerank_pool_size",
                    baseline=20,
                    candidate=60,
                    rationale="Exact Gold present in real branch union was lost at RRF cutoff",
                    cases=[s["case_id"] for s in losses],
                    fixed_manifest_sha=digest(frozen),
                    planned_cases=[r["case_id"] for r in singles],
                    default_change=False,
                )
                write(root / "ablation-preregistration.json", hypothesis)
                candidate = [
                    execute(root, r, "pool60", bindings, workspace, kb.id, ref, pool=60) for r in singles
                ]
                write(root / "pool60-scores.json", [score_execution(r, mapping) for r in candidate])
            else:
                write(
                    root / "ablation-not-run.json",
                    dict(reason="No observed RRF span loss supports pool experiment"),
                )
            for repeat in range(2):
                for row in singles:
                    execute(root, row, "repeat-" + str(repeat + 1), bindings, workspace, kb.id, ref)
            with httpx.Client(trust_env=False) as client:
                write(root / "model-health-final.json", client.get(config.model_url + "/health").json())
            assert model_identity() == models
            write(
                root / "complete.json",
                dict(
                    baseline=len(results),
                    ready=len(bindings),
                    provider=0,
                    judge=0,
                    model_hashes_unchanged=True,
                ),
            )
        finally:
            # Preserve the actual durable rows before removing our UUID database.
            pg = load(root.parent / "environment-01/verified.json")["resources"][0]
            with (root / "database.pgdump").open("xb") as out:
                subprocess.run(
                    ["docker", "exec", pg["id"], "pg_dump", "-U", "postgres", "-Fc", owner.name],
                    stdout=out,
                    stderr=subprocess.PIPE,
                    check=True,
                    timeout=180,
                )
            removed = []
            with transaction() as db:
                require_owned_database(db.connection())
                for index in db.scalars(select(IndexRow).where(IndexRow.job_id.in_(jobs))):
                    job = db.get(IngestionJobRow, index.job_id)
                    v = db.get(VersionRow, index.version_id)
                    assert (
                        job.id in jobs and job.document_version_id == v.id and index.workspace_id == workspace
                    )
                    assert index.fence <= job.fence
                    if ext.client.collection_exists(index.name):
                        ext.client.delete_collection(index.name)
                        removed.append(index.name)
            assert sorted(c.name for c in ext.client.get_collections().collections) == original_collections
            write(root / "index-cleanup.json", dict(removed=removed, original_collections_preserved=True))
            ext.client.close()
    write(root / "database-cleanup.json", dict(owned_database_removed=True))


if __name__ == "__main__":
    os.environ["DEEPSEEK_API_KEY"] = ""
    main()
