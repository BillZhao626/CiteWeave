"""Original synthetic launcher controls; no real PostgreSQL, HTTP, or Provider."""

import importlib.util
import json
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/evaluation_workspace_server.py"
spec = importlib.util.spec_from_file_location("synthetic_workspace_server_control", SCRIPT)
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


def setup_launcher(tmp_path, monkeypatch, *, stop="sentinel", cleanup_error=False):
    output = tmp_path / ".runtime/evaluation/e3/synthetic-server"
    owner = SimpleNamespace(
        name="cw_conversation_test_" + uuid4().hex, oid=123456, marker="synthetic-owner-marker"
    )
    config = SimpleNamespace(workspace_id=uuid4())
    state = {"entered": False, "cleanup_attempted": False, "served": False, "timer_cancelled": False}
    admin_sentinel = "synthetic-admin-secret-must-never-appear-in-receipts"

    @contextmanager
    def owned_database(value):
        assert value == admin_sentinel
        state["entered"] = True
        try:
            yield owner
        finally:
            state["cleanup_attempted"] = True
            if cleanup_error:
                raise RuntimeError("synthetic_cleanup_identity_mismatch")

    class App:
        def middleware(self, kind):
            assert kind == "http"
            return lambda fn: fn

    class Server:
        def __init__(self, value):
            self.should_exit = False

        def run(self):
            # Ownership must already be durable before the first serving operation.
            saved = json.loads((output / "database-owner.json").read_text(encoding="utf8"))
            assert saved == dict(name=owner.name, oid=owner.oid, marker=owner.marker)
            state["served"] = True
            if stop == "sentinel":
                (output / "stop-requested").write_text("", encoding="utf8")
            if stop == "server_error":
                raise RuntimeError("synthetic_server_error")
            deadline = time.monotonic() + 2
            while not self.should_exit and time.monotonic() < deadline:
                time.sleep(0.01)
            assert self.should_exit, "synthetic graceful stop was not observed"

    class Timer:
        def __init__(self, duration, callback):
            assert duration == 5
            self.callback = callback

        def start(self):
            if stop == "duration":
                self.callback()

        def cancel(self):
            state["timer_cancelled"] = True

    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher, "settings", lambda: config)
    monkeypatch.setattr(launcher, "read_snapshot", lambda projection, workspace: None)
    monkeypatch.setattr(
        launcher, "test_admin_url", lambda: SimpleNamespace(render_as_string=lambda **kwargs: admin_sentinel)
    )
    monkeypatch.setattr(launcher, "owned_database", owned_database)
    monkeypatch.setattr(launcher, "create_app", lambda **kwargs: App())
    monkeypatch.setattr(launcher.uvicorn, "Config", lambda *args, **kwargs: SimpleNamespace())
    monkeypatch.setattr(launcher.uvicorn, "Server", Server)
    monkeypatch.setattr(launcher, "Timer", Timer)
    args = [
        "--projection",
        str(tmp_path / "synthetic-projection"),
        "--output",
        str(output),
        "--duration",
        "5",
    ]
    return args, output, owner, state, admin_sentinel


@pytest.mark.parametrize("stop", ("sentinel", "duration"))
def test_normal_stop_persists_exact_owner_before_serving_and_cleans_owned_context(
    tmp_path, monkeypatch, stop
):
    args, output, owner, state, admin_sentinel = setup_launcher(tmp_path, monkeypatch, stop=stop)
    launcher.main(args)
    assert state == dict(entered=True, cleanup_attempted=True, served=True, timer_cancelled=True)
    receipt = json.loads((output / "server-receipt.json").read_text(encoding="utf8"))
    assert receipt["owned_database"] == owner.name
    assert receipt["final_owned_database"] == "REMOVED"
    assert receipt["stop_reason"] == ("stop_requested" if stop == "sentinel" else "duration")
    assert receipt["provider_calls"] == 0 and receipt["configured_database_migrated"] is False
    assert admin_sentinel not in (output / "database-owner.json").read_text(encoding="utf8")
    assert admin_sentinel not in (output / "server-receipt.json").read_text(encoding="utf8")


def test_cleanup_failure_never_claims_removal_and_keeps_owner_custody(tmp_path, monkeypatch):
    args, output, owner, state, _ = setup_launcher(tmp_path, monkeypatch, cleanup_error=True)
    with pytest.raises(RuntimeError, match="synthetic_cleanup_identity_mismatch"):
        launcher.main(args)
    receipt = json.loads((output / "server-receipt.json").read_text(encoding="utf8"))
    assert state["cleanup_attempted"] and receipt["final_owned_database"] == "NOT_CONFIRMED_REMOVED"
    assert json.loads((output / "database-owner.json").read_text(encoding="utf8"))["oid"] == owner.oid


def test_server_exception_stops_controls_and_preserves_exact_owner_receipt(tmp_path, monkeypatch):
    args, output, owner, state, _ = setup_launcher(tmp_path, monkeypatch, stop="server_error")
    with pytest.raises(RuntimeError, match="synthetic_server_error"):
        launcher.main(args)
    assert state["cleanup_attempted"] and state["timer_cancelled"]
    receipt = json.loads((output / "server-receipt.json").read_text(encoding="utf8"))
    assert receipt["owned_database"] == owner.name
    assert receipt["final_owned_database"] == "NOT_CONFIRMED_REMOVED"


def test_owner_receipt_is_exclusive_and_never_overwrites_existing_custody(tmp_path):
    original = {"name": "synthetic-original", "oid": 1, "marker": "synthetic-original-marker"}
    path = tmp_path / "database-owner.json"
    path.write_text(json.dumps(original), encoding="utf8")
    with pytest.raises(FileExistsError):
        launcher.save_owner(tmp_path, SimpleNamespace(name="other", oid=2, marker="other"))
    assert json.loads(path.read_text(encoding="utf8")) == original


def test_disallowed_output_cannot_enter_database_context(tmp_path, monkeypatch):
    args, _, _, state, _ = setup_launcher(tmp_path, monkeypatch)
    args[args.index("--output") + 1] = str(tmp_path / "outside-allowed-root")
    with pytest.raises(ValueError, match="fresh_ignored_e3_output_required"):
        launcher.main(args)
    assert not state["entered"] and not (tmp_path / "outside-allowed-root").exists()


def test_literal_link_parent_is_rejected_before_resolve_hides_it(tmp_path, monkeypatch):
    args, output, _, state, _ = setup_launcher(tmp_path, monkeypatch)
    original_is_symlink = Path.is_symlink
    linked_parent = output.parent
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == linked_parent or original_is_symlink(path))
    with pytest.raises(ValueError, match="fresh_ignored_e3_output_required"):
        launcher.main(args)
    assert not state["entered"]
