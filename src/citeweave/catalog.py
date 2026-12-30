"""Durable catalog commands; every returned view is detached from its transaction."""

import hashlib
import json
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert

from citeweave import schemas
from citeweave.blobs import LocalBlobStore
from citeweave.db import transaction
from citeweave.document_profiles import (
    document_profile,
    local_processing_only,
    native_office,
    native_text,
    page_review,
    structural,
    validate_profile,
)
from citeweave.domain import DocumentRow, IngestionJobRow, KnowledgeBaseRow, OutboxRow, VersionRow
from citeweave.pipeline import PIPELINE_VERSION
from citeweave.settings import settings
from citeweave.source_metadata import normalize_source_metadata


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def kb_in_workspace(identity: UUID, workspace: UUID):
    """The same ownership predicate for locked lookups and joined reads."""
    return and_(KnowledgeBaseRow.id == identity, KnowledgeBaseRow.workspace_id == workspace)


def authorized_kb(db, identity: UUID, workspace: UUID, lock=False, *, shared=False):
    query = select(KnowledgeBaseRow).where(kb_in_workspace(identity, workspace))
    row = db.scalar(query.with_for_update(read=shared) if lock else query)
    if row is None:
        raise HTTPException(404, "knowledge_base_not_found")
    return row


def create_kb(workspace: UUID, body: schemas.KnowledgeBaseCreate, key: str):
    digest = fingerprint(body.model_dump())
    with transaction() as db:
        identity = db.scalar(
            insert(KnowledgeBaseRow)
            .values(id=uuid4(), workspace_id=workspace, **body.model_dump(), key=key, fingerprint=digest)
            .on_conflict_do_nothing(index_elements=["workspace_id", "key"])
            .returning(KnowledgeBaseRow.id)
        )
        row = db.scalar(
            select(KnowledgeBaseRow).where(
                KnowledgeBaseRow.workspace_id == workspace, KnowledgeBaseRow.key == key
            )
        )
        if row.fingerprint != digest:
            raise HTTPException(409, "idempotency_conflict")
        return schemas.KnowledgeBase.model_validate(row), identity is not None


def _submitted(db, kb_id: UUID, key: str, digest: str) -> schemas.UploadResult | None:
    row = db.scalar(select(VersionRow).where(VersionRow.kb_id == kb_id, VersionRow.key == key))
    if row:
        if row.fingerprint != digest:
            raise HTTPException(409, "idempotency_conflict")
        job = db.scalar(
            select(IngestionJobRow).where(
                IngestionJobRow.document_version_id == row.id, IngestionJobRow.kind == "ingest"
            )
        )
        return schemas.UploadResult(
            version=schemas.Version.model_validate(row), job=schemas.Job.model_validate(job)
        )
    return None


def _check_page_revision(db, document: DocumentRow, expected: UUID, sha: str) -> None:
    # The quota/operation check and logical document lock are held by upload.
    # Do not decide from a filename, or first read a cross-workspace version.
    if document.active_version_id != expected:
        raise HTTPException(409, "pdf_revision_stale")
    base = db.get(VersionRow, expected)
    if (
        base is None
        or base.document_id != document.id
        or base.kb_id != document.kb_id
        or base.status != "READY"
        or base.license != "local-review-only"
        or base.source_metadata
        or not page_review(base.profile)
    ):
        raise HTTPException(409, "pdf_revision_ineligible")
    if base.source_sha256 == sha:
        raise HTTPException(409, "pdf_revision_unchanged")
    # An in-flight upload may replace this base before the reader has seen
    # it. A failed import does not retire the last readable edition.
    if db.scalar(
        select(VersionRow.id)
        .where(
            VersionRow.document_id == document.id,
            VersionRow.status.not_in(("READY", "FAILED_FINAL")),
        )
        .limit(1)
    ):
        raise HTTPException(409, "pdf_revision_pending")


