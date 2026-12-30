"""Same-edition follow-ups over an original electronics document, with real database receipts."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_office_parsing import archive, docx_parts
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave import catalog
from citeweave.briefing import decision_scope
from citeweave.ingestion import run_ingestion
from citeweave.settings import settings


@pytest.fixture(scope="module")
def board(workspace):
    ws, kb, _, _, _ = workspace
    paragraphs = [
        "Board review",
        "Agreement:",
        "At 40 MHz, oscillator VCO is supported.",
        "Note: The start-up delay needs to be confirmed by the lab.",
        "Conclusion:",
        "There is no consensus on the heat sink for the VCO at 40 MHz.",
        "Agreement:",
        "At 60 MHz, oscillator VCO is supported.",
        "Note: The ground plane remains open.",
        "Agreement:",
        "At 40 MHz, the receiver DSP is supported.",
        "Note: FFS: host timing.",
    ]
    content = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in paragraphs)))
    item = catalog.upload(ws, kb, content, "board.docx", "original", "board", None, "docx-structure-v2")
    run_ingestion(str(item.job.id))
    return {"question": "VCO 在 40 MHz 的情况如何？", "version_ids": [str(item.version.id)]}


@pytest.fixture
def enabled(monkeypatch):
    cfg = settings()
    for flag in (
        "reading_condition_passages_enabled",
        "reading_linked_followups_enabled",
        "reading_explicit_replies_enabled",
        "reading_decision_scope_enabled",
    ):
        monkeypatch.setattr(cfg, flag, True)
    return cfg


def ask_after(turn, question="现在还有哪些没定下来？"):
    return dict(
        question=question,
        version_ids=turn["request"]["version_ids"],
        thread_id=turn["thread_id"],
        expected_head=turn["id"],
    )


def test_condition_followup_uses_whole_groups_in_one_atomic_receipt(workspace, board, enabled, monkeypatch):
    ws, _, url, _, _ = workspace
    with client(ws) as c:
        start = submit(c, url, board).json()
        root = start["reading"]
        ask = ask_after(root)
        before = read_count(ws)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: submit(c, url, ask, "pending-once"), range(2)))
        assert [r.status_code for r in results] == [200, 200]
        out = results[0].json()
        assert out == results[1].json() and read_count(ws) == before + 1
        assert submit(c, url, ask).status_code == 409
        assert submit(c, url, {**ask, "question": "哪些已确定？"}, "pending-once").status_code == 409
        child = out["reading"]
        trace = child["condition_passages"]
        assert trace["method"] == "pending-context-v1"
        assert trace["review"]["parent"] == root["id"]
        assert trace["groups"] == root["condition_passages"]["groups"]
        assert start["condition_lines"] == out["condition_lines"]
        assert all(
            s not in e["text"] for e in out["condition_lines"] for s in ("60 MHz", "DSP", "host timing")
        )
        tags = trace["review"]["signals"]
        assert {s["kind"] for s in tags} == {"confirmation", "support", "consensus-gap"}
        item = url + "/" + child["id"]
        cite = item + "/references/" + next(s["label"] for s in tags if s["kind"] == "confirmation")
        monkeypatch.setattr(enabled, "reading_decision_scope_enabled", False)
        monkeypatch.setattr(enabled, "reading_condition_passages_enabled", False)
        assert c.get(item).json() == out
        assert c.get(url + "/" + root["id"]).json() == start
        assert submit(c, url, ask, "pending-once").json() == out
        assert c.get(cite).json()["reference"]["version_id"] == board["version_ids"][0]
        with monkeypatch.context() as fault:
            fault.setattr(decision_scope, "signals", lambda *_: ())
            assert c.get(item).status_code == 409
            assert c.get(cite).status_code == 409
        assert c.get(item).json() == out
    with client(uuid4()) as other:
        assert other.get(item).status_code in (403, 404)
        assert other.get(cite).status_code in (403, 404)


def test_condition_followup_cannot_resurrect_a_cleared_scope(workspace, board, enabled):
    ws, _, url, other, _ = workspace
    with client(ws) as c:
        root = submit(c, url, board).json()["reading"]
        switch = submit(c, url, ask_after(root, "改看 DSP")).json()["reading"]
        assert not switch.get("condition_passages")
        back = submit(c, url, {**ask_after(switch), "reply_to": root["id"]}).json()["reading"]
        assert back["condition_passages"]["review"]["parent"] == root["id"]
        drop = submit(c, url, ask_after(back, "取消主题限定，概括全文")).json()["reading"]
        assert drop["focus"]["origin"] == "cleared"
        assert submit(c, url, {**ask_after(drop), "reply_to": root["id"]}).status_code == 409
        assert not submit(c, url, ask_after(drop)).json()["reading"].get("condition_passages")
        another = submit(c, url, board).json()["reading"]
        for body in (
            ask_after(another, "改看 60 MHz，有哪些未决问题？"),
            {**ask_after(another), "version_ids": [other]},
        ):
            if body["version_ids"] == [other]:
                fresh = submit(c, url, board).json()["reading"]
                body.update(thread_id=fresh["thread_id"], expected_head=fresh["id"])
            assert not submit(c, url, body).json()["reading"].get("condition_passages")


def test_condition_followup_rollback_does_not_block_a_safe_retry(workspace, board, enabled, monkeypatch):
    ws, _, url, _, _ = workspace
    with client(ws) as c:
        root = submit(c, url, board).json()["reading"]
        request = ask_after(root)
        before = read_count(ws)
        with monkeypatch.context() as fault:
            build = decision_scope.build

            def broken(*args):
                val = build(*args)
                proof = val.condition_passages.model_copy(update={"view_sha256": "f" * 64})
                return val.model_copy(update={"condition_passages": proof})

            fault.setattr(decision_scope, "build", broken)
            assert submit(c, url, request, "review-rollback").status_code == 409
        assert read_count(ws) == before
        monkeypatch.setattr(enabled, "reading_decision_scope_enabled", False)
        response = submit(c, url, request, "review-rollback")
        assert response.status_code == 200 and not response.json()["reading"].get("condition_passages")
        assert read_count(ws) == before + 1
