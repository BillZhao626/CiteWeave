"""An optional directory cannot broaden reading scope, mutate answers or mint excerpts."""

from uuid import uuid4

from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave.settings import settings


def test_read_browse_open_collect_and_reopen(workspace, monkeypatch):
    ws, kb, url, first, second = workspace
    cfg = settings()
    for flag in (
        "reading_research_enabled",
        "reading_topic_evolution_enabled",
        "reading_source_checks_enabled",
        "reading_source_capture_enabled",
    ):
        monkeypatch.setattr(cfg, flag, True)
    monkeypatch.setattr(cfg, "reading_section_browse_enabled", False)
    with client(ws) as c:
        orig = submit(c, url, dict(question="看完以后能直接这么判断吗？", version_ids=[first])).json()
        pair = submit(c, url, dict(question="这两份的区别在哪里？", version_ids=[first, second])).json()
        total = read_count(ws)
        turn = orig["reading"]["id"]
        item = f"{url}/{turn}"
        root = item + "/research/sections"
        version = dict(version_id=first)

        def available():
            return "reading_section_browse" in c.get("/v1/runtime-capabilities").json()

        assert not available() and c.get(root, params=version).status_code == 409
        monkeypatch.setattr(cfg, "reading_section_browse_enabled", True)
        assert available()
        with client(uuid4()) as foreign:
            assert foreign.get(root, params=version).status_code in (403, 404)
        assert c.get(root, params=dict(version_id=second)).status_code == 409
        assert (
            c.get(url + "/" + pair["reading"]["id"] + "/research/sections", params=version).status_code == 409
        )
        assert c.get(root, params={**version, "opened": -1}).status_code == 422
        assert c.get(root, params={**version, "opened": 512}).status_code == 404
        directory = c.get(root, params=version)
        assert directory.headers["cache-control"] == "no-store"
        assert directory.json()["excerpts"] == [] and directory.json()["total"] == 1
        active = c.get(root, params={**version, "opened": 0})
        assert active.status_code == 200 and active.headers["cache-control"] == "no-store"
        piece = active.json()["excerpts"][0]
        m = piece["material"]
        row = next(o for o in m["originals"] if "optional" in o["text"])
        ask = dict(
            kind="excerpt",
            title="Transferability",
            kb_id=str(kb),
            reading_id=turn,
            span=piece["span"],
            slots=[m["groups"][0]["key"]],
            evidence_digest=m["evidence_digest"],
            focus_label=row["ref"]["label"],
        )
        key = str(uuid4())
        link = "/v1/research-topics/" + key
        assert (
            c.put(link, json=dict(operation_id=key, change={**ask, "evidence_digest": "a" * 64})).status_code
            == 409
        )
        assert c.get(link).status_code == 404
        op = dict(operation_id=key, change=ask)
        saved = c.put(link, json=op)
        assert saved.status_code == 200 and saved.json()["entries"][0]["material"] == m
        assert c.put(link, json=op).json() == saved.json()
        assert c.get(item).json() == orig and read_count(ws) == total
    with client(ws) as other:
        assert other.get(link).json() == saved.json()
        monkeypatch.setattr(cfg, "reading_source_capture_enabled", False)
        assert other.get(root, params=version).status_code == 409
        assert "reading_section_browse" not in other.get("/v1/runtime-capabilities").json()
        assert other.get(link).json()["entries"][0]["material"] == m