def upload(
    workspace,
    kb_id,
    data: bytes,
    filename: str,
    license: str,
    key: str,
    document_id: UUID | None,
    ingestion_profile: str = PIPELINE_VERSION,
    source_metadata: dict | None = None,
    *,
    revision_of: UUID | None = None,
):
    try:
        registered_source = normalize_source_metadata(source_metadata)
    except ValueError:
        raise HTTPException(422, "source_metadata_invalid") from None
    profile = document_profile(ingestion_profile)
    target = structural(profile)
    if page_review(profile):
        if not (settings().reading_research_enabled and settings().reading_pdf_areas_enabled):
            raise HTTPException(409, "pdf_area_disabled")
        if license != "local-review-only" or registered_source:
            raise HTTPException(422, "pdf_area_local_source_required")
    if license == "local-review-only" and not local_processing_only(profile):
        raise HTTPException(422, "local_review_license_requires_native_profile")
    if native_text(profile):
        from citeweave.text_lines import check_text

        try:
            check_text(data, profile, filename)
        except ValueError as exc:
            raise HTTPException(
                422,
                str(exc)
                if str(exc)
                in {
                    "text_utf8_required",
                    "text_control_invalid",
                    "text_extension_mismatch",
                    "text_line_limit",
                    "text_block_limit",
                    "text_no_complete_prose",
                }
                else "text_source_invalid",
            ) from None
    elif native_office(profile):
        from citeweave.office_parsing import DOCX_MAIN, XLSX_MAIN, OfficeLimits, Package

        try:
            package = Package(data, OfficeLimits(**profile["office_limits"]))
            try:
                expected = DOCX_MAIN if profile["source_format"] == "DOCX" else XLSX_MAIN
                if package.types.get(package.main_part) != expected:
                    raise ValueError("office_main_type_mismatch")
            finally:
                package.archive.close()
        except (ValueError, OSError, KeyError):
            raise HTTPException(422, "native_office_package_invalid") from None
    elif not data.startswith(b"%PDF-") or not 0 < len(data) <= (32 if target else 10) * 1024 * 1024:
        raise HTTPException(422, "pdf_required_max_32_mib" if target else "pdf_required_max_10_mib")
    source_sha = hashlib.sha256(data).hexdigest()
    parts: list[object] = [source_sha, filename, license, str(document_id)]
    if target:
        parts.append(profile)
    if registered_source:
        parts.append({"source_metadata": registered_source})
    if revision_of is not None:
        if document_id is None or not page_review(profile):
            raise HTTPException(422, "pdf_revision_target_required")
        parts.append({"revision_of": str(revision_of)})
    digest = fingerprint(parts)
    with transaction() as db:
        authorized_kb(db, kb_id, workspace, lock=True)
        if prior := _submitted(db, kb_id, key, digest):
            return prior
        if document_id:
            document = db.scalar(
                select(DocumentRow)
                .where(DocumentRow.id == document_id, DocumentRow.kb_id == kb_id)
                .with_for_update()
            )
            if not document:
                raise HTTPException(404, "document_not_found")
            if revision_of is not None:
                _check_page_revision(db, document, revision_of, source_sha)
            sequence = (
                db.scalar(select(func.max(VersionRow.sequence)).where(VersionRow.document_id == document_id))
                + 1
            )
        else:
            if (
                db.scalar(select(func.count()).select_from(DocumentRow).where(DocumentRow.kb_id == kb_id))
                >= 10
            ):
                raise HTTPException(409, "m1_max_10_documents_per_kb")
            document = DocumentRow(id=uuid4(), kb_id=kb_id, title=filename)
            db.add(document)
            db.flush()
            sequence = 1
        # Parsing and model work remain in the worker.
        blob_key = LocalBlobStore(settings().blob_root).put(data)
        row = VersionRow(
            id=uuid4(),
            document_id=document.id,
            kb_id=kb_id,
            sequence=sequence,
            filename=filename,
            license=license,
            source_sha256=blob_key,
            blob_key=blob_key,
            profile=profile,
            source_metadata=registered_source,
            key=key,
            fingerprint=digest,
        )
        return _submit_ingest(db, row)


