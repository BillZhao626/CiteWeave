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


def test_read_browse_older_excerpt_uses_its_own_heading_and_revision(workspace, monkeypatch):
    from test_office_parsing import archive, docx_parts

    from citeweave import catalog
    from citeweave.ingestion import run_ingestion

    ws, kb, url, _, _ = workspace
    cfg = settings()
    for flag in (
        "reading_research_enabled",
        "reading_topic_evolution_enabled",
        "reading_source_checks_enabled",
        "reading_source_capture_enabled",
        "reading_section_browse_enabled",
    ):
        monkeypatch.setattr(cfg, flag, True)

    def head():
        return '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Output</w:t></w:r></w:p>'

    def body(t):
        return f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"

    xml = head() + body("Low load") + head() + "".join(body(f"Register {i} active") for i in range(10))
    entry = catalog.upload(
        ws, kb, archive(docx_parts(xml)), "board.docx", "original", str(uuid4()), None, "docx-structure-v2"
    )
    run_ingestion(str(entry.job.id))
    version = str(entry.version.id)
    with client(ws) as c:
        turn = submit(c, url, {"question": "Output 的前提有哪些？", "version_ids": [version]}).json()[
            "reading"
        ]["id"]
        opened = c.get(f"{url}/{turn}/research/sections", params=dict(version_id=version, opened=1))
        assert opened.status_code == 200
        excerpt = opened.json()["excerpts"][-1]
        m = excerpt["material"]
        ref = m["originals"][-1]["ref"]
        assert ref["section"] == "Output" and ref["ordinal"] > 8
        change = dict(
            kind="excerpt",
            title="Output",
            kb_id=str(kb),
            reading_id=turn,
            span=excerpt["span"],
            slots=[m["groups"][0]["key"]],
            evidence_digest=m["evidence_digest"],
            focus_label=ref["label"],
        )
        key = str(uuid4())
        link = "/v1/research-topics/" + key
        request = dict(operation_id=key, change=change)
        t = c.put(link, json=request)
        assert t.status_code == 200 and c.put(link, json=request).json() == t.json()
        pin = t.json()["entries"][0]
        path = f"{link}/sources/{pin['id']}/{ref['label']}"
        args = dict(revision_id=t.json()["revision_id"])
        page = c.get(path, params=args)
        assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
        result = page.json()
        h = result["source_heading"]
        assert h["text"] == "Output" and h["ref"]["ordinal"] == 2
        assert h["ref"]["version_id"] == version and result["reference"] == ref
        assert not any(b["heading"] for b in result["blocks"])
        around = c.get(path, params={**args, "center": 2}).json()
        assert around["source_heading"] == h and around["reference"] == ref
        assert any(b["ordinal"] == 2 and b["heading"] and not b["selected"] for b in around["blocks"])
        assert c.get(path, params={"revision_id": str(uuid4())}).status_code == 409
        # A nearby title is navigation, not an independent pin.
        assert c.get(f"{link}/sources/{pin['id']}/{h['ref']['label']}", params=args).status_code == 404
        monkeypatch.setattr(cfg, "reading_section_browse_enabled", False)
        before = c.get(path, params=args).json()
        assert "source_heading" not in before and before["reference"] == ref
        assert c.get(link).json() == t.json()
    with client(uuid4()) as outsider:
        assert outsider.get(path, params=args).status_code == 404
