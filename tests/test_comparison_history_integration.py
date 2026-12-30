"""An archived comparison is bound to its original file and rule revision."""

from uuid import uuid4

from test_office_parsing import archive, docx_parts
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave import catalog
from citeweave.ingestion import run_ingestion
from citeweave.settings import settings


def test_comparison_preserves_scope_and_history_after_switching_off(workspace, monkeypatch):
    ws, kb, url, _, other = workspace
    cfg = settings()
    for flag in ("linked_followups", "section_guides", "question_guides"):
        monkeypatch.setattr(cfg, f"reading_{flag}_enabled", True)
    text = "The driver takes 12 ms to arm and 27 ms to close, with the pump idle."
    body = archive(docx_parts(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"))
    entry = catalog.upload(ws, kb, body, "driver.docx", "original", "timing", None, "docx-structure-v2")
    run_ingestion(str(entry.job.id))
    version = str(entry.version.id)
    ask = {"question": "12 ms 和 27 ms 分别指的是什么？", "version_ids": [version]}
    with client(ws) as c:
        before = read_count(ws)
        monkeypatch.setattr(cfg, "reading_same_file_enabled", False)
        old = submit(c, url, ask, "old-scope").json()
        assert not old["reading"]["references"]

        monkeypatch.setattr(cfg, "reading_same_file_enabled", True)
        assert submit(c, url, ask, "old-scope").json() == old
        answer = submit(c, url, ask, "compare-in-file").json()
        row = answer["reading"]
        assert row["guide_revision"] == "within-document-v1"
        assert [x["text"] for x in answer["excerpts"]] == [text]
        assert [x["version_id"] for x in row["references"]] == [version]

        monkeypatch.setattr(cfg, "reading_same_file_enabled", False)
        assert c.get(url + "/" + old["reading"]["id"]).json() == old
        assert submit(c, url, ask, "compare-in-file").json() == answer
        item = url + "/" + row["id"]
        assert c.get(item).json() == answer
        link = item + "/references/" + row["references"][0]["label"]
        assert c.get(link).json()["reference"] == row["references"][0]
        with client(uuid4()) as foreign:
            assert foreign.get(item).status_code in (403, 404)
            assert foreign.get(link).status_code in (403, 404)
        assert submit(c, url, dict(ask, version_ids=[other]), "compare-in-file").status_code == 409
        assert read_count(ws) == before + 2
