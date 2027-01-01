"""API-first M1 surface. Long-running ingestion belongs exclusively to Celery."""

import hashlib
import hmac
import json
import logging
import mimetypes
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from citeweave import catalog, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.conversation_api import ConversationalRuntime
from citeweave.conversation_contract import CoreConflict
from citeweave.db import migrate, transaction
from citeweave.domain import DocumentRow, IngestionJobRow, KnowledgeBaseRow, QueryRunRow, VersionRow
from citeweave.settings import settings


def create_app(
    admin_token: str | None = None,
    workspace_id: UUID | None = None,
    lab_root: Path | None = None,
    *,
    conversation_runtime: ConversationalRuntime | None = None,
    evaluation_root: Path | None = None,
    agent_runtime=None,
):
    admin_token = admin_token or settings().admin_token.get_secret_value()
    workspace_id = workspace_id or settings().workspace_id
    if len(admin_token) < 24:
        raise ValueError("admin_token_must_have_at_least_24_characters")

    @asynccontextmanager
    async def lifespan(app):
        if evaluation_root is not None or settings().evaluation_workspace_root is not None:
            from citeweave.db import engine
            from citeweave.evaluation.foundation.database_safety import (
                require_owned_configuration,
                require_owned_database,
            )

            require_owned_configuration()
            with engine().connect() as connection:
                require_owned_database(connection)
        migrate()
        yield

    from citeweave.release import DISPLAY_VERSION

    app = FastAPI(title="CiteWeave", version=DISPLAY_VERSION, lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def signature(expiry):
        return hmac.new(
            admin_token.encode(), (str(workspace_id) + ":" + expiry).encode(), hashlib.sha256
        ).hexdigest()

    def origin_ok(request):
        origin = request.headers.get("origin")
        if origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "origin_mismatch")

    def principal(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if credentials and hmac.compare_digest(credentials.credentials, admin_token):
            return workspace_id
        cookie = request.cookies.get("cw_session", "")
        expiry, _, sig = cookie.partition(".")
        if (
            not expiry.isdigit()
            or int(expiry) < time.time()
            or not hmac.compare_digest(sig, signature(expiry))
        ):
            raise HTTPException(401, "unauthorized")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin_ok(request)
        return workspace_id

    from citeweave.agent_contract import AgentRequest, AgentView
    from citeweave.answer_candidates import mount as mount_native_candidates

    mount_native_candidates(app, principal)
    reader_only = settings().reader_only
    if reader_only:
        from citeweave.conversation_api import UnavailableRuntime

        # Keep access to committed conversations. No new execution,
        # even if an operator has a full runtime in another process.
        conversation_runtime = UnavailableRuntime()
        agent_runtime = None
    elif agent_runtime is None and settings().local_research_manifest is not None:
        from citeweave.local_research import build_agent

        agent_runtime = build_agent(settings().local_research_manifest)
    if conversation_runtime is None:
        from citeweave.conversation_runtime import build_runtime

        conversation_runtime = build_runtime()
    equation_sources = False
    if settings().equation_converter_manifest is not None:
        from citeweave.equation_source import MathTypeDecoder

        MathTypeDecoder(settings().equation_converter_manifest)
        equation_sources = True

    @app.get("/v1/runtime-capabilities", response_model=schemas.RuntimeCapabilities)
    def runtime_capabilities(workspace=Depends(principal)):
        from citeweave.briefing.covers import covers_enabled
        from citeweave.briefing.header_sources import headers_enabled
        from citeweave.conversation_api import UnavailableRuntime

        local = not reader_only and settings().local_research_manifest is not None
        model_label = None
        if local:
            from citeweave.local_model_identity import MODEL_LABELS
            from citeweave.local_research import backend_from

            model_label = MODEL_LABELS[backend_from(settings().local_research_manifest).spec.model]
        single = (
            settings().reading_research_enabled
            and settings().reading_topic_evolution_enabled
            and settings().reading_source_checks_enabled
        )
        sections = (
            single and settings().reading_source_capture_enabled and settings().reading_section_browse_enabled
        )
        return schemas.RuntimeCapabilities(
            reading_headers=headers_enabled(),
            reading_research=settings().reading_research_enabled,
            reading_revision_links=settings().reading_revision_links_enabled,
            reading_study_comparisons=settings().reading_study_comparisons_enabled,
            reading_topic_evolution=settings().reading_research_enabled
            and settings().reading_topic_evolution_enabled,
            reading_source_checks=single,
            reading_section_browse=sections,
            reading_pdf_areas=settings().reading_research_enabled and settings().reading_pdf_areas_enabled,
            reading_pdf_leads=settings().reading_research_enabled
            and settings().reading_pdf_areas_enabled
            and settings().reading_pdf_leads_enabled,
            reading_pdf_check=settings().reading_research_enabled
            and settings().reading_pdf_areas_enabled
            and settings().reading_pdf_check_enabled,
            reading_pdf_pairs=settings().reading_research_enabled
            and settings().reading_pdf_areas_enabled
            and settings().reading_pdf_pairs_enabled,
            reading_pdf_spreads=settings().reading_research_enabled
            and settings().reading_pdf_areas_enabled
            and settings().reading_pdf_pairs_enabled
            and settings().reading_pdf_spreads_enabled,
            reading_pdf_arithmetic=settings().reading_research_enabled
            and settings().reading_pdf_areas_enabled
            and settings().reading_pdf_arithmetic_enabled,
            reading_pdf_revisions=settings().reading_research_enabled
            and settings().reading_pdf_areas_enabled,
            reading_skim=sections and settings().reading_skim_enabled,
            reading_table_discussion=single and settings().reading_table_discussion_enabled,
            reading_table_readout=single
            and settings().reading_table_discussion_enabled
            and settings().reading_table_readout_enabled,
            reading_cover_previews=covers_enabled(),
            reading_scoped_guides=(
                settings().reading_linked_followups_enabled
                and settings().reading_section_guides_enabled
                and settings().reading_question_guides_enabled
                and settings().reading_scoped_guides_enabled
            ),
            reading_proposal_reasons=(
                settings().reading_linked_followups_enabled
                and settings().reading_proposals_enabled
                and settings().reading_proposal_reasons_enabled
            ),
            reading_explicit_replies=(
                settings().reading_linked_followups_enabled and settings().reading_explicit_replies_enabled
            ),
            reader_only=reader_only,
            conversation="UNAVAILABLE"
            if isinstance(conversation_runtime, UnavailableRuntime)
            else "LOCAL_RESEARCH"
            if local
            else "CONFIGURED",
            agent="UNAVAILABLE" if agent_runtime is None else "LOCAL_RESEARCH" if local else "CONFIGURED",
            model_label=model_label,
            word_ingestion_profile="docx-structure-v3" if equation_sources else "docx-structure-v2",
        )

    def agent_service():
        if agent_runtime is None:
            raise HTTPException(503, "agent_runtime_not_authorized")
        return agent_runtime

    @app.post("/v1/agent-runs", response_model=AgentView, status_code=202)
    def start_agent(
        body: AgentRequest,
        background: BackgroundTasks,
        idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128),
        workspace=Depends(principal),
    ):
        service = agent_service()
        view, fresh = service.submit(workspace, body, idempotency_key)
        if fresh:
            background.add_task(service.execute, workspace, view.id)
        return view

    @app.get("/v1/agent-runs/{run_id}", response_model=AgentView)
    def read_agent(run_id: UUID, workspace=Depends(principal)):
        return agent_service().read(workspace, run_id)

    @app.post("/v1/agent-runs/{run_id}/terminate", response_model=AgentView)
    def terminate_agent(run_id: UUID, workspace=Depends(principal)):
        return agent_service().terminate(workspace, run_id)

    from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot, read_snapshot

    @app.get("/v1/evaluation-workspace", response_model=WorkspaceSnapshot)
    def evaluation_workspace(workspace=Depends(principal)):
        try:
            return read_snapshot(evaluation_root or settings().evaluation_workspace_root, workspace)
        except ValueError as exc:
            code = str(exc)
            raise HTTPException(404 if code == "evaluation_workspace_scope_mismatch" else 503, code) from None

    from citeweave.evaluation.foundation.quality_workspace import QualityTaskDetail, read_quality_detail

    @app.get(
        "/v1/evaluation-workspace/quality-batches/{batch_id}/tasks/{task_id}",
        response_model=QualityTaskDetail,
    )
    def evaluation_quality_task(batch_id: str, task_id: str, workspace=Depends(principal)):
        try:
            return read_quality_detail(
                evaluation_root or settings().evaluation_workspace_root, workspace, batch_id, task_id
            )
        except ValueError as exc:
            code = str(exc)
            missing = code in {"evaluation_workspace_scope_mismatch", "evaluation_quality_not_found"}
            raise HTTPException(404 if missing else 503, code) from None

    from citeweave.evaluation.foundation.quality_stage_facts import QualityStageFacts, stage_facts

    @app.get(
        "/v1/evaluation-workspace/quality-batches/{batch_id}/tasks/{task_id}/stage-observations",
        response_model=QualityStageFacts,
    )
    def evaluation_quality_stages(batch_id: str, task_id: str, workspace=Depends(principal)):
        return stage_facts(evaluation_quality_task(batch_id, task_id, workspace))

    @app.middleware("http")
    async def identity(request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers.update(
            {
                "X-Request-ID": request.state.request_id,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
            }
        )
        return response

    def error(request, code, status):
        mode_denied = reader_only and code in {
            "reader_ingestion_only",
            "conversation_runtime_unavailable",
            "agent_runtime_not_authorized",
        }
        return JSONResponse(
            {
                "error": {
                    "code": code,
                    "message": code,
                    "retryable": status in (429, 503) and not mode_denied,
                },
                "request_id": request.state.request_id,
            },
            status_code=status,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(request, str(exc.detail), exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return error(request, "validation_error", 422)

    @app.exception_handler(CoreConflict)
    async def conversation_conflict(request, exc):
        return error(request, str(exc), 409)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, exc):
        logging.error("database_error request=%s class=%s", request.state.request_id, type(exc).__name__)
        return error(request, "database_unavailable", 503)

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        with transaction() as db:
            db.execute(text("SELECT 1 FROM alembic_version"))
        return {"status": "ready", "capability": "durable_api", "model_health": "check_model_gateway"}

    @app.post("/v1/auth/session", status_code=204)
    def login(body: schemas.Login, request: Request, response: Response):
        origin_ok(request)
        if not hmac.compare_digest(body.token.get_secret_value(), admin_token):
            raise HTTPException(401, "unauthorized")
        expiry = str(int(time.time()) + 8 * 3600)
        response.set_cookie(
            "cw_session",
            expiry + "." + signature(expiry),
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=8 * 3600,
        )

    @app.delete("/v1/auth/session", status_code=204)
    def logout(response: Response, workspace=Depends(principal)):
        response.delete_cookie("cw_session")

    @app.post("/v1/knowledge-bases", response_model=schemas.KnowledgeBase, status_code=201)
    def create_kb(
        body: schemas.KnowledgeBaseCreate,
        response: Response,
        idempotency_key: str = Header(min_length=1, max_length=128),
        workspace=Depends(principal),
    ):
        row, created = catalog.create_kb(workspace, body, idempotency_key)
        response.status_code = 201 if created else 200
        return row

    @app.get("/v1/knowledge-bases", response_model=list[schemas.KnowledgeBase])
    def list_kbs(
        workspace=Depends(principal), limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
    ):
        with transaction() as db:
            return [
                schemas.KnowledgeBase.model_validate(r)
                for r in db.scalars(
                    select(KnowledgeBaseRow)
                    .where(KnowledgeBaseRow.workspace_id == workspace)
                    .order_by(KnowledgeBaseRow.created_at.desc(), KnowledgeBaseRow.id)
                    .limit(limit)
                    .offset(offset)
                )
            ]

    @app.get("/v1/knowledge-bases/{kb_id}", response_model=schemas.KnowledgeBase)
    def get_kb(kb_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            return schemas.KnowledgeBase.model_validate(catalog.authorized_kb(db, kb_id, workspace))

    @app.post(
        "/v1/knowledge-bases/{kb_id}/documents",
        response_model=schemas.UploadResult,
        status_code=202,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    mime: {"schema": {"type": "string", "format": "binary"}}
                    for mime in (
                        "application/pdf",
                        "text/plain",
                        "text/markdown",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            }
        },
    )
    async def upload(
        kb_id: UUID,
        request: Request,
        filename: str = Query(min_length=1, max_length=200),
        license: str = Query(pattern="^(original|CC0-1.0|CC-BY-4.0|permission-held|local-review-only)$"),
        document_id: UUID | None = None,
        revision_of: UUID | None = None,
        ingestion_profile: str = Query(
            default="pdf-glyph160-e5small-bm25-rrf60-bgev2-v1",
            pattern="^(pdf-glyph160-e5small-bm25-rrf60-bgev2-v1|general-text-pdf-v1|telecom-protocol-pdf-v[12]|docx-structure-v[123]|xlsx-structure-v1|local-review-pdf-v1|local-review-pdf-pages-v1|text-lines-v1|markdown-lines-v1)$",
        ),
        source_metadata: str | None = Query(default=None, max_length=10000),
        idempotency_key: str = Header(min_length=1, max_length=128),
        workspace=Depends(principal),
    ):
        from citeweave.document_profiles import (
            document_profile,
            local_processing_only,
            native_office,
            native_text,
            source_mime,
        )

        profile = document_profile(ingestion_profile)
        from citeweave.source_metadata import normalize_source_metadata

        try:
            registered_source = normalize_source_metadata(
                json.loads(source_metadata) if source_metadata is not None else None
            )
        except (ValueError, TypeError):
            raise HTTPException(422, "source_metadata_invalid") from None
        if license == "local-review-only" and not local_processing_only(profile):
            raise HTTPException(422, "local_review_license_requires_native_profile")
        if request.headers.get("content-type", "").split(";")[0] != source_mime(profile):
            raise HTTPException(
                415,
                "text_mime_required"
                if native_text(profile)
                else "native_office_mime_required"
                if native_office(profile)
                else "application_pdf_required",
            )
        data = bytearray()
        limit = (
            profile["limits"]["bytes"]
            if native_text(profile)
            else (10 if ingestion_profile == "pdf-glyph160-e5small-bm25-rrf60-bgev2-v1" else 32) * 1024 * 1024
        )
        async for part in request.stream():
            if len(data) + len(part) > limit:
                raise HTTPException(
                    413,
                    "text_size_limit" if native_text(profile) else f"pdf_max_{limit // (1024 * 1024)}_mib",
                )
            data.extend(part)
        from starlette.concurrency import run_in_threadpool

        return await run_in_threadpool(
            catalog.upload,
            workspace,
            kb_id,
            bytes(data),
            filename,
            license,
            idempotency_key,
            document_id,
            ingestion_profile,
            registered_source,
            revision_of=revision_of,
        )

    @app.post(
        "/v1/knowledge-bases/{kb_id}/document-versions/{version_id}/retry",
        response_model=schemas.UploadResult,
        status_code=202,
    )
    def retry_local_import(kb_id: UUID, version_id: UUID, workspace=Depends(principal)):
        """Use one failed local version as the idempotency identity for its successor."""
        return catalog.retry_local_import(workspace, kb_id, version_id)

    @app.get("/v1/knowledge-bases/{kb_id}/documents", response_model=list[schemas.Document])
    def documents(kb_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            catalog.authorized_kb(db, kb_id, workspace)
            return [
                catalog.document_view(db, r)
                for r in db.scalars(
                    select(DocumentRow)
                    .where(DocumentRow.kb_id == kb_id)
                    .order_by(DocumentRow.created_at.desc())
                )
            ]

    @app.get("/v1/documents/{document_id}", response_model=schemas.Document)
    def document(document_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            row = db.get(DocumentRow, document_id)
            if not row:
                raise HTTPException(404, "document_not_found")
            catalog.authorized_kb(db, row.kb_id, workspace)
            return catalog.document_view(db, row)

    @app.get("/v1/jobs/{job_id}", response_model=schemas.Job)
    def job(job_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            row = db.get(IngestionJobRow, job_id)
            if not row:
                raise HTTPException(404, "job_not_found")
            version = db.get(VersionRow, row.document_version_id)
            catalog.authorized_kb(db, version.kb_id, workspace)
            return schemas.Job.model_validate(row)

    @app.head("/v1/document-versions/{version_id}/content", response_class=Response)
    @app.get("/v1/document-versions/{version_id}/content")
    def content(request: Request, version_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            row = db.get(VersionRow, version_id)
            if not row:
                raise HTTPException(404, "version_not_found")
            catalog.authorized_kb(db, row.kb_id, workspace)
            # HEAD pays the same authorization and full local blob hash check
            # as GET. Only the payload transfer and client parsing can be saved.
            cfg = settings()
            data = LocalBlobStore(cfg.blob_root).get(row.blob_key)
            from citeweave.document_profiles import native_source, page_review, source_mime

            headers = {
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": ("attachment" if native_source(row.profile) else "inline")
                + "; filename*=UTF-8''"
                + quote(row.filename),
                "Content-Length": str(len(data)),
                "X-Source-SHA256": row.source_sha256,
            }
            if (
                cfg.reading_pdf_session_enabled
                and cfg.reading_research_enabled
                and cfg.reading_pdf_areas_enabled
                and row.status == "READY"
                and row.license == "local-review-only"
                and page_review(row.profile)
                and row.blob_key == row.source_sha256
            ):
                headers["X-CiteWeave-Open-Page"] = str(row.id)
            return Response(
                b"" if request.method == "HEAD" else data,
                media_type=source_mime(row.profile),
                headers=headers,
            )

    @app.get(
        "/v1/document-versions/{version_id}/native-evidence/{evidence_id}",
        response_model=schemas.NativeEvidenceView,
    )
    def native_evidence(version_id: UUID, evidence_id: UUID, workspace=Depends(principal)):
        from citeweave.document_profiles import native_source
        from citeweave.domain import ChunkRow, StructureNodeRow
        from citeweave.office_structure import native_evidence_payload
        from citeweave.structure_views import artifact_for

        with transaction() as db:
            artifact = artifact_for(db, workspace, version_id, None)
            version = db.get(VersionRow, version_id)
            if not native_source(version.profile):
                raise HTTPException(409, "native_office_version_required")
            chunk = db.get(ChunkRow, evidence_id)
            if chunk is None or chunk.version_id != version_id:
                raise HTTPException(404, "evidence_not_found")
            root = db.scalar(
                select(StructureNodeRow).where(
                    StructureNodeRow.artifact_id == artifact.id, StructureNodeRow.parent_node_id.is_(None)
                )
            )
            if root is None:
                raise HTTPException(409, "native_source_metadata_unavailable")
            try:
                payload = native_evidence_payload(version, artifact, root.details, chunk, workspace)
                payload["source_metadata"] = version.source_metadata
                return schemas.NativeEvidenceView.model_validate(payload)
            except (ValueError, KeyError):
                raise HTTPException(409, "native_source_identity_invalid") from None

    @app.post("/v1/queries", response_model=schemas.StreamEvent, response_class=StreamingResponse)
    def query(
        body: schemas.QueryCreate,
        idempotency_key: str = Header(min_length=1, max_length=128),
        workspace=Depends(principal),
    ):
        if reader_only:
            raise HTTPException(503, "reader_ingestion_only")
        from citeweave.answering import begin_query, stream_answer

        run = begin_query(workspace, body, idempotency_key)
        return StreamingResponse(
            stream_answer(run), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )

    @app.get("/v1/runs/{run_id}", response_model=schemas.Run)
    def run(run_id: UUID, workspace=Depends(principal)):
        with transaction() as db:
            row = db.scalar(
                select(QueryRunRow).where(QueryRunRow.id == run_id, QueryRunRow.workspace_id == workspace)
            )
            if not row:
                raise HTTPException(404, "run_not_found")
            from citeweave.query_evidence import read_query

            return schemas.Run.model_validate(read_query(row))

    @app.get("/v1/evidence/{evidence_id}", response_model=schemas.Citation)
    def evidence(evidence_id: UUID, run_id: UUID, workspace=Depends(principal)):
        from citeweave.answering import get_citation

        return get_citation(workspace, run_id, evidence_id)

    from citeweave.m2_api import mount

    mount(app, principal)
    from citeweave.structure_views import mount as mount_structure

    mount_structure(app, principal)
    from citeweave.reading_context import mount as mount_reading_context

    mount_reading_context(app, principal)
    from citeweave.briefing.api import mount as mount_briefing

    mount_briefing(app, principal)
    from citeweave.inspection import mount as mount_inspection

    mount_inspection(app, principal)
    from citeweave.runtime_operations import mount as mount_operations

    mount_operations(app, principal)

    from citeweave.conversation_api import mount as mount_conversations

    mount_conversations(app, principal, conversation_runtime)

    from citeweave.runtime_inspection import mount as mount_runtime_inspection

    mount_runtime_inspection(app, principal)

    from citeweave.context_inspection import mount as mount_context_inspection

    mount_context_inspection(app, principal)

    if lab_root:
        from citeweave.lab import install_lab

        install_lab(app, lab_root)
    if (settings().web_root / "assets").is_dir():
        # Windows registry can map .mjs to text/plain. Module workers require
        # JavaScript MIME with nosniff; keep PDF.js on its real worker path.
        mimetypes.init()
        mimetypes.add_type("text/javascript", ".mjs")
        if (settings().web_root / "pdfjs").is_dir():
            app.mount("/pdfjs", StaticFiles(directory=settings().web_root / "pdfjs"), name="pdfjs")

        @app.get("/original-handbook.pdf", include_in_schema=False)
        def original_example():
            return FileResponse(settings().web_root / "original-handbook.pdf", media_type="application/pdf")

        app.mount("/assets", StaticFiles(directory=settings().web_root / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path.startswith(("v1/", "health/", "pdfjs/")):
                raise HTTPException(404, "route_not_found")
            return FileResponse(settings().web_root / "index.html", headers={"Cache-Control": "no-store"})

    return app
