"""Opt-in local product acceptance with original synthetic OOXML, no paid provider.

The runtime launcher supplies an owned PostgreSQL administrator and receipt root.
Uses real HTTP, direct worker business function, E5, Qdrant, and BGE. It does not
claim broker delivery, real-source semantic support, or external model answers.
"""

import json
import os
import re
import socket
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from threading import Thread
from uuid import UUID, uuid4

import httpx
import pytest
import uvicorn
from pydantic import BaseModel, SecretStr
from qdrant_client import QdrantClient
from sqlalchemy import create_engine, func, select, text
from test_office_parsing import archive, docx_parts, xlsx_parts

from citeweave import office_parsing
from citeweave.agent_service import AgentService
from citeweave.api import create_app
from citeweave.conversation_contract import Admission
from citeweave.conversation_models import ConversationRunEventRow, ConversationRunRow
from citeweave.conversation_runtime import ProductionRuntime, RuntimePolicy
from citeweave.db import transaction
from citeweave.document_profiles import OFFICE_MIME
from citeweave.domain import (
    ChunkRow,
    IndexRow,
    IngestionJobRow,
    KnowledgeBaseRow,
    ProviderPhaseRow,
    QueryRunRow,
    StructureArtifactRow,
    StructureNodeRow,
    VersionRow,
)
from citeweave.evaluation.foundation.database_safety import owned_database
from citeweave.ingestion import run_ingestion
from citeweave.lifecycle import rebuild
from citeweave.model_client import ModelGateway
from citeweave.schemas import QueryCreate
from citeweave.settings import ROOT, Settings, settings
from citeweave.structural_repository import capture
from citeweave.structural_retrieval import StructuralRetriever

pytestmark = pytest.mark.integration


@contextmanager
def serve(app):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            limit = time.monotonic() + 20
            while not server.started and thread.is_alive() and time.monotonic() < limit:
                time.sleep(0.05)
            assert server.started, "native_acceptance_http_start"
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=20)
            assert not thread.is_alive(), "native_acceptance_http_shutdown"


class NoPaidGrant(BaseModel):
    expires_at: datetime
    calls: int = 0
    yuan: Decimal = Decimal(0)


class FailIfCalled:
    calls = 0

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            self.calls += 1
            raise AssertionError("native_acceptance_paid_adapter_called_" + name)

        return fail

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("native_acceptance_paid_adapter_factory_called")


class NoPaidBudget:
    calls = 0

    def __init__(self):
        self.grant = NoPaidGrant(expires_at=datetime.now(timezone.utc) + timedelta(minutes=30))


def fixtures():
    return {
        "DOCX": archive(
            docx_parts(
                '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>1 Synthetic receiver rule</w:t></w:r></w:p>'
                '<w:p><w:r><w:t xml:space="preserve">  The original synthetic receiver retains the blue packet until confirmation.  </w:t></w:r></w:p>'
                "<w:p><m:oMath><m:f><m:num><m:r><m:t>Alpha</m:t></m:r></m:num><m:den><m:r><m:t>Beta</m:t></m:r></m:den></m:f></m:oMath></w:p>"
                "<w:p><w:r><w:t>Unsupported synthetic object</w:t><w:object/></w:r></w:p>"
            )
        ),
        "XLSX": archive(
            xlsx_parts(
                '<c r="A1" t="inlineStr"><is><t>The synthetic receiver retains the blue packet.</t></is></c>'
                '<c r="B1"><v>3</v></c><c r="C1"><f>B1*2</f><v>6</v></c>'
            )
        ),
    }


