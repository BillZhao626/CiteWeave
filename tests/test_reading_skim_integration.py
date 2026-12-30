"""Structural reading observes the original turn without writing a new turn."""

from uuid import uuid4

from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave.settings import settings


def test_skim_obeys_single_turn_version_and_workspace(workspace, monkeypatch):
    ws, kb, url, first, second = workspace
    cfg = settings()
    for f in ("research", "topic_evolution", "source_checks", "source_capture", "section_browse"):
        monkeypatch.setattr(cfg, f"reading_{f}_enabled", True)
    monkeypatch.setattr(cfg, "reading_skim_enabled", False)
    with client(ws) as c:
        one = submit(c, url, dict(question="我还要查哪些条件？", version_ids=[first])).json()
        multi = submit(c, url, dict(question="这两份的区别在哪里？", version_ids=[first, second])).json()
        n = read_count(ws)
        item = url + "/" + one["reading"]["id"]
        path = item + "/research/skim"
        req = dict(version_id=first)

        def available():
            return "reading_skim" in c.get("/v1/runtime-capabilities").json()

        assert not available()
        assert c.get(path, params=req).status_code == 409
        monkeypatch.setattr(cfg, "reading_skim_enabled", True)
        assert available()
        with client(uuid4()) as foreign:
            assert foreign.get(path, params=req).status_code in (403, 404)
        assert c.get(path, params=dict(version_id=second)).status_code == 409
        assert c.get(url + "/" + multi["reading"]["id"] + "/research/skim", params=req).status_code == 409
        result = c.get(path, params=req)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert result.json()["reading_id"] == one["reading"]["id"]
        assert result.json()["version"]["version_id"] == first
        assert "excerpts" not in result.json()
        for f in ("source_checks", "source_capture", "section_browse"):
            monkeypatch.setattr(cfg, f"reading_{f}_enabled", False)
            assert not available()
            assert c.get(path, params=req).status_code == 409
            monkeypatch.setattr(cfg, f"reading_{f}_enabled", True)
        assert read_count(ws) == n
        assert c.get(item).json() == one
