"""Actual upload/READY/query/citation/original/Workspace journey, no paid Provider."""

import json
import os
import secrets
import subprocess
import sys
import threading
import time
from uuid import uuid4

from evaluation_e5b import Store
from qdrant_client import QdrantClient
from rc_integration import cleanup_product, prepare
from rc_readiness import RUN
from sqlalchemy import select

from citeweave import answering, catalog, schemas
from citeweave.api import create_app
from citeweave.db import migrate, transaction
from citeweave.domain import IngestionJobRow
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.ingestion import run_ingestion
from citeweave.settings import ROOT, settings


def run(name):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_conversation_browser import serve
    from test_m1_endtoend import FakeProvider

    prepare()
    output = RUN / name
    if output.exists():
        raise ValueError("rc_fresh_journey_output_required")
    store = Store(output)

    class UploadObservation:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            upload = scope.get("path", "").endswith("/documents")
            capture = scope.get("method") == "POST" and (upload or scope.get("path") == "/v1/queries")
            parts, status = [], None

            async def observed(message):
                nonlocal status
                if capture and message["type"] == "http.response.start":
                    status = message["status"]
                if capture and message["type"] == "http.response.body":
                    parts.append(message.get("body", b""))
                    if not message.get("more_body", False):
                        raw = b"".join(parts).decode("utf8")
                        store.write(
                            "actual-upload-response" if upload else "actual-query-response",
                            dict(
                                status=status,
                                body=json.loads(raw) if upload else raw,
                                observer="Unmodified actual ASGI response; delegated each frame unchanged",
                            ),
                        )
                await send(message)

            await self.app(scope, receive, observed)

    settings().blob_root = output / "blobs"
    answering.DeepSeekProvider = FakeProvider
    client = QdrantClient(url=settings().qdrant_url)
    assert not client.get_collections().collections
    token = secrets.token_urlsafe(32)
    with owned_database() as owner:
        migrate()
        store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
        workspace = settings().workspace_id
        kb, _ = catalog.create_kb(
            workspace, schemas.KnowledgeBaseCreate(name="RC original UI journey"), str(uuid4())
        )
        stopped = threading.Event()
        errors = []
        stages = []

        def drive():
            try:
                while not stopped.wait(0.2):
                    with transaction() as db:
                        require_owned_database(db.connection())
                        jobs = list(
                            db.scalars(select(IngestionJobRow.id).where(IngestionJobRow.status == "PENDING"))
                        )
                    for job in jobs:
                        start = time.monotonic()
                        run_ingestion(str(job))
                        with transaction() as db:
                            row = db.get(IngestionJobRow, job)
                            stages.append(
                                dict(
                                    job_id=str(job),
                                    status=row.status,
                                    elapsed_ms=(time.monotonic() - start) * 1000,
                                )
                            )
            except Exception as exc:
                errors.append(type(exc).__name__)

        driver = threading.Thread(target=drive, daemon=True)
        driver.start()
        private = output / "browser-private.json"
        try:
            with serve(
                UploadObservation(create_app(token, workspace, evaluation_root=RUN / "projection-02"))
            ) as base:
                private.write_text(
                    json.dumps(
                        dict(
                            base=base,
                            token=token,
                            kb_id=str(kb.id),
                            output=str(output),
                            pdf=str(ROOT / "apps/web/public/original-handbook.pdf"),
                            question="湖畔观测站温度采样频率和数据保留时间？",
                        )
                    ),
                    encoding="utf8",
                )
                result = subprocess.run(
                    ["node", str(ROOT / "scripts/rc_journey.cjs"), str(private)],
                    cwd=ROOT,
                    capture_output=True,
                    timeout=180,
                    env={**os.environ, "DEEPSEEK_API_KEY": ""},
                )
                store.write(
                    "browser-process",
                    dict(
                        returncode=result.returncode,
                        stdout=result.stdout.decode("utf8", "replace"),
                        stderr=result.stderr.decode("utf8", "replace"),
                    ),
                )
                if result.returncode:
                    raise RuntimeError("rc_actual_product_journey_failed")
                assert not errors and stages and all(s["status"] == "READY" for s in stages)
                store.write(
                    "actual-ingestion",
                    dict(
                        dispatch="Harness polls own PG and invokes actual ingestion; not Celery delivery proof",
                        stages=stages,
                        errors=errors,
                        models="Actual E5/BGE",
                        provider="Synthetic generation; zero paid requests",
                    ),
                )
        finally:
            private.unlink(missing_ok=True)
            stopped.set()
            driver.join(timeout=60)
            assert not driver.is_alive()
            cleanup_product(owner, client, {}, Store(output / "cleanup"))
    client.close()
    store.write("cleanup-final", dict(owned_database_removed=True, collections=0, provider_paid_calls=0))
    print("RC_PRODUCT_JOURNEY PASS", flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
