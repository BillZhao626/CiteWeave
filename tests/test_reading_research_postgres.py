"""Real owned PostgreSQL. Synthetic, controlled source and version metadata only.

No ingestion, Qdrant or generation is simulated as an end-to-end result.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from fastapi import HTTPException
from sqlalchemy import func, select
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_reading_migration import config
from test_reading_research import example

from citeweave.briefing import research_api as api
from citeweave.briefing.research_contract import MarkProgress, UpdateTopic
from citeweave.briefing.sources import ProjectionCache
from citeweave.db import transaction
from citeweave.domain import DocumentRow, VersionRow
from citeweave.evaluation.foundation.database_safety import owned_database


def test_version_hint_tracks_only_the_same_document_and_never_changes_old_id():
    with owned_database():
        command.upgrade(config(), "head")
        ws, s = metadata()
        other, elsewhere = metadata()
        (old,) = s.version_ids
        nxt = uuid4()
        with transaction() as db:
            source = db.get(VersionRow, old)
            doc = db.get(DocumentRow, source.document_id)
            fresh = VersionRow(
                id=nxt,
                document_id=doc.id,
                kb_id=s.kb_id,
                sequence=2,
                filename="new.pdf",
                license="original",
                source_sha256="5" * 64,
                blob_key="4" * 64,
                status="PENDING",
                key=str(nxt),
                fingerprint="6" * 64,
                profile={},
            )
            db.add(fresh)
            db.flush()
            doc.active_version_id = nxt
            db.flush()
            assert not api._updates(db, ws, s.kb_id, {old}, set())
            fresh.status = "READY"
            doc.active_version_id = old
            db.flush()
            assert not api._updates(db, ws, s.kb_id, {old}, set())
            doc.active_version_id = nxt
            db.flush()
            (alert,) = api._updates(db, ws, s.kb_id, {old}, set())
            assert (alert.version_id, alert.sequence, alert.latest_sequence) == (old, 1, 2)
            assert alert.selected_version_id is None
            assert api._updates(db, ws, s.kb_id, {old}, {nxt})[0].selected_version_id == nxt
            assert not api._updates(db, ws, s.kb_id, {nxt}, set())
            assert not api._updates(db, other, elsewhere.kb_id, {old}, set())
            with pytest.raises(HTTPException) as err:
                api._updates(db, other, s.kb_id, {old}, set())
            assert err.value.status_code == 404
            doc.active_version_id = elsewhere.version_ids[0]
            db.flush()
            assert not api._updates(db, ws, s.kb_id, {old}, set())
            assert db.get(VersionRow, old).status == "READY"


def test_marks_are_scoped_atomic_and_idempotent_across_lost_replies(monkeypatch):
    with owned_database():
        cfg = config()
        command.upgrade(cfg, "head")
        ws, s = metadata()
        snap, view = example()
        entry = view.entries[0].material.model_copy(update={"kb_id": s.kb_id})
        cache = ProjectionCache()

        def load(db, who, kb, turn, unused, pin=None):
            api.authorized_kb(db, kb, who)
            assert (kb, turn) == (entry.kb_id, entry.reading_id)
            return snap.pins[0].reading_hash, entry

        monkeypatch.setattr(api, "_load", load)
        monkeypatch.setattr(api, "_briefs", lambda: True)
        key = view.topic_id
        initial = UpdateTopic.model_validate(
            dict(
                operation_id=key,
                change=dict(
                    kind="pin",
                    title="Fixture",
                    kb_id=s.kb_id,
                    reading_id=entry.reading_id,
                    slots=["sheet"],
                    evidence_digest=entry.evidence_digest,
                ),
            )
        )
        with transaction() as db:
            prior = api.apply(db, ws, key, initial, cache)
            assert not prior.brief.marked_at

        def mark(rev, tenant=ws):
            with transaction() as db:
                return api.mark_progress(db, tenant, key, MarkProgress(revision_id=rev), cache)

        with pytest.raises(HTTPException) as error:
            mark(key, uuid4())
        assert error.value.status_code == 404
        with monkeypatch.context() as patch:

            def denied(*args, **kwargs):
                raise HTTPException(404)

            patch.setattr(api, "_load", denied)
            with pytest.raises(HTTPException):
                mark(key)
        with transaction() as db:
            assert db.scalar(select(func.count()).select_from(api.Progress)) == 0
        barrier = Barrier(2)

        def arrive(rev):
            barrier.wait(timeout=6)
            return mark(rev)

        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.map(arrive, [key, key])
        assert one == two and one.brief.marked_here
        assert one.model_copy(update={"brief": prior.brief}) == prior
        with transaction() as db:
            assert db.scalar(select(func.count()).select_from(api.Progress)) == 1
            assert db.scalar(select(func.count()).select_from(api.Revision)) == 1
            changed = api.apply(
                db,
                ws,
                key,
                UpdateTopic.model_validate(
                    dict(
                        operation_id=uuid4(),
                        expected=key,
                        change=dict(kind="bookmark", pin_id=key, label="T5"),
                    )
                ),
                cache,
            )
            assert not changed.brief.marked_here and changed.brief.marked_at == one.brief.marked_at
        with pytest.raises(HTTPException) as error:
            mark(key)
        assert error.value.detail == api.STALE
        latest = mark(changed.revision_id)
        assert latest.brief.marked_here
        assert mark(changed.revision_id) == latest
        with pytest.raises(RuntimeError, match="research_progress_present"):
            command.downgrade(cfg, "0028")
        with transaction() as db:
            assert db.scalar(select(func.count()).select_from(api.Progress)) == 2
            assert db.scalar(select(func.count()).select_from(api.Revision)) == 2


def test_serial_writes_and_replay_return_latest_revision_without_resurrecting_a_note(monkeypatch):
    with owned_database():
        cfg = config()
        command.upgrade(cfg, "head")
        ws, s = metadata()
        snap, view = example()
        m = view.entries[0].material.model_copy(update={"kb_id": s.kb_id})
        cache = ProjectionCache()

        def controlled_load(db, w, kb, turn, unused, pin=None):
            api.authorized_kb(db, kb, w)
            assert (kb, turn) == (m.kb_id, m.reading_id)
            return snap.pins[0].reading_hash, m

        monkeypatch.setattr(api, "_load", controlled_load)
        topic = view.topic_id

        def save(op, who=ws):
            with transaction() as db:
                return api.apply(db, who, topic, op, cache)

        init = UpdateTopic.model_validate(
            dict(
                operation_id=topic,
                change=dict(
                    kind="pin",
                    title="Test",
                    kb_id=s.kb_id,
                    reading_id=m.reading_id,
                    slots=["sheet"],
                    evidence_digest=m.evidence_digest,
                ),
            )
        )

        def race(*bodies):
            gate = Barrier(len(bodies))

            def act(req):
                gate.wait(timeout=6)
                try:
                    return save(req).revision_id
                except HTTPException as err:
                    return err.detail

            with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
                return list(pool.map(act, bodies))

        def mutate(old, **action):
            return UpdateTopic.model_validate(dict(operation_id=uuid4(), expected=old, change=action))

        assert race(init, init) == [topic, topic]
        notes = [mutate(topic, kind="note", text=t, checked=True) for t in ("First", "Second")]
        result = race(*notes)
        assert result.count(api.STALE) == 1
        winner = notes[1 - result.index(api.STALE)]
        assert save(winner).note.text == winner.change.text
        later = mutate(winner.operation_id, kind="clear_note")
        assert save(later).note is None
        retry = save(winner)
        assert retry.note is None and retry.revision_id == later.operation_id
        assert save(init) == retry
        with pytest.raises(HTTPException) as err:
            save(init, uuid4())
        assert err.value.detail == "research_operation_conflict"
        with pytest.raises(HTTPException):
            save(later.model_copy(update={"operation_id": topic}))
        with pytest.raises(HTTPException):
            save(mutate(later.operation_id, kind="bookmark", pin_id=topic, label="alien"))
        with transaction() as db:
            assert db.scalar(select(func.count()).select_from(api.Revision)) == 3
            assert api.state(api._head(db, ws, topic)).note is None
            with pytest.raises(HTTPException):
                api._head(db, uuid4(), topic)
        with pytest.raises(RuntimeError, match="research_history_present"):
            command.downgrade(cfg, "0027")
        assert save(init) == retry
        with transaction() as db:
            row = api._head(db, ws, topic)
            row.payload = {**row.payload, "title": "altered"}
        with pytest.raises(HTTPException) as err:
            save(init)
        assert err.value.detail == api.INVALID
