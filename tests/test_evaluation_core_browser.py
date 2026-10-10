"""Real HTTP/PG/Chromium workspace path over actual E2 projection; no provider."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import test_conversation_postgres as pg
from conversation_evidence_fixtures import require_isolated_database
from test_conversation_browser import serve
from test_conversation_postgres import metadata

from citeweave.api import create_app
from citeweave.db import engine
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot
from citeweave.settings import ROOT, settings

isolated_pg = pg.isolated_pg

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("CW_RUN_INTEGRATION"),
        reason="requires owned UUID PostgreSQL and built Chromium workspace",
    ),
]


def test_actual_e2_workspace_browser_path(tmp_path, monkeypatch):
    with engine().connect() as connection:
        require_isolated_database(connection)
    projection = Path(os.environ["CW_E3_PROJECTION"])
    snapshot = WorkspaceSnapshot.model_validate_json((projection / "workspace.json").read_bytes())
    workspace, _ = metadata()
    snapshot = snapshot.model_copy(update={"workspace_id": workspace})
    (tmp_path / "workspace.json").write_bytes(canonical(snapshot))

    def deny_external(*args, **kwargs):
        raise AssertionError("evaluation_workspace_must_not_dispatch_external_calls")

    monkeypatch.setattr("httpx.Client.send", deny_external)
    monkeypatch.setattr("httpx.AsyncClient.send", deny_external)
    assert (settings().web_root / "index.html").is_file()
    with serve(
        create_app("synthetic-e3-browser-token-not-a-secret", workspace, evaluation_root=tmp_path)
    ) as url:
        env = {**os.environ, "CW_E3_BROWSER_URL": url, "CW_E3_BROWSER_OUTPUT": str(projection / "browser")}
        subprocess.run(
            [
                shutil.which("node"),
                "node_modules/@playwright/test/cli.js",
                "test",
                "--config",
                "playwright.evaluation.config.ts",
            ],
            cwd=ROOT / "apps/web",
            env=env,
            check=True,
            timeout=120,
        )
