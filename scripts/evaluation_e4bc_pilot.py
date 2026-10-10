"""Distinct E4BC diagnostic using E3-owned PG and unchanged product Runtime.

No E2 replay, production repair, Human promotion or Judge dispatch. A rejection
stops all remaining planned turns, including completed-transport UNKNOWN results.
"""

import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from evaluation_e4bc import ORDER, fresh_output, load, pilot_manifest, preflight
from sqlalchemy import select

from citeweave import catalog, conversations, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.db import migrate, transaction
from citeweave.document_profiles import PARSER_REVISION
from citeweave.domain import IndexRow, IngestionJobRow, VersionRow
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.database_safety import (
    owned_database,
    require_owned_database,
    test_admin_url,
)
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import ExecutionLimits, ReceiptStore, execute_task
from citeweave.evaluation.foundation.gold_workflow import ReviewPacket
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.real_evidence import load_pg_binding
from citeweave.index import QdrantIndex
from citeweave.ingestion import run_ingestion
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT, settings
from citeweave.structural_ingestion import load_published
from citeweave.trace import runtime_config

PRICE_URL = "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/"


def model_weights():
    result = {}
    for model, record in load(ROOT / ".runtime/models.json").items():
        base = Path(record["local_path"])
        files = {}
        for file in sorted(base.rglob("*")):
            if (
                file.is_file()
                and file.suffix in {".json", ".safetensors", ".model"}
                and "onnx" not in file.parts
            ):
                if not file.resolve().is_relative_to((ROOT / ".cache").resolve()):
                    raise ValueError("e4bc_model_file_outside_cache")
                value = hashlib.sha256()
                with file.open("rb") as stream:
                    while chunk := stream.read(1024 * 1024):
                        value.update(chunk)
                files[file.relative_to(base).as_posix()] = value.hexdigest()
        if "model.safetensors" not in files or "tokenizer.json" not in files:
            raise ValueError("e4bc_model_weights_missing")
        result[model] = dict(revision=record["revision"], license=record["license"], files=files)
    if set(result) != {"intfloat/multilingual-e5-small", "BAAI/bge-reranker-v2-m3"}:
        raise ValueError("e4bc_model_set_changed")
    return result


def validate_manifest(prepared, manifest):
    dataset = Dataset.model_validate(manifest["dataset"])
    if set(t.id for t in dataset.tasks) != set(ORDER) or len(dataset.tasks) != len(ORDER):
        raise ValueError("e4bc_pilot_task_set_conflict")
    packets = [ReviewPacket.model_validate(load(prepared / t.id / "packet.json")) for t in dataset.tasks]
    for task, packet in zip(dataset.tasks, packets, strict=True):
        if packet.task != task or manifest["gold"][task.id]["sha256"] != digest(packet.proposed_gold):
            raise ValueError("e4bc_pilot_gold_task_identity_conflict")
    if manifest != pilot_manifest(dataset, packets, load(prepared / "scope-register.json")):
        raise ValueError("e4bc_pilot_authority_identity_conflict")
    return dataset


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active, self.rows, self.row, self.cell = False, [], [], ""

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in {"td", "th"}:
            self.active, self.cell = True, ""

    def handle_data(self, value):
        if self.active:
            self.cell += value

    def handle_endtag(self, tag):
        if tag in {"td", "th"}:
            self.row.append(re.sub(r"\s+", "", self.cell))
            self.active = False
        if tag == "tr" and self.row:
            self.rows.append(self.row)