def verify_math_source_http(http, version_id, artifact_id, atoms, receipt):
    """Inspect real source separately; never treat unseen whole formula as a quote."""
    from citeweave.omml_source import canonical, decode_math_tree

    with transaction() as db:
        root = db.scalar(
            select(StructureNodeRow).where(
                StructureNodeRow.artifact_id == artifact_id,
                StructureNodeRow.parent_node_id.is_(None),
            )
        ).details
    units = {
        (hint["native_locator"]["part"], hint["native_locator"]["path"])
        for hint in root["native_locators"].values()
        if not hint.get("excluded")
    }
    eligible = [entry for entry in root["native_math"] if (entry["part"], entry["source_unit_path"]) in units]
    assert eligible, "native_math_admitted_formula_required"
    entry = next((entry for entry in eligible if len(entry["source_expression"]) > 960), eligible[0])
    selected = None
    for atom in atoms:
        hint = root["native_locators"][atom.block["block_id"]]
        location = hint["native_locator"]
        span = atom.evidence
        if (
            not hint.get("excluded")
            and (location["part"], location["path"]) == (entry["part"], entry["source_unit_path"])
            and location["representation_start"] + span["start_offset"] < entry["expression_end"]
            and location["representation_start"] + span["end_offset"] > entry["expression_start"]
        ):
            selected = atom
            break
    assert selected is not None, "native_math_quote_overlap_required"
    started = time.monotonic()
    response = http.get(f"/v1/document-versions/{version_id}/native-evidence/{selected.id}")
    elapsed = time.monotonic() - started
    assert response.status_code == 200, "native_math_source_http"
    payload = response.json()
    source = next(source for source in payload["math_sources"] if source["native_path"] == entry["locator"])
    assert payload["quote"] == selected.text, "native_math_exact_quote"
    assert (
        sha256(source["source_expression"].encode()).hexdigest()
        == source["expression_sha256"]
        == entry["serialized_representation_sha256"]
    )
    assert decode_math_tree(source["source_expression"]) == source["source_tree"] == entry["tree"]
    assert (
        sha256(canonical(source["source_tree"]).encode()).hexdigest()
        == source["tree_sha256"]
        == entry["canonical_tree_sha256"]
    )
    if len(source["source_expression"]) > len(payload["quote"]):
        assert not source["quote_covers_complete_expression"], "native_math_fragment_not_complete_formula"
    assert source["semantic_completeness"] == "NOT_ESTABLISHED_BY_SOURCE_REPRESENTATION"
    saved = receipt / ("native-math-source-" + str(version_id) + ".json")
    saved.write_bytes(response.content)  # Local ignored raw readback; never stdout/external Provider.
    return dict(
        evidence_id=str(selected.id),
        http_status=200,
        payload_bytes=len(response.content),
        elapsed_seconds=elapsed,
        original_response_file=saved.name,
        original_response_sha256=sha256(response.content).hexdigest(),
        quote_sha256=sha256(payload["quote"].encode()).hexdigest(),
        quote_codepoints=len(payload["quote"]),
        expression_sha256=source["expression_sha256"],
        expression_codepoints=len(source["source_expression"]),
        original_tree_sha256=source["tree_sha256"],
        exact_tree_roundtrip=True,
        quote_covers_complete_expression=source["quote_covers_complete_expression"],
        semantic_completeness=source["semantic_completeness"],
        provider_calls=0,
    )


