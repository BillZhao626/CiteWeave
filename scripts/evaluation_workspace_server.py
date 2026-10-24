"""Serve the existing workspace in a bounded, owned UUID database; never migrate the app DB."""

import argparse
import json
import os
from pathlib import Path
from threading import Event, Thread, Timer

import uvicorn
from pydantic import SecretStr

from citeweave.api import create_app
from citeweave.evaluation.foundation.database_safety import owned_database, test_admin_url
from citeweave.evaluation.foundation.workspace import read_snapshot
from citeweave.settings import ROOT, settings


def save_owner(output, owner):
    """Persist exact recovery custody before serving; this file never authorizes deletion."""
    with (output / "database-owner.json").open("x", encoding="utf8") as file:
        json.dump(dict(name=owner.name, oid=owner.oid, marker=owner.marker), file)
        file.flush()
        os.fsync(file.fileno())


def watch_stop_request(output, stopped, request_exit):
    """A fixed local sentinel only requests normal server shutdown; no path is read or deleted."""
    while not stopped.is_set():
        if (output / "stop-requested").exists():
            request_exit("stop_requested")
            return
        stopped.wait(0.2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", type=Path, required=True)
    parser.add_argument("--port", type=int, default=15203)
    parser.add_argument("--duration", type=int, default=600, help="bounded lifetime in seconds, max3600")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.output.absolute()
    if (
        output.exists()
        or not output.resolve().is_relative_to((ROOT / ".runtime/evaluation/e3").resolve())
        or any(p.is_symlink() or p.is_junction() for p in (output, *output.parents))
    ):
        raise ValueError("fresh_ignored_e3_output_required")
    if not 1 <= args.port <= 65535 or not 5 <= args.duration <= 3600:
        raise ValueError("bounded_local_workspace_server_required")
    config = settings()
    read_snapshot(args.projection, config.workspace_id)
    url = test_admin_url()
    output.mkdir(parents=True)
    database = None
    removed = False
    stop_reason = None
    try:
        with owned_database(url.render_as_string(hide_password=False)) as owner:
            database = owner.name
            save_owner(output, owner)
            config.deepseek_api_key = SecretStr("")
            config.model_token = SecretStr("")
            config.conversation_runtime_policy = None
            config.blob_root = output / "blobs"
            app = create_app(evaluation_root=args.projection)

            @app.middleware("http")
            async def read_only_workspace(request, call_next):
                if request.method not in {"GET", "HEAD", "OPTIONS"} and not (
                    request.method == "POST" and request.url.path == "/v1/auth/session"
                ):
                    from fastapi.responses import JSONResponse

                    return JSONResponse(status_code=405, content={"detail": "evaluation_workspace_read_only"})
                return await call_next(request)

            server = uvicorn.Server(
                uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="error", access_log=False)
            )

            def request_exit(reason):
                nonlocal stop_reason
                if stop_reason is None:
                    stop_reason = reason
                server.should_exit = True

            stopped = Event()
            watcher = Thread(target=watch_stop_request, args=(output, stopped, request_exit), daemon=True)
            timer = Timer(args.duration, lambda: request_exit("duration"))
            timer.daemon = True
            try:
                watcher.start()
                timer.start()
                print("Evaluation workspace local server started; provider-free.", flush=True)
                server.run()
                stop_reason = stop_reason or "server_returned"
            finally:
                timer.cancel()
                stopped.set()
                if watcher.ident is not None:
                    watcher.join(timeout=2)
        removed = True
    finally:
        (output / "server-receipt.json").write_text(
            json.dumps(
                dict(
                    owned_database=database,
                    created=database is not None,
                    final_owned_database="REMOVED" if removed else "NOT_CONFIRMED_REMOVED",
                    configured_database_migrated=False,
                    provider_calls=0,
                    stop_reason=stop_reason,
                )
            ),
            encoding="utf8",
        )


if __name__ == "__main__":
    main()