def price_identity(raw):
    """Fail closed if the official model column/rates differ from product accounting."""
    parser = Table()
    parser.feed(raw.decode("utf8"))
    if not parser.rows or parser.rows[0][1:] != ["deepseek-flash(1)", "deepseek-v4-pro"]:
        raise ValueError("official_price_model_columns_changed")
    versions = next((r[1:] for r in parser.rows if r[0] == "模型版本"), None)
    peaks = [r[1] for r in parser.rows if r[0] == "高峰时段"]
    if versions != ["DeepSeek-V4.1-Flash", "DeepSeek-V4-Pro-0813"] or peaks != ["0.04元", "2元", "8元"]:
        raise ValueError("official_price_or_alias_changed")
    return dict(
        url=PRICE_URL,
        raw_sha256=hashlib.sha256(raw).hexdigest(),
        checked_at=datetime.now(timezone.utc).isoformat(),
        requested_model="deepseek-flash",
        served_alias=versions[0],
        backend_revision="NOT_PINNABLE",
        peak_cache_miss_cny_per_million=2,
        peak_output_cny_per_million=8,
        product_rate_revision="deepseek-flash-CNY-2026-09-13",
    )


def load_admin_config(path):
    path = Path(path).absolute()
    if any(
        p.is_symlink() or p.is_junction() for p in (path, *path.parents)
    ) or not path.resolve().is_relative_to((ROOT / ".runtime").resolve()):
        raise ValueError("local_ignored_test_admin_config_required")
    value = load(path)
    test_admin_url(value["CW_TEST_POSTGRES_ADMIN_URL"])
    os.environ["CW_TEST_POSTGRES_ADMIN_URL"] = value["CW_TEST_POSTGRES_ADMIN_URL"]


class LocalStore(ReceiptStore):
    def __init__(self, root):
        self.root = Path(root).absolute()
        if any(
            p.is_symlink() or p.is_junction() for p in (self.root, *self.root.parents)
        ) or not self.root.resolve().is_relative_to((ROOT / ".runtime/evaluation/e3").resolve()):
            raise ValueError("e4bc_ignored_receipt_path_required")
        self.root = self.root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)


def stop_reason(record):
    if record["status"] != "ACCEPTED" or not record["accepted"]:
        return "execution_" + record["status"].lower()
    if record.get("observation_errors") or not record.get("component_traces"):
        return "trace_unavailable"
    if any(p["status"] != "COMPLETED" for p in record.get("provider", ())):
        return "provider_outcome_unresolved"
    if any(p["state"] != "COMPLETED" for p in record.get("provider_durable", {}).get("phases", ())):
        return "durable_provider_outcome_unresolved"
    return None


def write_bindings(store, bindings):
    store.write("bindings", [b.model_dump(mode="json") for b in bindings])


def snapshot_collections(client):
    return {
        c.name: dict(
            config_sha256=digest(client.get_collection(c.name).config.model_dump(mode="json")),
            points=client.count(c.name, exact=True).count,
        )
        for c in client.get_collections().collections
    }


def cleanup_indices(owner, registered_jobs, before, client, store):
    exact = []
    with transaction() as db:
        require_owned_database(db.connection())
        jobs = list(db.scalars(select(IngestionJobRow)))
        if {str(j.id) for j in jobs} != set(registered_jobs):
            raise ValueError("e4bc_cleanup_job_registration_mismatch")
        for job in jobs:
            for index in db.scalars(select(IndexRow).where(IndexRow.job_id == job.id)):
                expected = f"cw3_v{index.version_id.hex}_j{job.id.hex}_f{index.fence}"
                if index.name != expected or index.name in before or index.fence > job.fence:
                    raise ValueError("e4bc_cleanup_exact_collection_ownership_unproven")
                exact.append(index.name)
    store.write(
        "cleanup-plan", dict(database=owner.name, oid=owner.oid, marker=owner.marker, exact_collections=exact)
    )
    current = {c.name for c in client.get_collections().collections}
    for name in exact:
        if name in current:
            client.delete_collection(name)
    after = snapshot_collections(client)
    if before != after:
        raise ValueError("e4bc_original_collection_metadata_changed")
    store.write("collections-after", after)