def acceptance(
    main_root: Path,
    environment: Path,
    receipt: Path,
    monkeypatch,
    *,
    source_cases=None,
    review_seconds=0,
    office_profiles=None,
):
    if source_cases and os.environ.get("CW_NATIVE_REAL_LOCAL_ONLY") != "1":
        raise ValueError("explicit_native_real_local_only_opt_in_required")
    receipt.mkdir(parents=True, exist_ok=False)
    result = {
        "kind": "EXISTING_LOCAL_ONLY_NATIVE_PRODUCT_ACCEPTANCE"
        if source_cases
        else "ORIGINAL_SYNTHETIC_NATIVE_PRODUCT_ACCEPTANCE",
        "worker_delivery": "DIRECT_BUSINESS_FUNCTION_NOT_BROKER_DELIVERY",
        "external_answers": "NOT_RUN",
        "restricted_sources": "EXISTING_MANIFEST_BOUND_LOCAL_ONLY" if source_cases else "NOT_USED",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "steps": [],
        "documents": [],
        "http": [],
        "status": "RUNNING",
    }

    def save():
        temporary = receipt / "receipt.pending.json"
        with temporary.open("w", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False, indent=2))
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(receipt / "receipt.json")

    def step(name, **details):
        result["steps"].append({"name": name, "status": "PASS", **details})
        save()

    # Read actual local configuration inside the process; never serialize values.
    configured = Settings(_env_file=main_root / ".env")
    config = settings()
    for name in ("admin_token", "model_token", "model_url"):
        monkeypatch.setattr(config, name, getattr(configured, name))
    monkeypatch.setattr(
        config, "qdrant_url", json.loads((environment / "qdrant-owned.json").read_text())["url"]
    )
    monkeypatch.setattr(config, "deepseek_api_key", SecretStr(""))
    monkeypatch.setattr(config, "blob_root", receipt / "blobs")
    monkeypatch.setattr(config, "workspace_id", uuid4())
    assert Path(office_parsing.__file__).resolve().is_relative_to(ROOT / "src"), "worktree_import_required"
    # Resource isolation is the owned PostgreSQL database and exact index
    # identity, so the same test also verifies the integrated main checkout.
    assert not config.deepseek_api_key.get_secret_value()
    admin = json.loads((environment / "test-admin.json").read_text())["CW_TEST_POSTGRES_ADMIN_URL"]
    token = (
        configured.admin_token.get_secret_value()
        if source_cases
        else "original-synthetic-local-acceptance-" + uuid4().hex
    )
    workspace, foreign_workspace = config.workspace_id, uuid4()
    client = QdrantClient(url=config.qdrant_url)
    baseline = {c.name for c in client.get_collections().collections}
    original_send, original_async_send = httpx.Client.send, httpx.AsyncClient.send
    blocked = []

    def allowed(request):
        if request.url.host not in {"127.0.0.1", "localhost", "::1"}:
            blocked.append({"host": request.url.host, "method": request.method})
            raise AssertionError("native_acceptance_external_http_forbidden")

    def guarded_send(self, request, *args, **kwargs):
        allowed(request)
        response = original_send(self, request, *args, **kwargs)
        result["http"].append(
            {
                "method": request.method,
                "path": request.url.path,
                "port": request.url.port,
                "status": response.status_code,
            }
        )
        return response

    async def guarded_async_send(self, request, *args, **kwargs):
        allowed(request)
        response = await original_async_send(self, request, *args, **kwargs)
        result["http"].append(
            {
                "method": request.method,
                "path": request.url.path,
                "port": request.url.port,
                "status": response.status_code,
            }
        )
        return response

    monkeypatch.setattr(httpx.Client, "send", guarded_send)
    monkeypatch.setattr(httpx.AsyncClient, "send", guarded_async_send)
    owner = None
    failure = None
    try:
        with owned_database(admin) as owner:
            result["database_owner"] = {"name": owner.name, "oid": owner.oid, "marker": owner.marker}
            save()
            try:
                with (
                    serve(create_app(token, workspace)) as url,
                    serve(create_app(token, foreign_workspace)) as foreign_url,
                ):
                    with httpx.Client(
                        base_url=url,
                        headers={"Authorization": "Bearer " + token},
                        timeout=120,
                        trust_env=False,
                    ) as http:
                        result["service"] = {"url": url, "workspace_id": str(workspace)}
                        save()
                        response = http.post(
                            "/v1/knowledge-bases",
                            json={"name": "Original native acceptance"},
                            headers={"Idempotency-Key": "original-native-knowledge-base"},
                        )
                        assert response.status_code == 201, "knowledge_base_create"
                        kb = UUID(response.json()["id"])
                        first_evidence = None
                        uploads = []
                        default_metadata = {
                            "kind": "RESEARCH_PROPOSAL",
                            "version_label": "synthetic-v1",
                            "publisher": "Original synthetic fixture author",
                            "source_manifest_sha256": "a" * 64,
                            "source_url": None,
                            "registration": "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
                        }
                        cases = source_cases or [
                            {"source_id": kind, "format": kind, "data": data}
                            for kind, data in fixtures().items()
                        ]
                        for case in cases:
                            source_id, kind, data = case["source_id"], case["format"], case["data"]
                            metadata = case.get("source_metadata", default_metadata)
                            key = "original-native-" + source_id.lower()
                            params = {
                                "filename": case.get("filename", "original-synthetic." + kind.lower()),
                                "license": "local-review-only" if source_cases else "original",
                                "ingestion_profile": case.get(
                                    "ingestion_profile",
                                    (office_profiles or {}).get(kind, kind.lower() + "-structure-v1"),
                                ),
                                "source_metadata": json.dumps(metadata),
                            }
                            headers = {"Content-Type": OFFICE_MIME[kind], "Idempotency-Key": key}
                            path = f"/v1/knowledge-bases/{kb}/documents"
                            response = http.post(path, params=params, headers=headers, content=data)
                            assert response.status_code == 202, "native_upload_accepted"
                            uploaded = response.json()
                            version_id, job_id = UUID(uploaded["version"]["id"]), uploaded["job"]["id"]
                            uploads.append(uploaded)
                            result["active_source"] = {
                                "source_id": source_id,
                                "version_id": str(version_id),
                                "job_id": job_id,
                                "stage": "UPLOADED_BEFORE_WORKER",
                            }
                            save()
                            replay = http.post(path, params=params, headers=headers, content=data)
                            assert replay.status_code == 202 and replay.json()["version"]["id"] == str(
                                version_id
                            ), "upload_idempotency"
                            changed = {
                                **params,
                                "source_metadata": json.dumps({**metadata, "version_label": "synthetic-v2"}),
                            }
                            assert (
                                http.post(path, params=changed, headers=headers, content=data).status_code
                                == 409
                            ), "source_metadata_fingerprint"
                            run_ingestion(job_id)
                            ready = http.get("/v1/jobs/" + job_id).json()
                            result["active_source"]["job_readback"] = ready
                            save()
                            assert ready["status"] == "READY", "native_worker_ready_" + str(
                                ready.get("error_code")
                            )
                            run_ingestion(job_id)
                            with transaction() as db:
                                version = db.get(VersionRow, version_id)
                                artifact = db.scalar(
                                    select(StructureArtifactRow).where(
                                        StructureArtifactRow.version_id == version_id
                                    )
                                )
                                atoms = list(
                                    db.scalars(select(ChunkRow).where(ChunkRow.version_id == version_id))
                                )
                                assert (
                                    version.status == "READY"
                                    and version.page_count == 0
                                    and artifact.state == "PUBLISHED"
                                )
                                assert (
                                    version.profile["provider_outbound"] is False
                                    and version.source_metadata == metadata
                                )
                                atom = next(
                                    (
                                        a
                                        for a in atoms
                                        if ("LDPC" if source_cases else "blue packet") in a.text
                                    ),
                                    atoms[0],
                                )
                                first_evidence = first_evidence or (version_id, atom.id)
                                original_index, artifact_id = version.index_collection, artifact.id
                                original_count = len(atoms)
                            content = http.get(f"/v1/document-versions/{version_id}/content")
                            assert (
                                content.content == data
                                and content.headers["x-source-sha256"] == sha256(data).hexdigest()
                            )
                            assert content.headers["content-type"] == OFFICE_MIME[kind], "native_content_mime"
                            ep = f"/v1/document-versions/{version_id}/native-evidence/{atom.id}"
                            evidence = http.get(ep)
                            assert evidence.status_code == 200, "native_evidence_http"
                            view = evidence.json()
                            assert (
                                view["quote"] == atom.text
                                and view["source_sha256"] == sha256(data).hexdigest()
                            )
                            assert view["source_metadata"] == metadata
                            math_readback = None
                            if params["ingestion_profile"] == "docx-structure-v2":
                                math_readback = verify_math_source_http(
                                    http, version_id, artifact_id, atoms, receipt
                                )
                            assert httpx.get(url + ep, trust_env=False).status_code == 401
                            assert (
                                httpx.get(
                                    foreign_url + ep,
                                    headers={"Authorization": "Bearer " + token},
                                    trust_env=False,
                                ).status_code
                                == 404
                            )
                            assert (
                                http.get(
                                    f"/v1/document-versions/{version_id}/native-evidence/{uuid4()}"
                                ).status_code
                                == 404
                            )
                            if len(uploads) == 2:
                                foreign_id = first_evidence[1]
                                assert (
                                    http.get(
                                        f"/v1/document-versions/{version_id}/native-evidence/{foreign_id}"
                                    ).status_code
                                    == 404
                                )
                            question = case.get(
                                "question", "How does the synthetic receiver retain the blue packet?"
                            )
                            query = QueryCreate(
                                kb_id=kb,
                                question=question,
                                profile="telecom-structural-v1",
                                document_ids=[UUID(uploaded["version"]["document_id"])],
                            )
                            tokens = ModelGateway().query_tokens(question)
                            with transaction() as db:
                                snapshot = capture(db, workspace, query, [version_id], tokens)
                            retriever = StructuralRetriever(snapshot)
                            chunks, _ = retriever.retrieve(question, [str(version_id)])
                            assert chunks and retriever.pack and not retriever.pack.degraded, (
                                "real_native_bge_pack"
                            )
                            assert any(c.bge is not None for c in retriever.candidates), "real_bge_scores"
                            actual_chunk = chunks[0]
                            actual_evidence = http.get(
                                f"/v1/document-versions/{version_id}/native-evidence/{actual_chunk.id}"
                            )
                            assert (
                                actual_evidence.status_code == 200
                                and actual_evidence.json()["quote"] == actual_chunk.text
                            ), "retrieved_native_quote_readback"
                            detail = {
                                "source_id": source_id,
                                "format": kind,
                                "version_id": str(version_id),
                                "job_id": job_id,
                                "source_sha256": sha256(data).hexdigest(),
                                "ready": ready,
                                "native_evidence": view,
                                "pack": retriever.pack.model_dump(mode="json"),
                                "candidates": [c.model_dump(mode="json") for c in retriever.candidates],
                                "canonical_atom_count": original_count,
                                "math_source_readback": math_readback,
                                "retrieved_native_readback": {
                                    "evidence_id": str(actual_chunk.id),
                                    "quote_sha256": sha256(actual_chunk.text.encode()).hexdigest(),
                                    "native_locator": actual_evidence.json()["native_locator"],
                                },
                            }
                            if case.get("verify_rebuild", True):
                                op = rebuild(workspace, version_id, "original-rebuild-" + source_id)
                                with monkeypatch.context() as scoped:

                                    def no_reparse(*args, **kwargs):
                                        raise AssertionError("native_rebuild_reparsed_source")

                                    scoped.setattr(office_parsing, "parse_office", no_reparse)
                                    run_ingestion(op.detail["job_id"])
                                with transaction() as db:
                                    version = db.get(VersionRow, version_id)
                                    assert (
                                        db.get(IngestionJobRow, UUID(op.detail["job_id"])).status == "READY"
                                    ), "native_rebuild_ready"
                                    assert version.index_collection != original_index
                                    assert (
                                        db.scalar(
                                            select(func.count())
                                            .select_from(ChunkRow)
                                            .where(ChunkRow.version_id == version_id)
                                        )
                                        == original_count
                                    )
                                    assert (
                                        db.get(IndexRow, version.index_collection).artifact_id == artifact_id
                                    )
                                detail["rebuild_without_reparse"] = True
                            else:
                                detail["rebuild_without_reparse"] = (
                                    "NOT_REPEATED_FOR_REAL_SOURCE_SYNTHETIC_CONTROL_SEPARATE"
                                )
                            if source_cases:
                                detail["retrieval_result_sha256"] = sha256(
                                    json.dumps(detail, ensure_ascii=False, sort_keys=True).encode()
                                ).hexdigest()
                                detail["native_evidence"] = {
                                    key: value for key, value in view.items() if key != "quote"
                                }
                                detail["native_evidence"].update(
                                    quote_sha256=sha256(view["quote"].encode()).hexdigest(),
                                    quote_codepoints=len(view["quote"]),
                                )
                                detail["pack"] = {
                                    "evidence_ids": [span.evidence_id for span in retriever.pack.spans],
                                    "serialized_chars": retriever.pack.serialized_chars,
                                    "serialized_tokens": retriever.pack.serialized_tokens,
                                    "prompt_sha256": sha256(retriever.pack.prompt_json.encode()).hexdigest(),
                                    "degraded": retriever.pack.degraded,
                                }
                                detail["candidates"] = [
                                    {
                                        key: candidate.model_dump(mode="json")[key]
                                        for key in (
                                            "candidate_id",
                                            "evidence_ids",
                                            "rrf_rank",
                                            "bge",
                                            "selection_reason",
                                        )
                                    }
                                    for candidate in retriever.candidates
                                ]
                            result["documents"].append(detail)
                            step("native_lifecycle_" + source_id)
                        controls(
                            http,
                            url,
                            workspace,
                            kb,
                            UUID(uploads[0]["version"]["id"]),
                            token,
                            result,
                            monkeypatch,
                        )
                        step("restricted_provider_controls")
                        if review_seconds:
                            if not source_cases:
                                (receipt / "synthetic-review-access.json").write_text(
                                    json.dumps(
                                        dict(
                                            token=token,
                                            fixture="ORIGINAL_SYNTHETIC_OOXML_NOT_3GPP",
                                            scope="OWNED_TEST_WORKSPACE_ONLY",
                                        )
                                    ),
                                    encoding="utf8",
                                )
                            result["status"] = "READY_FOR_LOCAL_REVIEW"
                            result["review"] = {
                                "url": url,
                                "workspace_id": str(workspace),
                                "kb_id": str(kb),
                                "version_ids": [uploaded["version"]["id"] for uploaded in uploads],
                                "stop_file": str(receipt / "stop-requested.json"),
                                "seconds_max": min(review_seconds, 3600),
                            }
                            save()
                            print(
                                json.dumps({"status": result["status"], "review": result["review"]}),
                                flush=True,
                            )
                            until = time.monotonic() + min(review_seconds, 3600)
                            while not (receipt / "stop-requested.json").exists() and time.monotonic() < until:
                                time.sleep(0.2)
                            result["review"]["closed_by"] = (
                                "STOP_REQUEST_FILE"
                                if (receipt / "stop-requested.json").exists()
                                else "BOUNDED_REVIEW_TIMEOUT"
                            )
            finally:
                # Delete exactly the registered index identities owned by this DB/workspace.
                with transaction() as db:
                    rows = list(
                        db.scalars(
                            select(IndexRow)
                            .join(VersionRow, VersionRow.id == IndexRow.version_id)
                            .join(KnowledgeBaseRow, KnowledgeBaseRow.id == VersionRow.kb_id)
                            .where(KnowledgeBaseRow.workspace_id == workspace)
                        )
                    )
                    owned_names = []
                    for row in rows:
                        job = db.get(IngestionJobRow, row.job_id)
                        assert row.workspace_id == workspace and job.document_version_id == row.version_id
                        assert row.name == f"cw3_v{row.version_id.hex}_j{row.job_id.hex}_f{row.fence}", (
                            "native_index_cleanup_identity"
                        )
                        owned_names.append(row.name)
                existing = {c.name for c in client.get_collections().collections}
                for name in owned_names:
                    assert name not in baseline
                    if name in existing:
                        client.delete_collection(name)
                result["cleaned_indexes"] = owned_names
                assert not ({c.name for c in client.get_collections().collections} & set(owned_names)), (
                    "native_indexes_cleanup"
                )
                save()
        result["database_cleanup"] = "REMOVED_BY_NAME_OID_MARKER"
        result["status"] = "PASS"
    except Exception as exc:
        failure = exc
        code = str(exc).splitlines()[0]
        result["status"] = "FAIL"
        result["failure"] = {
            "class": type(exc).__name__,
            "safe_code": code if re.fullmatch(r"[A-Za-z0-9_ .'\-]{1,160}", code) else "DETAILS_WITHHELD",
            "frames": [
                {"file": Path(frame.filename).name, "function": frame.name, "line": frame.lineno}
                for frame in traceback.extract_tb(exc.__traceback__)
            ],
        }
    finally:
        if owner is not None:
            probe = create_engine(admin)
            try:
                with probe.connect() as db:
                    exists = db.scalar(
                        text("SELECT count(*) FROM pg_database WHERE datname=:name OR oid=:oid"),
                        {"name": owner.name, "oid": owner.oid},
                    )
                    result["database_cleanup"] = (
                        "VERIFIED_ABSENT_NAME_AND_OID" if exists == 0 else "PRESERVED"
                    )
            finally:
                probe.dispose()
        result["external_http_attempts"] = blocked
        result["provider_phase_count_expected"] = 0
        result["finished_at"] = datetime.now(timezone.utc).isoformat()
        save()
        client.close()
    if failure:
        raise AssertionError("native_product_acceptance_failed_" + type(failure).__name__) from None
    return result


