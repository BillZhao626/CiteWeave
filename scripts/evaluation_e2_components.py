"""Owned E2 UUID database and exact attempt indices using product ingestion.

Raw configuration/receipts stay ignored. No application migration or provider call.
Cleanup requires the original ownership receipt and exact durable job/version/fence
index readback; no prefix-wide collection deletion or global Docker operation.
"""

import argparse
import json
import re
import time
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from citeweave import catalog, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.db import engine, migrate, transaction
from citeweave.document_profiles import PARSER_REVISION
from citeweave.domain import IndexRow, IngestionJobRow, KnowledgeBaseRow, VersionRow
from citeweave.evaluation.foundation.contracts import Source, digest
from citeweave.evaluation.foundation.e2_runtime import ReceiptStore, require_isolated_database
from citeweave.evaluation.foundation.real_evidence import load_pg_binding
from citeweave.evidence import digest as bytes_digest
from citeweave.index import QdrantIndex
from citeweave.ingestion import run_ingestion
from citeweave.settings import ROOT, settings
from citeweave.structural_ingestion import load_published


def owned(root):
    root = Path(root)
    if any(p.is_symlink() or p.is_junction() for p in (root, *root.parents)):
        raise ValueError("e2_ownership_path_unsafe")
    root = Path(root).resolve()
    if not root.is_relative_to((ROOT / ".runtime/evaluation/e2").resolve()):
        raise ValueError("e2_ignored_output_required")
    owner = json.loads((root / "owner.json").read_text(encoding="utf8"))
    if not re.fullmatch(r"cw_conversation_test_[0-9a-f]{32}", owner["database"]):
        raise ValueError("e2_owned_uuid_database_required")
    UUID(owner["database"].removeprefix("cw_conversation_test_"))
    created = json.loads((root / "database-created.json").read_bytes())
    proof = json.loads((root / "ownership-proof.json").read_bytes())
    baseline = json.loads((root.parent / "resources-before.json").read_bytes())
    if (
        created["database"] != owner["database"]
        or owner["database"] in baseline["databases"]
        or proof
        != dict(
            owner_sha256=digest(owner),
            created_sha256=digest(created),
            baseline_sha256=digest(baseline),
            database=owner["database"],
        )
    ):
        raise ValueError("e2_database_creation_ownership_unproven")
    return root, owner


def activate(root):
    root, owner = owned(root)
    config = settings()
    base = make_url(config.db_url())
    if base.host not in {"127.0.0.1", "localhost", "::1"} or base.database == owner["database"]:
        raise ValueError("e2_original_local_database_config_required")
    engine.cache_clear()
    config.database_url = SecretStr(
        base.set(database=owner["database"]).render_as_string(hide_password=False)
    )
    config.blob_root = root / "blobs"
    with transaction() as db:
        require_isolated_database(db, owner["database"])
    return root, owner, base


