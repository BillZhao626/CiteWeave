"""Real upload, immutable version and browser API contract. No language model."""

from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import select
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave.db import transaction
from citeweave.domain import ResearchFocusRow
from citeweave.settings import settings


def test_capture_keeps_the_selected_clause_when_the_old_question_favors_a_neighbor(workspace, monkeypatch):
    ws, kb, url, first, second = workspace
    cfg = settings()
    for flag in (
        "reading_research_enabled",
        "reading_topic_evolution_enabled",
        "reading_source_checks_enabled",
    ):
        monkeypatch.setattr(cfg, flag, True)
    monkeypatch.setattr(cfg, "reading_source_capture_enabled", False)
    question = dict(question="哪些已经明确，哪些还在讨论？", version_ids=[first, second])
    topic = str(uuid4())
    with client(ws) as c:
        turn = submit(c, url, question).json()["reading"]["id"]
        total = read_count(ws)
        plain = c.get(f"{url}/{turn}/research").json()
        selected = next(g for g in plain["groups"] if g["source"]["version_id"] == first)
        path = "/v1/research-topics/" + topic
        choice = dict(
            kb_id=str(kb),
            reading_id=turn,
            kind="pin",
            title="Service limits",
            slots=[selected["key"]],
            evidence_digest=plain["evidence_digest"],
        )
        old = c.put(path, json=dict(operation_id=topic, change=choice))
        assert old.status_code == 200
        anchor = path + f"/sources/{topic}/" + selected["labels"][0]
        page = anchor + "?revision_id=" + topic
        preview = anchor + "/excerpt"
        first_window = c.get(page).json()
        assert "capture_starts" not in first_window
        condition = next(b for b in first_window["blocks"] if "optional" in b["text"])
        args = dict(
            revision_id=topic,
            version_id=first,
            ordinal=condition["ordinal"],
            text_sha256=sha256(condition["text"].encode()).hexdigest(),
        )
        assert c.post(preview, json=args).status_code == 409
        monkeypatch.setattr(cfg, "reading_source_capture_enabled", True)
        assert args["ordinal"] in c.get(page).json()["capture_starts"]
        with client(uuid4()) as foreign:
            assert foreign.post(preview, json=args).status_code in (403, 404)
        for wrong in (dict(version_id=second), dict(text_sha256="0" * 64), dict(ordinal=500)):
            assert c.post(preview, json={**args, **wrong}).status_code == 409
        assert c.post(preview, json={**args, "text": "override"}).status_code == 422
        result = c.post(preview, json=args)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert c.get(path).json() == old.json()
        data = result.json()
        m = data["material"]
        label = next(o["ref"]["label"] for o in m["originals"] if o["text"] == condition["text"])
        add = dict(
            kb_id=str(kb),
            reading_id=turn,
            slots=[m["groups"][0]["key"]],
            kind="excerpt",
            span=data["span"],
            evidence_digest=m["evidence_digest"],
            focus_label=label,
        )
        op = str(uuid4())
        body = dict(operation_id=op, expected=topic, change=add)
        assert c.put(path, json={**body, "change": {**add, "focus_label": "X100"}}).status_code == 409
        assert c.get(path).json() == old.json()
        accepted = c.put(path, json=body)
        assert accepted.status_code == 200
        saved = accepted.json()
        assert saved["entries"][-1]["focus_label"] == label
        assert saved["entries"][-1]["material"] == m
        assert saved["marker"] == old.json()["marker"]
        assert "findings" not in saved
        assert c.get(path).json() == c.put(path, json=body).json() == saved
        assert c.post(preview, json=args).status_code == 409
        assert c.put(path, json={**body, "change": {**add, "focus_label": None}}).status_code == 409
        with transaction() as db:
            assert (
                db.scalar(select(ResearchFocusRow.label).where(ResearchFocusRow.revision_id == UUID(op)))
                == label
            )
        source = path + f"/sources/{op}/{label}?revision_id={op}"
        assert [b["text"] for b in c.get(source).json()["blocks"] if b["selected"]] == [condition["text"]]
        monkeypatch.setattr(cfg, "reading_source_capture_enabled", False)
        legacy = c.get(path).json()
        assert "focus_label" not in legacy["entries"][-1]
        assert legacy["entries"][-1]["material"] == m
        assert "capture_starts" not in c.get(source).json()
        assert read_count(ws) == total