def run(prepared, output, tokenizer, source_commit):
    admission = preflight()
    if admission["blocks"]:
        raise ValueError("e4bc_explicit_configuration_required")
    manifest = load(prepared / "pilot-manifest.json")
    dataset = validate_manifest(prepared, manifest)
    accounting = DeepSeekAccounting(tokenizer)
    output = fresh_output(output)
    store = LocalStore(output)
    with httpx.Client(trust_env=False, timeout=20) as transport:
        response = transport.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
        store.bytes("official-price.html", response.content)
        store.write("price-verification", price)
        health = transport.get(settings().model_url + "/health").json()
        if health["status"] != "ready" or health["embedding"]["model"] != "intfloat/multilingual-e5-small":
            raise ValueError("e4bc_real_local_models_not_ready")
        store.write("model-health", health)
    configuration = dict(
        id="e4bc-product-configuration",
        version="1",
        runtime=runtime_config("telecom-structural-v1"),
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
            rubric_sha256=manifest["rubric"]["sha256"],
            configuration_sha256=digest(configuration),
        ),
    )
    store.write("certificate", certificate)
    store.write("manifest", manifest)
    store.write("configuration", configuration)
    original_blobs = settings().blob_root
    settings().blob_root = output / "blobs"
    sources = {
        s["id"]: s
        for s in load(ROOT / ".runtime/evaluation/e2/session-20261010/sources/source-manifest.json")
    }
    external = QdrantIndex()
    before = snapshot_collections(external.client)
    store.write("collections-before", before)
    records, stop, budget, jobs = [], None, None, []
    try:
        with owned_database() as owner:
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            migrate()
            workspace = uuid4()
            kb, _ = catalog.create_kb(
                workspace, schemas.KnowledgeBaseCreate(name="E4BC Development diagnostic"), uuid4().hex
            )
            bindings = []
            try:
                for source in dataset.sources:
                    recipe = sources[source.id]
                    path = Path(recipe["path"]).resolve()
                    if (
                        not path.is_relative_to((ROOT / ".runtime/evaluation").resolve())
                        or path.is_symlink()
                        or hashlib.sha256(path.read_bytes()).hexdigest() != source.sha256
                    ):
                        raise ValueError("e4bc_frozen_source_bytes_required")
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
                            job=str(upload.job.id),
                            version=str(upload.version.id),
                            source=source.model_dump(mode="json"),
                        ),
                    )
                    run_ingestion(str(upload.job.id))
                    with transaction() as db:
                        require_owned_database(db.connection())
                        version = db.get(VersionRow, upload.version.id)
                        job = db.get(IngestionJobRow, upload.job.id)
                        store.write(
                            "ingestion-" + source.id,
                            dict(
                                status=job.status,
                                error_code=job.error_code,
                                events=job.events,
                                collection=version.index_collection,
                            ),
                        )
                        if job.status != "READY" or version.status != "READY":
                            raise ValueError("e4bc_ingestion_not_durably_ready")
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
                    store.write(
                        "index-verification-" + source.id,
                        dict(
                            collection=index.name,
                            child_count=len(draft["children"]),
                            version_id=str(upload.version.id),
                            authority="POSTGRESQL_READY_AND_EXACT_EXTERNAL_CHILD_VERIFICATION",
                        ),
                    )
                    store.write("binding-" + source.id, binding)
                    print(
                        json.dumps(dict(source=source.id, status="READY", children=len(draft["children"]))),
                        flush=True,
                    )
                write_bindings(store, bindings)
                deadline = min(
                    datetime.now(timezone.utc) + timedelta(minutes=30),
                    datetime(2026, 10, 10, 15, 59, tzinfo=timezone.utc),
                )
                budget = CampaignBudget(
                    output / "budget",
                    CampaignGrant(
                        id=manifest["id"] + "-" + uuid4().hex,
                        manifest_sha256=digest(manifest),
                        journal_directory=output / "budget",
                        owned_database=owner.name,
                        expires_at=deadline,
                        rag_calls=24,
                        judge_calls=0,
                        input_tokens=288000,
                        output_tokens=73728,
                        max_yuan=Decimal(20),
                        judge_yuan=Decimal(0),
                        pilot_calls=16,
                        pilot_yuan=Decimal(20),
                    ),
                )
                store.write("grant", budget.grant)
                lim = manifest["limits"]
                limits = ExecutionLimits.model_validate({k: lim[k] for k in ExecutionLimits.model_fields})
                config_ref = ArtifactRef(id=configuration["id"], version="1", sha256=digest(configuration))

                def guard():
                    verify_identity(ROOT, certificate)
                    if (
                        datetime.now(timezone.utc) - datetime.fromisoformat(price["checked_at"])
                    ).total_seconds() > 3600:
                        raise ValueError("e4bc_price_verification_expired")
                    if settings().deepseek_model != manifest["requested_model"]:
                        raise ValueError("e4bc_requested_model_drift")
                    with transaction() as db:
                        require_owned_database(db.connection())

                tasks = {t.id: t for t in dataset.tasks}
                previous = {}
                for task_id in ORDER:
                    if stop:
                        record = dict(task_id=task_id, status="NOT_RUN", accepted=False, reason=stop)
                    else:
                        prerequisite = manifest["prerequisites"].get(task_id)
                        prior = previous.get(prerequisite)
                        if prerequisite and (not prior or not prior["accepted"]):
                            record = dict(
                                task_id=task_id,
                                status="NOT_RUN",
                                accepted=False,
                                reason="closed_loop_prefix_not_accepted",
                            )
                        else:
                            guard()
                            conversation_id = (
                                UUID(prior["conversation_id"])
                                if prior
                                else conversations.create(workspace, "e4bc-" + uuid4().hex).id
                            )
                            head = UUID(prior["acceptance_id"]) if prior else None
                            record = execute_task(
                                tasks[task_id],
                                dict(mode=manifest["modes"][task_id], previous_task_id=prerequisite),
                                bindings,
                                conversation_id=conversation_id,
                                expected_head=head,
                                store=store,
                                budget=budget,
                                accounting=accounting,
                                limits=limits,
                                campaign_id=budget.grant.id,
                                dataset_sha256=digest(dataset),
                                configuration=config_ref,
                                pilot=task_id in ORDER[:8],
                                guard=guard,
                            )
                            stop = stop_reason(record)
                    if record["status"] == "NOT_RUN":
                        store.write("execution-" + task_id, record)
                    records.append(record)
                    previous[task_id] = record
                    print(json.dumps(dict(task=task_id, status=record["status"], stop=stop)), flush=True)
            except Exception as exc:
                stop = "local_" + type(exc).__name__.lower()
                raise
            finally:
                cleanup_indices(owner, jobs, before, external.client, store)
        store.write("cleanup-complete", dict(uuid_database_removed=True, original_collections_unchanged=True))
    finally:
        settings().blob_root = original_blobs
        external.client.close()
        store.write(
            "pilot-summary",
            dict(
                manifest_sha256=digest(manifest),
                planned=9,
                attempted=len([r for r in records if r["status"] != "NOT_RUN"]),
                accepted=sum(r["status"] == "ACCEPTED" for r in records),
                unknown=sum(r["status"] == "UNKNOWN" for r in records),
                failed=sum(r["status"] not in {"ACCEPTED", "UNKNOWN", "NOT_RUN"} for r in records),
                not_run=9 - sum(r["status"] != "NOT_RUN" for r in records),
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
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    parser.add_argument("--test-config", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    load_admin_config(args.test_config)
    try:
        run(args.prepared, args.output, args.tokenizer, args.source_commit)
    except Exception as exc:
        # Never emit provider bodies, configuration, DSN or request payloads.
        code = safe_error_code(exc)
        if isinstance(exc, ValueError) and re.fullmatch(r"e4bc_[a-z_]{1,100}", str(exc)):
            code = str(exc)
        receipt = dict(status="STOPPED", error_class=type(exc).__name__, error_code=code)
        receipt["frames"] = []
        tb = exc.__traceback__
        while tb:
            frame = Path(tb.tb_frame.f_code.co_filename).resolve()
            if frame.is_relative_to(ROOT):
                receipt["frames"].append(dict(file=frame.relative_to(ROOT).as_posix(), line=tb.tb_lineno))
            tb = tb.tb_next
        if args.output.is_dir() and not (args.output / "failure.json").exists():
            LocalStore(args.output).write("failure", receipt)
        print(json.dumps(receipt))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