def create(root):
    store = ReceiptStore(root)
    config = settings()
    base = make_url(config.db_url())
    if base.host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("e2_local_database_required")
    owner = dict(
        database="cw_conversation_test_" + uuid4().hex,
        workspace_id=str(uuid4()),
        kb_id=None,
        purpose="E2 Development only",
        application_database=base.database,
    )
    store.write("owner", owner)
    baseline = json.loads((store.root.parent / "resources-before.json").read_bytes())
    if owner["database"] in baseline["databases"]:
        raise ValueError("e2_database_preexisted")
    admin = create_engine(base, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    try:
        with admin.connect() as db:
            db.execute(text('CREATE DATABASE "' + owner["database"] + '"'))
        created = dict(database=owner["database"])
        store.write("database-created", created)
        store.write(
            "ownership-proof",
            dict(
                owner_sha256=digest(owner),
                created_sha256=digest(created),
                baseline_sha256=digest(baseline),
                database=owner["database"],
            ),
        )
    finally:
        admin.dispose()
    activate(root)
    migrate()
    kb, _ = catalog.create_kb(
        UUID(owner["workspace_id"]), schemas.KnowledgeBaseCreate(name="E2 public Development"), uuid4().hex
    )
    store.write("kb", dict(workspace_id=owner["workspace_id"], kb_id=str(kb.id)))
    print(json.dumps(dict(database=owner["database"], workspace_id=owner["workspace_id"], kb_id=str(kb.id))))


def ingest(root, manifest):
    root, owner, _ = activate(root)
    store = ReceiptStore(root)
    kb = json.loads((root / "kb.json").read_text(encoding="utf8"))
    recipes = json.loads(Path(manifest).read_text(encoding="utf8"))
    store.write(
        "source-recipe",
        dict(
            sources=recipes,
            recipe_sha256=digest(recipes),
            script_sha256=bytes_digest(Path(__file__).read_bytes()),
        ),
    )
    bindings = []
    for row in recipes:
        source = Source.model_validate(row["source"])
        path = Path(row["path"]).resolve()
        if not path.is_relative_to((ROOT / ".runtime/evaluation").resolve()):
            raise ValueError("e2_local_public_source_path_required")
        data = path.read_bytes()
        if bytes_digest(data) != source.sha256:
            raise ValueError("e2_source_hash_conflict")
        result = catalog.upload(
            UUID(owner["workspace_id"]),
            UUID(kb["kb_id"]),
            data,
            path.name,
            row["license_tag"],
            uuid4().hex,
            None,
            "general-text-pdf-v1",
        )
        store.write(
            "upload-" + source.id,
            dict(
                job_id=str(result.job.id),
                version_id=str(result.version.id),
                document_id=str(result.version.document_id),
                source=source.model_dump(mode="json"),
            ),
        )
        started = time.perf_counter()
        run_ingestion(str(result.job.id))
        with transaction() as db:
            require_isolated_database(db, owner["database"])
            job = db.get(IngestionJobRow, result.job.id)
            version = db.get(VersionRow, result.version.id)
            store.write(
                "ingestion-" + source.id,
                dict(
                    status=job.status,
                    error_code=job.error_code,
                    events=job.events,
                    collection=version.index_collection,
                    fence=job.fence,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                ),
            )
            if job.status != "READY" or version.status != "READY":
                raise ValueError("e2_ingestion_not_ready")
            binding = load_pg_binding(
                db,
                LocalBlobStore(settings().blob_root),
                source,
                workspace_id=UUID(owner["workspace_id"]),
                kb_id=UUID(kb["kb_id"]),
                version_id=version.id,
                expected_index=version.index_collection,
                expected_canonical=version.canonical_key,
                expected_parser=PARSER_REVISION,
            )
            index = db.get(IndexRow, version.index_collection)
            draft = load_published(db, index.artifact_id)
            external = QdrantIndex()
            try:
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
                    dict(workspace_id=owner["workspace_id"], kb_id=kb["kb_id"], version_id=str(version.id)),
                )
                count = external.client.count(index.name, exact=True).count
            finally:
                external.client.close()
            store.write("binding-" + source.id, dict(binding=binding.model_dump(mode="json"), children=count))
            bindings.append(binding.model_dump(mode="json"))
        print(json.dumps(dict(source_id=source.id, status="READY", children=count)), flush=True)
    store.write("bindings", bindings)


def cleanup(root):
    root, owner, base = activate(root)
    store = ReceiptStore(root)
    exact = []
    with transaction() as db:
        require_isolated_database(db, owner["database"])
        kb = json.loads((root / "kb.json").read_bytes())
        knowledge_bases = list(db.scalars(select(KnowledgeBaseRow)))
        if (
            len(knowledge_bases) != 1
            or str(knowledge_bases[0].id) != kb["kb_id"]
            or str(knowledge_bases[0].workspace_id) != owner["workspace_id"]
            or kb["workspace_id"] != owner["workspace_id"]
        ):
            raise ValueError("e2_database_kb_ownership_unproven")
        jobs = list(db.scalars(select(IngestionJobRow)))
        uploads = [json.loads(p.read_bytes()) for p in root.glob("upload-*.json")]
        if {str(j.id) for j in jobs} != {u["job_id"] for u in uploads}:
            raise ValueError("e2_unregistered_ingestion_job")
        for job in jobs:
            version = db.get(VersionRow, job.document_version_id)
            for index in db.scalars(select(IndexRow).where(IndexRow.version_id == version.id)):
                # Same exact constructor as the fenced ingestion lifecycle.
                expected = f"cw3_v{version.id.hex}_j{job.id.hex}_f{index.fence}"
                if index.name != expected or index.job_id != job.id or index.fence > job.fence:
                    raise ValueError("e2_exact_attempt_collection_unproven")
                if str(index.workspace_id) != owner["workspace_id"]:
                    raise ValueError("e2_index_ownership_conflict")
                exact.append(index.name)
    store.write("cleanup-plan", dict(database=owner["database"], exact_collections=exact))
    external = QdrantIndex()
    try:
        current = {c.name for c in external.client.get_collections().collections}
        for name in exact:
            if name in current:
                external.client.delete_collection(name)
        if set(exact) & {c.name for c in external.client.get_collections().collections}:
            raise ValueError("e2_cleanup_collection_remaining")
    finally:
        external.client.close()
    engine().dispose()
    engine.cache_clear()
    admin = create_engine(base, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    try:
        with admin.connect() as db:
            db.execute(text('DROP DATABASE "' + owner["database"] + '"'))
    finally:
        admin.dispose()
    store.write("cleanup-complete", dict(database=owner["database"], deleted_exact_collections=exact))
    print(json.dumps(dict(cleaned_database=owner["database"], collections=len(exact))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create", "ingest", "cleanup"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sources", type=Path)
    args = parser.parse_args()
    if args.action == "create":
        create(args.output)
    elif args.action == "ingest":
        if not args.sources:
            parser.error("--sources is required for ingest")
        ingest(args.output, args.sources)
    else:
        cleanup(args.output)


if __name__ == "__main__":
    main()
