"""Controlled terminal ingest failures on a private PG test catalog. No generation."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from citeweave import catalog, ingestion_state, schemas
from citeweave.api import create_app
from citeweave.db import migrate, transaction
from citeweave.domain import DocumentRow, IngestionJobRow, OutboxRow, VersionRow
from citeweave.ingestion import run_ingestion

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("CW_RUN_INTEGRATION"), reason="isolated PG and index required"),
]

TEXT = b"Workshop log\nWe will compare the readings after the next inspection.\n"


@pytest.fixture
def local():
    migrate()
    owner = uuid4()
    kb, _ = catalog.create_kb(owner, schemas.KnowledgeBaseCreate(name="Reader recovery"), "create")
    return owner, kb.id


def offered(local, *, doc=None, license="local-review-only", registration=None, failed=True):
    entry = catalog.upload(
        *local, TEXT, "inspection.txt", license, uuid4().hex, doc, "text-lines-v1", registration
    )
    if failed:
        lease = ingestion_state.claim(entry.job.id, uuid4().hex)
        ingestion_state.fail(
            entry.job.id, lease["fence"], "fixture_failure", "Controlled failure", permanent=True
        )
    return entry


def route(local, item):
    return f"/v1/knowledge-bases/{local[1]}/document-versions/{item.version.id}/retry"


def client(owner):
    token = uuid4().hex + uuid4().hex
    return TestClient(create_app(token, owner), headers={"Authorization": "Bearer " + token})


def test_concurrent_retry_keeps_old_job_and_publishes_one_version(local):
    original = offered(local)
    with transaction() as db:
        events = db.get(IngestionJobRow, original.job.id).events
    with client(uuid4()) as foreign:
        assert foreign.post(route(local, original)).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: catalog.retry_local_import(*local, original.version.id), range(2)))
    assert len({r.job.id for r in results}) == 1
    first = results[0]
    assert (
        first.version.id != original.version.id and first.version.document_id == original.version.document_id
    )
    assert first.version.sequence == 2 and first.version.status == "PENDING"
    assert first.version.source_sha256 == original.version.source_sha256
    assert first.version.license == original.version.license
    assert first.version.profile == original.version.profile
    assert first.job.attempt == 0
    with transaction() as db:
        assert db.get(DocumentRow, original.version.document_id).active_version_id is None
        assert db.get(OutboxRow, first.job.id)
        assert (
            db.scalar(select(func.count()).select_from(VersionRow).where(VersionRow.kb_id == local[1])) == 2
        )
    run_ingestion(str(first.job.id))
    with client(local[0]) as c:
        replay = c.post(route(local, original))
        assert replay.status_code == 202 and replay.json()["version"]["id"] == str(first.version.id)
        assert replay.json()["version"]["status"] == "READY"
        assert c.post(route(local, first)).status_code == 409
    with transaction() as db:
        assert db.get(DocumentRow, original.version.document_id).active_version_id == first.version.id
        old = db.get(IngestionJobRow, original.job.id)
        assert old.status == "FAILED_FINAL" and old.events == events
        assert db.get(VersionRow, original.version.id).status == "FAILED_FINAL"


def test_local_retry_refuses_other_versions_states_and_permissions(local):
    old = offered(local)
    latest = offered(local, doc=old.version.document_id, failed=False)
    other = offered(local, license="original")
    registered = offered(local, registration={"publisher": "Example publisher"})
    with client(local[0]) as c:
        for case in [old, latest, other, registered]:
            assert c.post(route(local, case)).status_code == 409
        assert c.post(route((local[0], uuid4()), old)).status_code == 404
    with transaction() as db:
        assert (
            db.scalar(select(func.count()).select_from(VersionRow).where(VersionRow.kb_id == local[1])) == 4
        )


def test_local_retry_requires_original_integrity(local, monkeypatch):
    source = offered(local)

    def changed(*args):
        raise ValueError("blob_integrity_mismatch")

    monkeypatch.setattr(catalog.LocalBlobStore, "get", changed)
    with pytest.raises(HTTPException) as error:
        catalog.retry_local_import(*local, source.version.id)
    assert error.value.status_code == 409 and error.value.detail == "local_retry_source_invalid"
    with transaction() as db:
        assert (
            db.scalar(select(func.count()).select_from(VersionRow).where(VersionRow.kb_id == local[1])) == 1
        )


def test_local_retry_rolls_back_after_job_flush(local, monkeypatch):
    source = offered(local)
    real = catalog._submit_ingest

    def stop_after_flush(db, row):
        real(db, row)
        db.flush()
        raise RuntimeError("controlled_failure_before_commit")

    with monkeypatch.context() as context:
        context.setattr(catalog, "_submit_ingest", stop_after_flush)
        with pytest.raises(RuntimeError, match="controlled_failure_before_commit"):
            catalog.retry_local_import(*local, source.version.id)
    with transaction() as db:
        assert (
            db.scalar(select(func.count()).select_from(VersionRow).where(VersionRow.kb_id == local[1])) == 1
        )
    assert catalog.retry_local_import(*local, source.version.id).version.sequence == 2