def controls(http, url, workspace, kb, version_id, token, result, monkeypatch):
    from citeweave.agent_models import AgentRunRow
    from citeweave.llm import DeepSeekProvider

    provider, accounting, budget = FailIfCalled(), FailIfCalled(), NoPaidBudget()
    monkeypatch.setattr(DeepSeekProvider, "stream", provider.stream)
    created = http.post("/v1/conversations", headers={"Idempotency-Key": "original-native-conversation"})
    assert created.status_code == 200
    conversation = UUID(created.json()["id"])
    request = Admission(
        question="Explain the synthetic rule.",
        scope={"kb_id": kb, "version_ids": [version_id]},
        expected_head=None,
    )
    now = datetime.now(timezone.utc)
    policy = RuntimePolicy(
        workspace_id=workspace,
        conversation_id=conversation,
        request=request,
        execution_deadline=now + timedelta(minutes=3),
        authorization_id=uuid4(),
        authorization_deadline=now + timedelta(minutes=5),
        max_calls=0,
        max_input_tokens=0,
        max_output_tokens=0,
        max_yuan=Decimal(0),
        phases=(),
        history_scan_limit=20,
        history_statement_ms=1000,
        context_max_bytes=2000,
    )
    runtime = ProductionRuntime(policy, accounting, provider_factory=provider)
    service = AgentService(
        retriever=FailIfCalled(),
        budget=budget,
        source_identity={"kind": "ORIGINAL_SYNTHETIC_NO_PAID_AUTHORIZATION"},
        provider=provider,
    )
    with serve(
        create_app(token, workspace, conversation_runtime=runtime, agent_runtime=service)
    ) as control_url:
        with httpx.Client(
            base_url=control_url, headers={"Authorization": "Bearer " + token}, timeout=120, trust_env=False
        ) as control:
            turn = control.post(
                f"/v1/conversations/{conversation}/turns",
                headers={"Idempotency-Key": "original-native-turn"},
                json={
                    "question": request.question,
                    "scope": request.scope.model_dump(mode="json"),
                    "expected_head": None,
                },
            )
            agent = control.post(
                "/v1/agent-runs",
                headers={"Idempotency-Key": "original-native-agent"},
                json={"goal": request.question, "scope": request.scope.model_dump(mode="json")},
            )
            agent_view = control.get("/v1/agent-runs/" + agent.json()["id"])
            until = time.monotonic() + 15
            while agent_view.json()["status"] == "RUNNING" and time.monotonic() < until:
                time.sleep(0.05)
                agent_view = control.get("/v1/agent-runs/" + agent.json()["id"])
            query = control.post(
                "/v1/queries",
                headers={"Idempotency-Key": "original-native-query"},
                json={"kb_id": str(kb), "question": request.question, "profile": "telecom-structural-v1"},
            )
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(ProviderPhaseRow)) == 0, (
            "restricted_provider_phase_created"
        )
        row = db.scalar(select(ConversationRunRow).where(ConversationRunRow.conversation_id == conversation))
        error_classes = list(
            db.scalars(
                select(ConversationRunEventRow.error_class).where(
                    ConversationRunEventRow.run_id == row.id, ConversationRunEventRow.error_class.is_not(None)
                )
            )
        )
        assert row.status == "FAILED" and "source_external_model_not_authorized" in error_classes
        assert row.authorization_id is None, "restricted_conversation_reserved"
        agent_row = db.get(AgentRunRow, UUID(agent.json()["id"]))
        assert agent_row.status == "FAILED"
        query_count = db.scalar(select(func.count()).select_from(QueryRunRow))
        result["restricted_controls"] = {
            "conversation_http": {"status": turn.status_code, "body": turn.json()},
            "conversation_error_classes": error_classes,
            "agent_http": {"status": agent_view.status_code, "body": agent_view.json()},
            "agent_error_code": agent_row.error_code,
            "query_http": {"status": query.status_code, "body": query.text},
            "provider_phases": 0,
            "provider_calls": provider.calls,
            "accounting_calls": accounting.calls,
            "budget_calls": budget.calls,
            "conversation_authorization_created": False,
            "query_run_count": query_count,
        }
    assert provider.calls == accounting.calls == budget.calls == 0, "restricted_adapter_called"
    assert "source_external_model_not_authorized" in turn.text, "conversation_http_policy_code_missing"
    assert "source_external_model_not_authorized" in agent_view.text, "agent_http_policy_code_missing"
    assert "source_external_model_not_authorized" in query.text, "query_http_policy_code_missing"
    assert query.status_code == 409 and query_count == 0, "restricted_query_reserved"


@pytest.mark.skipif(
    os.environ.get("CW_RUN_INTEGRATION") != "1", reason="explicit local services opt-in required"
)
def test_original_native_product_lifecycle(monkeypatch):
    main_root = Path(os.environ["CW_NATIVE_ACCEPTANCE_MAIN_ROOT"])
    environment = Path(os.environ["CW_NATIVE_ACCEPTANCE_ENVIRONMENT"])
    receipt = Path(os.environ["CW_NATIVE_ACCEPTANCE_RECEIPT"])
    assert acceptance(main_root, environment, receipt, monkeypatch)["status"] == "PASS"
