"""Original measurements. The same source is re-bound on every read."""

from uuid import uuid4

from test_office_parsing import archive, docx_parts
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave import catalog
from citeweave.ingestion import run_ingestion
from citeweave.settings import settings


def test_origin_and_new_indicator_reopen_after_comparison_context_is_disabled(workspace, monkeypatch):
    ws, kb, url, _, other = workspace
    cfg = settings()
    for flag in ("linked_followups", "section_guides", "question_guides", "same_file", "comparison_context"):
        monkeypatch.setattr(cfg, f"reading_{flag}_enabled", True)
    texts = (
        "Rig A. The travel time (TT) and settling time (ST) were measured. At first TT = 21 ms and ST = 68 ms. Finally TT = 36 ms and ST = 57 ms.",
        "Settling time (ST) starts after the stop command. Limits apply when cold.",
        "The reference oscillator operates at 15 MHz.",
    )
    body = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in texts)))
    entry = catalog.upload(ws, kb, body, "timing.docx", "original", "travel", None, "docx-structure-v2")
    run_ingestion(str(entry.job.id))
    version = str(entry.version.id)
    ask = {"question": "21 ms 和 36 ms 分别指什么？", "version_ids": [version]}
    with client(ws) as c:
        count = read_count(ws)
        r = submit(c, url, ask, "travel").json()["reading"]
        assert r["guide_revision"] == "within-document-v1"
        next_ask = dict(ask, question="那原来是怎样测量的？", thread_id=r["thread_id"], expected_head=r["id"])
        reply = submit(c, url, next_ask, "details").json()
        follow = reply["reading"]
        assert follow["guide_revision"] == "comparison-context-v1"
        assert follow["focus"]["terms"] == ["21ms", "36ms"]
        assert follow["focus"]["turn_id"] == r["id"]
        assert [x["text"] for x in reply["excerpts"]] == list(texts[:2])
        assert all(x["version_id"] == version for x in follow["references"])
        assert submit(c, url, next_ask, "other-key").status_code == 409
        assert submit(c, url, dict(next_ask, version_ids=[other]), "details").status_code == 409
        assert read_count(ws) == count + 2
        item = url + "/" + follow["id"]
        link = item + "/references/" + follow["references"][-1]["label"]
        end = dict(next_ask, question="刚才我说错了，要看另一台设备。", expected_head=follow["id"])
        pause = submit(c, url, end, "different").json()
        assert pause["reading"]["focus"]["purpose"] == "clarify"
        assert not pause["excerpts"]
        check = dict(ask, question="这里的 15 MHz 是什么意思？")
        direct = submit(c, url, check, "frequency").json()
        caption = direct["reading"]["documents"][0]["points"][0]["summary"]
        assert caption == direct["reading"]["references"][0]["location"] + " · 15 MHz"
        assert direct["excerpts"][0]["text"] == texts[2]
        monkeypatch.setattr(cfg, "reading_comparison_context_enabled", False)
        monkeypatch.setattr(cfg, "reading_same_file_enabled", False)
        assert c.get(item).json() == reply
        assert submit(c, url, next_ask, "details").json() == reply
        assert c.get(link).json()["reference"] == follow["references"][-1]
        assert c.get(url + "/" + pause["reading"]["id"]).json() == pause
        with client(uuid4()) as foreign:
            assert foreign.get(item).status_code in (403, 404)
            assert foreign.get(link).status_code in (403, 404)
        assert c.get(url + "/" + direct["reading"]["id"]).json() == direct
        assert submit(c, url, check, "frequency").json() == direct
        assert read_count(ws) == count + 4
