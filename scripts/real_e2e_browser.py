"""Actual React/FastAPI/owned PostgreSQL readback; never submits another paid task."""

import json
import secrets
import socket
import subprocess
import threading
import time

import uvicorn

from citeweave.api import create_app
from citeweave.settings import ROOT


def verify(workspace, kb, rows, store, agent_runtime, *, arm="pool20"):
    token = secrets.token_urlsafe(36)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_app(admin_token=token, workspace_id=workspace, agent_runtime=agent_runtime)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    private = store.root / "browser-private.json"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started
        rag = []
        for row in rows:
            if row["arm"] != arm or not row.get("turns"):
                continue
            if len(rag) >= 6 and len(row["turns"]) == 1:
                continue
            final = row["turns"][-1]
            rag.append(
                dict(
                    case=row["case_id"],
                    conversation=final["conversation_id"],
                    runs=[t["run_id"] for t in row["turns"]],
                    versions=final["readback"]["turn"]["request"]["scope"]["version_ids"],
                    accepted=final["accepted"],
                    status=final["status"],
                    text=final["readback"]["accepted"]["result"]["text"] if final["accepted"] else None,
                )
            )
        private.write_text(
            json.dumps(
                dict(
                    base=f"http://127.0.0.1:{port}",
                    token=token,
                    kb_id=str(kb),
                    output=str(store.root),
                    rag=rag,
                    runs=[
                        dict(
                            case=r["case_id"],
                            id=r["view"]["id"],
                            goal=r["view"]["request"]["goal"],
                            status=r["status"],
                            error_code=r["view"]["error_code"],
                            final_answer=r["actual_answer"],
                        )
                        for r in rows
                        if "view" in r and r["arm"] == arm
                    ],
                )
            ),
            "utf8",
        )
        for name, script in (("rag", "real_e2e_browser.cjs"), ("agent", "evaluation_e5b_browser_read.cjs")):
            result = subprocess.run(
                ["node", str(ROOT / "scripts" / script), str(private)], capture_output=True, timeout=180
            )
            store.write(
                "browser-process-" + name,
                dict(
                    returncode=result.returncode,
                    stdout=result.stdout.decode("utf8", "replace"),
                    stderr=result.stderr.decode("utf8", "replace"),
                ),
            )
    finally:
        server.should_exit = True
        thread.join(10)
        private.unlink(missing_ok=True)