def _submit_ingest(db, row: VersionRow) -> schemas.UploadResult:
    profile = row.profile
    db.add(row)
    db.flush()
    job = IngestionJobRow(
        id=uuid4(),
        document_version_id=row.id,
        max_attempts=settings().max_attempts,
        pipeline_version=profile["pipeline"],
        absolute_deadline=db.scalar(select(func.clock_timestamp()))
        + timedelta(
            seconds=profile["limits"]["deadline_seconds"]
            if structural(profile)
            else settings().ingestion_deadline_seconds
        ),
    )
    db.add(job)
    db.flush()
    db.add(OutboxRow(job_id=job.id))
    return schemas.UploadResult(
        version=schemas.Version.model_validate(row), job=schemas.Job.model_validate(job)
    )


def retry_local_import(workspace: UUID, kb_id: UUID, version_id: UUID) -> schemas.UploadResult:
    """One explicit successor per failed source. Never reset the exhausted job."""
    key = f"retry-local-v1:{version_id}"
    with transaction() as db:
        # Same serialization point as upload. Replays and concurrent callers
        # must agree before a new sequence or outbox entry can be allocated.
        authorized_kb(db, kb_id, workspace, lock=True)
        failed = db.scalar(select(VersionRow).where(VersionRow.id == version_id, VersionRow.kb_id == kb_id))
        if failed is None:
            raise HTTPException(404, "version_not_found")
        if (
            failed.status != "FAILED_FINAL"
            or failed.license != "local-review-only"
            or failed.source_metadata
            or failed.blob_key != failed.source_sha256
            or not local_processing_only(failed.profile)
        ):
            raise HTTPException(409, "local_retry_ineligible")
        job = db.scalar(
            select(IngestionJobRow).where(
                IngestionJobRow.document_version_id == version_id, IngestionJobRow.kind == "ingest"
            )
        )
        if (
            job is None
            or job.status != "FAILED_FINAL"
            or job.pipeline_version != failed.profile.get("pipeline")
        ):
            raise HTTPException(409, "local_retry_ineligible")
        digest = fingerprint(
            {
                "action": key,
                "source": failed.source_sha256,
                "document": str(failed.document_id),
                "filename": failed.filename,
                "license": failed.license,
                "profile": failed.profile,
            }
        )
        if prior := _submitted(db, kb_id, key, digest):
            return prior
        document = db.scalar(
            select(DocumentRow)
            .where(DocumentRow.id == failed.document_id, DocumentRow.kb_id == kb_id)
            .with_for_update()
        )
        newest = db.scalar(
            select(func.max(VersionRow.sequence)).where(VersionRow.document_id == failed.document_id)
        )
        if document is None or newest != failed.sequence:
            raise HTTPException(409, "local_retry_superseded")
        try:
            profile = validate_profile(failed.profile)
            store = LocalBlobStore(settings().blob_root)
            if not 0 < store.path(failed.blob_key).stat().st_size <= profile["limits"]["bytes"]:
                raise ValueError("invalid_source_length")
            store.get(failed.blob_key)  # checks the immutable source hash
        except (OSError, ValueError):
            raise HTTPException(409, "local_retry_source_invalid") from None
        return _submit_ingest(
            db,
            VersionRow(
                id=uuid4(),
                kb_id=kb_id,
                document_id=document.id,
                sequence=newest + 1,
                key=key,
                fingerprint=digest,
                filename=failed.filename,
                license=failed.license,
                profile=profile,
                blob_key=failed.blob_key,
                source_sha256=failed.source_sha256,
                source_metadata={},
            ),
        )


def document_view(db, doc):
    rows = db.execute(
        select(VersionRow, IngestionJobRow)
        .join(IngestionJobRow, IngestionJobRow.document_version_id == VersionRow.id)
        .where(VersionRow.document_id == doc.id, IngestionJobRow.kind == "ingest")
        .order_by(VersionRow.sequence.desc())
    ).all()
    return schemas.Document(
        id=doc.id,
        kb_id=doc.kb_id,
        title=doc.title,
        active_version_id=doc.active_version_id,
        versions=[
            schemas.UploadResult(version=schemas.Version.model_validate(v), job=schemas.Job.model_validate(j))
            for v, j in rows
        ],
    )
