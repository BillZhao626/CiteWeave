"""Ordinary product endpoints, isolated PG and two kinds of immutable originals."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier
from uuid import uuid4

from test_pdf_area_integration import _pages
from test_reading_integration import client, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave.document_profiles import PAGE_REVIEW
from citeweave.ingestion import run_ingestion
from citeweave.settings import settings


def op():
    return str(uuid4())


def test_join_never_merges_evidence_or_replays_a_later_withdrawal(workspace, monkeypatch):
    ws, kb, readings, text_id, _ = workspace
    cfg = settings()
    for name in ("reading_research_enabled", "reading_pdf_areas_enabled"):
        monkeypatch.setattr(cfg, name, True)
    opts = "reading_figure_notes_enabled"
    monkeypatch.setattr(cfg, opts, False)
    listed = "/v1/research-topics"
    p, q = op(), op()
    left, right = [listed + "/" + key for key in (p, q)]
    url = "/v1/research-pairs/" + p

    with client(ws) as c:

        def post(body, **params):
            r = c.post(
                f"/v1/knowledge-bases/{kb}/documents",
                params=dict(
                    license="local-review-only", filename="load.pdf", ingestion_profile=PAGE_REVIEW, **params
                ),
                content=body,
                headers={"content-type": "application/pdf", "Idempotency-Key": op()},
            )
            assert r.status_code == 202
            return r.json()

        def pin(turn, key, **kwargs):
            path = readings + "/" + turn + "/research"
            m = c.post(path + "/pdf-areas", json=kwargs["area"]) if kwargs else c.get(path)
            info = m.json()
            return dict(
                operation_id=key,
                change=dict(
                    title="Marked study",
                    slots=[info["groups"][0]["key"]],
                    kb_id=str(kb),
                    kind="pdf_area" if kwargs else "pin",
                    reading_id=turn,
                    **kwargs,
                    evidence_digest=info["evidence_digest"],
                ),
            )

        text_reading = submit(c, readings, dict(question="哪些已经明确？", version_ids=[text_id])).json()[
            "reading"
        ]
        assert c.put(left, json=pin(text_reading["id"], p)).status_code == 200
        body = _pages(17)
        item = post(body)
        run_ingestion(item["job"]["id"])
        src = item["version"]["id"]
        pdf_turn = submit(c, readings, dict(question="响应时间是多少？", version_ids=[src])).json()[
            "reading"
        ]["id"]
        mark = dict(
            page=2,
            version_id=src,
            source_sha256=sha256(body).hexdigest(),
            left=420,
            top=1500,
            right=8500,
            bottom=3200,
        )
        assert c.put(right, json=pin(pdf_turn, q, area=mark)).status_code == 200
        assert c.get(url).status_code == 409
        pure = c.get(left).json()
        assert "figure_notes" not in pure
        monkeypatch.setattr(cfg, opts, True)
        assert c.get(url).json()["status"] == "empty"
        assert c.get("/v1/research-pairs/" + q).status_code == 409
        original = c.get(left).json(), c.get(right).json()
        change = dict(
            kind="pair",
            figure_topic_id=q,
            figure_revision_id=q,
            selections=[q],
            note="Not the same measurement.",
            checked=True,
        )
        cmd = dict(operation_id=op(), expected=None, text_revision_id=p, change=change)
        for bad, code in [
            (dict(figure_revision_id=p), 409),
            (dict(figure_topic_id=p, figure_revision_id=p), 409),
            (dict(selections=[op()]), 409),
            (dict(selections=[q, q]), 422),
            (dict(note="   "), 422),
            (dict(checked=1), 422),
            (dict(figure_topic_id=op()), 404),
            (dict(page=1), 422),
        ]:
            assert c.put(url, json={**cmd, "change": {**change, **bad}}).status_code == code
        assert c.get(url).json()["revision_id"] is None
        saved = c.put(url, json=cmd)
        value = saved.json()
        assert saved.headers["cache-control"] == "no-store"
        assert value["checked"] and value["note"] == change["note"]
        assert value["text"] == original[0] and value["figures"] == original[1]
        assert c.put(url, json=cmd).json() == value == c.get(url).json()
        assert (c.get(left).json(), c.get(right).json()) == original
        assert c.get(readings + "/" + text_reading["id"]).json()["reading"] == text_reading
        headers = c.get(listed).json()
        assert any(t["topic_id"] == p and t["figure_notes"] == "open" for t in headers)
        assert change["note"] not in str(headers)
        with client(uuid4()) as foreign:
            assert foreign.get(url).status_code in (403, 404)
            assert foreign.put(url, json=cmd).status_code in (403, 404, 409)
            assert change["note"] not in foreign.get(url).text
        assert c.put(url, json={**cmd, "change": {**change, "checked": False}}).status_code == 409
        monkeypatch.setattr(cfg, opts, False)
        assert c.get(left).json() == pure and c.get(url).status_code == 409
        assert c.put(url, json=cmd).status_code == 409
        monkeypatch.setattr(cfg, opts, True)
        # Two real connections try to correct the same prior revision.
        barrier = Barrier(2)

        def correct(args):
            i, writer = args
            b = {
                **cmd,
                "operation_id": op(),
                "expected": value["revision_id"],
                "change": {**change, "note": "Review " + str(i)},
            }
            barrier.wait(timeout=10)
            return writer.put(url, json=b)

        with client(ws) as other, ThreadPoolExecutor(max_workers=2) as pool:
            out = list(pool.map(correct, enumerate((c, other))))
        assert sorted(a.status_code for a in out) == [200, 409]
        winner = next(a.json() for a in out if a.status_code == 200)
        assert c.put(url, json=cmd).json() == winner
        m = op()
        page2 = pin(pdf_turn, m, area={**mark, "page": 1})
        page2["change"].pop("title")
        page2["expected"] = q
        assert c.put(right, json=page2).status_code == 200
        # A new, unselected area doesn't supplant the reader's original selection.
        assert c.get(url).json()["checked"]
        revised = {**cmd, "operation_id": op(), "expected": winner["revision_id"]}
        assert c.put(url, json=revised).status_code == 409
        newer = post(_pages(22), document_id=item["version"]["document_id"])
        assert c.get(url).json()["checked"]
        run_ingestion(newer["job"]["id"])
        v = c.get(url).json()
        assert not v["checked"] and v["status"] == "recheck"
        assert v["figures"]["entries"][0]["material"]["groups"][0]["area"] == mark
        assert c.put(url, json={**revised, "change": {**change, "figure_revision_id": m}}).status_code == 409
        removal = dict(operation_id=op(), expected=m, change=dict(kind="remove", pin_id=q))
        assert c.put(right, json=removal).status_code == 200
        hidden = c.get(url).json()
        assert hidden["status"] == "unavailable" and not hidden["checked"]
        assert not hidden["note"] and not hidden["figures"] and not hidden["selections"]
        cleared = c.put(url, json={**revised, "change": {"kind": "unpair"}}).json()
        assert cleared["status"] == "empty"
        assert c.put(url, json=cmd).json() == cleared
        assert c.get(left).json() == original[0]
