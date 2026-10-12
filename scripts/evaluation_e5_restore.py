"""Restore only a hash-verified E5 export into a fresh proven owned database/index."""

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

from evaluation_e4bc import load
from evaluation_e4bc_pilot import cleanup_indices, load_admin_config, snapshot_collections
from evaluation_e5_dev import RUN, E5Store, ablations
from qdrant_client import QdrantClient
from qdrant_client import models as qm
from sqlalchemy import select

from citeweave.blobs import LocalBlobStore
from citeweave.db import transaction
from citeweave.domain import IndexRow, IngestionJobRow
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding, verify_pg_binding
from citeweave.index import QdrantIndex
from citeweave.settings import settings
from citeweave.structural_ingestion import load_published


def run(
    output, controls_only=False, *, work=None, store_factory=E5Store, environment=None, restore_timeout=None
):
    if output.exists():
        raise ValueError("e5_fresh_restore_output_required")
    store = store_factory(output)
    exported = RUN / "owned-ingestion-snapshot-01"
    snap = load(exported / "snapshot.json")
    environment = environment or RUN / "environment-01"
    env = load(environment / "verified.json")
    for resource in env["resources"]:
        actual = json.loads(subprocess.check_output(["docker", "inspect", resource["id"]]))[0]
        if (
            actual["Id"] != resource["id"]
            or actual["Config"]["Labels"][resource["label"]] != resource["owner"]
            or actual["Config"]["Image"] != resource["image"]
        ):
            raise ValueError("e5_restore_service_ownership_mismatch")
    if not snap["export_complete"]:
        raise ValueError("e5_complete_snapshot_required")
    for name, sha in snap["files"].items():
        path = exported / name
        if (
            path.parent != exported
            or path.is_symlink()
            or hashlib.sha256(path.read_bytes()).hexdigest() != sha
        ):
            raise ValueError("e5_restore_export_hash_mismatch")
    raw = load(RUN / "attempt-01/bindings.json")
    if digest(raw) != snap["bindings_sha256"]:
        raise ValueError("e5_restore_binding_hash_mismatch")
    bindings = [ProductEvidenceBinding.model_validate(b) for b in raw]
    dataset = Dataset.model_validate(load(RUN / "preregistration.json")["dataset"])
    if controls_only:
        tasks = {t.id: t for t in dataset.tasks}
        cases = (
            (
                "negative-should-not",
                "e2-normative-must",
                "In RFC2119, when may SHOULD NOT or NOT RECOMMENDED behavior be acceptable, and what must be weighed?",
            ),
            ("negative-must-not", "e2-normative-must", "In RFC2119, what do MUST NOT and SHALL NOT mean?"),
            (
                "http-header-condition",
                "e2-combine-partials",
                "In RFC9111, when combining stored responses, how MUST a cache update their header fields?",
            ),
            (
                "http-host-condition",
                "e2-version-invalidation-boundary",
                "According to RFC2616 section 13.9, what host condition limits invalidation of Location and Content-Location URIs?",
            ),
        )
        dataset = dataset.model_copy(
            update={
                "id": "e5-negative-retrieval-controls",
                "tasks": tuple(
                    tasks[base].model_copy(update={"id": identity, "question": question})
                    for identity, base, question in cases
                ),
            }
        )
        store.write(
            "control-manifest",
            dict(
                dataset=dataset.model_dump(mode="json"),
                type="PROVIDER_FREE_RETRIEVAL_ADVERSE_CONTROLS",
                gold_hints_sent=False,
                provider_calls=0,
            ),
        )
    load_admin_config(environment / "test-admin.json")
    settings().qdrant_url = load(environment / "qdrant-owned.json")["url"]
    original = settings().blob_root
    settings().blob_root = Path(snap["blob_directory"])
    external = QdrantIndex()
    if restore_timeout is not None:
        if not 8 <= restore_timeout <= 60:
            raise ValueError("e5_bounded_snapshot_restore_timeout_required")
        external.client.close()
        external.client = QdrantClient(url=settings().qdrant_url, timeout=restore_timeout)
        store.write("restore-environment", dict(local_index_timeout_seconds=restore_timeout, retries=0))
    before = snapshot_collections(external.client)
    if before:
        raise ValueError("e5_restore_requires_empty_owned_index")
    started = time.perf_counter()
    try:
        with owned_database() as owner:
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            with transaction() as db:
                require_owned_database(db.connection())
            pg = env["resources"][0]
            # No create/clean/database switch in a verified custom-format owned dump.
            with (exported / "owned-ingestion.pgdump").open("rb") as stream:
                result = subprocess.run(
                    [
                        "docker",
                        "exec",
                        "-i",
                        pg["id"],
                        "pg_restore",
                        "-U",
                        "postgres",
                        "-d",
                        owner.name,
                        "--no-owner",
                        "--no-privileges",
                        "--exit-on-error",
                        "--role=" + owner.url.username,
                    ],
                    stdin=stream,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=120,
                )
            if result.returncode:
                store.write(
                    "restore-error", dict(error="owned_pg_restore_failed", returncode=result.returncode)
                )
                raise RuntimeError("e5_owned_pg_restore_failed")
            jobs = []
            try:
                with transaction() as db:
                    require_owned_database(db.connection())
                    jobs = [str(j.id) for j in db.scalars(select(IngestionJobRow))]
                    if len(jobs) != 6:
                        raise ValueError("e5_restore_exact_ingestion_jobs_required")
                for b in bindings:
                    points = load(exported / (b.source.id + "-points.json"))
                    if (
                        points["index_name"] != b.index_name
                        or len(points["points"]) != snap["counts"][b.source.id]
                    ):
                        raise ValueError("e5_restore_external_snapshot_mismatch")
                    with transaction() as db:
                        require_owned_database(db.connection())
                        verify_pg_binding(db, LocalBlobStore(settings().blob_root), b)
                        index = db.get(IndexRow, b.index_name)
                        job = db.get(IngestionJobRow, index.job_id)
                        if b.index_name != f"cw3_v{index.version_id.hex}_j{job.id.hex}_f{index.fence}":
                            raise ValueError("e5_restore_attempt_ownership_mismatch")
                        draft = load_published(db, index.artifact_id)
                    cfg = points["config"]["params"]
                    external.client.create_collection(
                        b.index_name,
                        vectors_config=cfg["vectors"],
                        sparse_vectors_config=cfg["sparse_vectors"],
                    )
                    for start in range(0, len(points["points"]), 128):
                        batch = [
                            qm.PointStruct(id=p["id"], vector=p["vector"], payload=p["payload"])
                            for p in points["points"][start : start + 128]
                        ]
                        external.client.upsert(b.index_name, batch, wait=True)
                    external.verify_children(
                        b.index_name,
                        draft["children"],
                        dict(
                            unit_kind=index.unit_kind,
                            artifact_id=str(index.artifact_id),
                            index_profile_hash=index.index_profile_hash,
                            embedding_identity=index.embedding_identity,
                            bm25_hash=index.bm25_hash,
                        ),
                        dict(workspace_id=b.workspace_id, kb_id=b.kb_id, version_id=b.document_version_id),
                    )
                    print(
                        json.dumps(dict(source=b.source.id, restored_children=len(draft["children"]))),
                        flush=True,
                    )
                store.write(
                    "restore-verified",
                    dict(
                        snapshot_sha256=digest(snap),
                        binding_sha256=digest(raw),
                        points=sum(snap["counts"].values()),
                        restore_seconds=time.perf_counter() - started,
                        exact_pg_ready_blobs_and_external_children=True,
                        original_snapshot_rewritten=False,
                        provider_calls=0,
                    ),
                )
                if work is not None:
                    work(dataset, bindings, store, owner, external)
                else:
                    ablations(
                        dataset,
                        bindings,
                        store,
                        ArtifactRef(
                            id="e5-restored-config",
                            version="1",
                            sha256=digest(load(RUN / "attempt-01/configuration.json")),
                        ),
                    )
            finally:
                cleanup_indices(owner, jobs, before, external.client, store)
        store.write(
            "finished",
            dict(
                database_dropped=True,
                collections_restored_to=before,
                **(
                    dict(provider_calls=0)
                    if work is None
                    else dict(restore_provider_calls=0, callback_accounting="SEE_CALLBACK_BUDGET_RECEIPTS")
                ),
            ),
        )
    finally:
        settings().blob_root = original
        external.client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--controls-only", action="store_true")
    args = parser.parse_args()
    run(args.output, args.controls_only)
