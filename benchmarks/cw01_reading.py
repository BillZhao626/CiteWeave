"""Normal application readback on an existing owned DB; no model dispatch.

The owner process must remain running. This does not restore/copy a database,
create a grant, replay answers or replace PostgreSQL with receipt files.
"""

import argparse
import os
from pathlib import Path
from uuid import UUID

import uvicorn
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import make_url
from starlette.responses import JSONResponse

from benchmarks.memory_study import read, save
from citeweave.api import create_app
from citeweave.db import transaction
from citeweave.settings import ROOT, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("configuration", "service-root", "checkpoint", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--port", type=int, default=18756)
    parser.add_argument("--closed-campaign", action="store_true")
    args = parser.parse_args()
    if args.out.exists() or not args.out.resolve().is_relative_to(ROOT / ".runtime"):
        raise ValueError("new_ignored_reading_directory_required")
    private, service, checkpoint = (
        read(args.configuration),
        read(args.service_root / "service.json"),
        read(args.checkpoint / "resume.private.json"),
    )
    os.environ.update({k: v for k, v in private.items() if k not in {"DEEPSEEK_API_KEY", "CW_DATABASE_URL"}})
    os.environ["DEEPSEEK_API_KEY"] = ""
    settings.cache_clear()
    config = settings()
    config.database_url = SecretStr(
        make_url(private["CW_TEST_POSTGRES_ADMIN_URL"])
        .set(database=service["database"])
        .render_as_string(hide_password=False)
    )
    config.workspace_id = UUID(checkpoint["workspace_id"])
    config.blob_root, config.web_root = Path(checkpoint["blob_root"]), ROOT / "apps/web/dist"

    # Normal durable readbacks use PostgreSQL row locks, including FOR UPDATE.
    # Keep that existing consistency path and reject HTTP mutations below.
    with transaction() as db:
        identity = db.execute(
            text(
                "SELECT current_database(), shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
            )
        ).one()
        if identity[0] != service["database"] or not (identity[1] or "").startswith(
            "citeweave-evaluation-owner:"
        ):
            raise ValueError("existing_owned_database_read_identity_required")
    app = create_app()

    @app.middleware("http")
    async def reading_only(request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not request.url.path.startswith("/v1/auth/"):
            code = "candidate_new_model_authorization_required"
            return JSONResponse(
                {"error": {"code": code, "message": code, "retryable": False}}, status_code=403
            )
        return await call_next(request)

    save(
        args.out / "service.json",
        dict(
            url=f"http://localhost:{args.port}",
            pid=os.getpid(),
            database=service["database"],
            normal_application=True,
            postgres_readback=True,
            provider_requests=0,
            model_authorization="CW01_PHASE_CLOSED_NO_MORE_SENDS"
            if args.closed_campaign
            else "BLOCKED_EXISTING_TOTAL_POLICY",
            parent_service=str(args.service_root),
            no_database_or_raw_run_copy=True,
            http_mutations="DENIED_EXCEPT_SESSION_AUTH; NORMAL_READBACK_ROW_LOCKS_RETAINED",
        ),
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="critical", access_log=False)


if __name__ == "__main__":
    main()
