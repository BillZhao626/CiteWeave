"""Restore only this task's owned snapshot for a bounded second iteration."""

import argparse
import cProfile
import hashlib
import json
import pstats
import subprocess
import time
from uuid import UUID

import httpx
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from qdrant_client import models as qm
from real_e2e_environment import RUN, docker, load, write
from real_e2e_execution import Store, campaign
from real_retrieval_baseline import DATA

from citeweave.blobs import LocalBlobStore
from citeweave.db import transaction
from citeweave.domain import IndexRow, IngestionJobRow, VersionRow
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.dataset_preparation import load_preparation
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding, verify_pg_binding
from citeweave.index import QdrantIndex
from citeweave.settings import settings
from citeweave.structural_ingestion import load_published


def provider_free_probes(out, workspace, kb, bindings, inputs):
    """One exact citation replay and one finite retrieval timing observation."""
    from citeweave.answering import validate_citations
    from citeweave.citation_normalization import normalize_observed_citations
    from citeweave.conversation_contract import Scope
    from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
    from citeweave.conversation_models import ConversationRunRow
    from citeweave.evaluation.foundation.live_observation import RecordingGateway
    from citeweave.operational_trace import safe_error_code

    config = settings()
    config.structural_rerank_pool_size = 60
    config.structural_fallback_paragraph_completion = True
    config.structural_paragraph_budget_order = True
    try:
        for suffix in ("quic-key-discard-recovery", "mqtt-expiry-separation"):
            cid = "cw-primary-" + suffix
            row = next(r for r in inputs if r["case_id"] == cid)
            scope = Scope(
                kb_id=kb,
                version_ids=tuple(
                    UUID(b.document_version_id)
                    for b in bindings
                    if b.source.id in row["model_input"]["scope_source_ids"]
                ),
            )
            profile = cProfile.Profile()
            started = time.perf_counter()
            result = dict(
                case_id=cid, provider_calls=0, observation="PROVIDER_FREE_NOT_NEW_PRODUCT_EXECUTION"
            )
            try:
                profile.enable()
                material = StructuralEvidenceRetriever(model=RecordingGateway()).retrieve(
                    workspace, scope, row["model_input"]["question"]
                )
                profile.disable()
                result.update(
                    status="COMPLETED",
                    pack_sha256=digest(material.pack),
                    evidence_ids=[s.evidence_id for s in material.pack.spans],
                )
                if suffix == "quic-key-discard-recovery":
                    root = RUN / "execution-03/repair-v3" / cid
                    original = load(root / "logical-result.json")
                    turn = original["turns"][0]
                    generated = next(p for p in turn["provider"] if p["purpose"] == "generation")
                    wire = load(root / ("request-" + generated["call_id"] + ".json"))
                    assert json.loads(material.pack.prompt_json) == json.loads(
                        wire["messages"][1]["content"].split("\n", 1)[1]
                    )
                    pack = next(s for s in turn["component_traces"][0]["stages"] if s["stage"] == "pack")
                    assert pack["evidence_ids"] == result["evidence_ids"]
                    normalized, changes = normalize_observed_citations(generated["text"], material.citations)
                    selected = validate_citations(normalized, material.citations)
                    with transaction() as db:
                        require_owned_database(db.connection())
                        assert db.get(ConversationRunRow, UUID(turn["run_id"])).status == "UNKNOWN"
                    result.update(
                        replay="EXACT_ACTUAL_PACK_WHITELIST_ONLY; NOT_A_NEW_PROVIDER_RESPONSE",
                        original_execution_sha256=digest(original),
                        original_state="UNKNOWN_UNCHANGED",
                        raw_answer=generated["text"],
                        normalized_answer=normalized,
                        transformations=changes,
                        citations=[c.model_dump(mode="json") for c in selected],
                    )
            except Exception as exc:
                result.update(
                    status="FAILED", error_class=type(exc).__name__, safe_reason=safe_error_code(exc)
                )
            finally:
                profile.disable()
                profile.dump_stats(str(out / (suffix + ".pstats")))
                stats = pstats.Stats(profile).get_stats_profile()
                result.update(
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    function_timings=sorted(
                        [
                            dict(
                                name=k,
                                file=v.file_name,
                                line=v.line_number,
                                cumulative_seconds=v.cumtime,
                                total_seconds=v.tottime,
                            )
                            for k, v in stats.func_profiles.items()
                        ],
                        key=lambda r: r["cumulative_seconds"],
                        reverse=True,
                    )[:30],
                )
                write(out / (suffix + "-provider-free.json"), result)
    finally:
        config.structural_rerank_pool_size = 20
        config.structural_fallback_paragraph_completion = False
        config.structural_paragraph_budget_order = False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iteration", type=int, choices=(2, 3, 4), default=2)
    number = parser.parse_args().iteration
    assert RUN.name == "quality-repair-20261016"
    out = RUN / f"restore-{number:02d}"
    out.mkdir()
    env = load(RUN / "environment-01/verified.json")["resources"]
    for r in env:
        actual = load_inspect(r["id"])
        assert actual["Config"]["Labels"][r["label"]] == r["owner"]
        assert actual["Config"]["Image"] == r["image"]
    with httpx.Client(trust_env=False, timeout=30) as client:
        price = client.get(PRICE_URL)
        price.raise_for_status()
        write(out / "price-verification.json", price_identity(price.content))
        assert client.get(settings().model_url + "/health").json()["status"] == "ready"
    config = settings()
    config.qdrant_url = load(RUN / "environment-01/qdrant-owned.json")["url"]
    config.blob_root = RUN / "run-01/blobs"
    admin = load(RUN / "environment-01/test-admin.json")["CW_TEST_POSTGRES_ADMIN_URL"]
    dump = RUN / (f"restore-{number - 1:02d}/database.pgdump" if number >= 3 else "run-01/database.pgdump")
    dump_sha = hashlib.sha256(dump.read_bytes()).hexdigest()
    snapshots = load(RUN / "owned-index-snapshot-01/manifest.json")
    assert len(snapshots) == 8 and sum(r["count"] for r in snapshots) == 7546
    bindings = [
        ProductEvidenceBinding.model_validate(load(p)["binding"])
        for p in sorted((RUN / "run-01/ingestion").glob("*.json"))
    ]
    assert len(bindings) == 8
    external = QdrantIndex()
    assert external.client.get_collections().collections == []
    restored = []
    with owned_database(admin) as owner:
        write(out / "owner.json", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
        try:
            with dump.open("rb") as stream:
                result = subprocess.run(
                    [
                        "docker",
                        "exec",
                        "-i",
                        env[0]["id"],
                        "pg_restore",
                        "-U",
                        "postgres",
                        "-d",
                        owner.name,
                        "--no-owner",
                        "--no-privileges",
                        "--exit-on-error",
                        "--single-transaction",
                        "--role=" + owner.url.username,
                    ],
                    stdin=stream,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=180,
                )
            write(
                out / "pg-restore.json",
                dict(
                    returncode=result.returncode,
                    dump_sha256=dump_sha,
                    target_owner=owner.marker,
                    source_unchanged=True,
                ),
            )
            if result.returncode:
                raise ValueError("owned_snapshot_restore_failed")
            drafts = {}
            for binding in bindings:
                with transaction() as db:
                    require_owned_database(db.connection())
                    verify_pg_binding(db, LocalBlobStore(config.blob_root), binding)
                    index = db.get(IndexRow, binding.index_name)
                    job, version = db.get(IngestionJobRow, index.job_id), db.get(VersionRow, index.version_id)
                    assert job.status == version.status == "READY"
                    assert index.name == f"cw3_v{version.id.hex}_j{job.id.hex}_f{index.fence}"
                    draft = load_published(db, index.artifact_id)
                    fields = dict(
                        unit_kind=index.unit_kind,
                        artifact_id=str(index.artifact_id),
                        index_profile_hash=index.index_profile_hash,
                        embedding_identity=index.embedding_identity,
                        bm25_hash=index.bm25_hash,
                    )
                saved = next(r for r in snapshots if r["source"] == binding.source.id)
                p = RUN / "owned-index-snapshot-01" / (binding.source.id + "-points.json")
                assert hashlib.sha256(p.read_bytes()).hexdigest() == saved["sha256"]
                points = load(p)
                assert points["index_name"] == binding.index_name and len(points["points"]) == saved["count"]
                external.create(binding.index_name)
                restored.append(binding.index_name)
                for start in range(0, len(points["points"]), 128):
                    batch = [
                        qm.PointStruct(id=r["id"], vector=r["vector"], payload=r["payload"])
                        for r in points["points"][start : start + 128]
                    ]
                    external.client.upsert(binding.index_name, batch, wait=True)
                external.verify_children(
                    binding.index_name,
                    draft["children"],
                    fields,
                    dict(
                        workspace_id=binding.workspace_id,
                        kb_id=binding.kb_id,
                        version_id=binding.document_version_id,
                    ),
                )
                drafts[binding.source.id] = draft
                print("OWNED_RESTORE_VERIFIED", binding.source.id, saved["count"], flush=True)
            write(
                out / "restore-verified.json",
                dict(
                    ready=8,
                    children=7546,
                    exact_original_version_ids=True,
                    exact_blob_pg_and_external_payloads=True,
                    provider_calls=0,
                    dump_sha256=dump_sha,
                ),
            )
            scope = load(RUN / "run-01/scope.json")
            workspace, kb = UUID(scope["workspace"]), UUID(scope["kb"])
            data = load_preparation(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json")
            inputs = load(DATA / "retrieval-baseline-inputs.json")
            if number == 2:
                # Restore readback of the first execution is separate from original
                # API readback; it never changes historical run states or calls a model.
                from real_e2e_browser import verify

                from citeweave.agent_closure import RecoveryClosureTools
                from citeweave.agent_service import AgentService
                from citeweave.evaluation.foundation.e2_budget import CampaignBudget, RecoveryCampaignGrant

                old_grant = RecoveryCampaignGrant.model_validate(load(RUN / "execution-01/grant.json"))
                old_budget = CampaignBudget(old_grant.journal_directory, old_grant)
                old_manifest = load(RUN / "execution-01/manifest.json")
                runtime = AgentService(
                    retriever=None,
                    budget=old_budget,
                    source_identity=dict(manifest=digest(old_manifest), head=old_manifest["head"]),
                    tools_factory=RecoveryClosureTools,
                    context_profile="a13-2048",
                    max_tasks=16,
                )
                verify(
                    workspace,
                    kb,
                    load(RUN / "execution-01/task-matrix.json"),
                    Store(out / "first-run-restored-ui"),
                    runtime,
                    arm="repair",
                )
            options = dict(execution="execution-02", prior_executions=["execution-01"])
            if number == 3:
                eligible = load(RUN / "intent-reuse-preflight.json")["eligible"]
                fresh_probes = {
                    "cw-primary-tcp-version-source-identity",
                    "cw-primary-quic-post-handshake-auth",
                }
                reusable = [cid for cid in eligible if cid not in fresh_probes]
                assert len(eligible) == 22 and len(reusable) == 20
                options = dict(
                    execution="execution-03",
                    prior_executions=["execution-01", "execution-02"],
                    primary_arm="repair-v3",
                    primary_only=True,
                    interpretation_contract="relevance-v6",
                    answer_prompt="answer-quality-recovery-v3",
                    reuse_case_ids=reusable,
                    reuse_execution="execution-02",
                    reuse_arm="repair-v2",
                )
            if number == 4:
                provider_free_probes(out, workspace, kb, bindings, inputs)
                options = dict(
                    execution="execution-04",
                    prior_executions=["execution-01", "execution-02", "execution-03"],
                    primary_arm="citation-probe-v1",
                    primary_only=True,
                    case_ids=["cw-primary-quic-key-discard-recovery"],
                    interpretation_contract="relevance-v6",
                    answer_prompt="answer-quality-recovery-v3",
                    citation_presentation="observed-groups-v1",
                )
            campaign(
                data,
                inputs,
                bindings,
                drafts,
                workspace,
                kb,
                owner,
                load(RUN / "run-01/gold-mapping.json"),
                ArtifactRef(id="quality-repair-owned-exact-restore", version="2", sha256=digest(snapshots)),
                recovery=True,
                iteration=options,
            )
        finally:
            with (out / "database.pgdump").open("xb") as stream:
                subprocess.run(
                    ["docker", "exec", env[0]["id"], "pg_dump", "-U", "postgres", "-Fc", owner.name],
                    stdout=stream,
                    stderr=subprocess.PIPE,
                    check=True,
                    timeout=180,
                )
            with transaction() as db:
                require_owned_database(db.connection())
                for name in restored:
                    index = db.get(IndexRow, name)
                    assert index is not None and str(index.workspace_id) == bindings[0].workspace_id
                    if external.client.collection_exists(name):
                        external.client.delete_collection(name)
            assert external.client.get_collections().collections == []
            write(out / "index-cleanup.json", dict(removed=restored, original_empty_restored=True))
    external.client.close()
    write(out / "database-cleanup.json", dict(owned_database_removed=True, original_snapshot_unchanged=True))


def load_inspect(identity):
    import json

    return json.loads(docker("inspect", identity))[0]


if __name__ == "__main__":
    main()
