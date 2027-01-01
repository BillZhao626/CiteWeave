"""Two real sessions in an ephemeral PostgreSQL database. No documents or providers."""

from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.db import engine
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.settings import ROOT


def config():
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    return cfg


@pytest.mark.parametrize(
    "revision,prior,table",
    [
        ("0024", "0023", "cw1_reading_turns"),
        ("0025", "0024", "cw1_reading_notes"),
        ("0026", "0025", "cw1_reading_groups"),
        ("0027", "0026", "cw1_reading_answers"),
        ("0028", "0027", "cw1_research_revisions"),
        ("0029", "0028", "cw1_research_progress"),
        ("0030", "0029", "cw1_research_focus"),
        ("0031", "0030", "cw1_research_pairs"),
    ],
)
def test_saves_cannot_slip_between_the_empty_check_and_drop(revision, prior, table):
    cfg = config()
    with owned_database():
        command.upgrade(cfg, revision)
        observed = []

        # A new, independent writer tries the same lock as INSERT at the last possible moment.
        def at_drop(migrator, cursor, statement, *args):
            if statement.strip().lower() != f"drop table {table}":
                return
            with engine().connect() as writer:
                require_owned_database(writer)
                with pytest.raises(DBAPIError) as err:
                    writer.exec_driver_sql(f"LOCK TABLE {table} IN ROW EXCLUSIVE MODE NOWAIT")
                observed.append(err.value.orig.sqlstate)

        event.listen(engine(), "before_cursor_execute", at_drop)
        try:
            command.downgrade(cfg, prior)
        finally:
            event.remove(engine(), "before_cursor_execute", at_drop)
        assert observed == ["55P03"]
        with engine().connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == prior
            assert db.scalar(text("SELECT to_regclass(:table)"), dict(table=table)) is None
        command.upgrade(cfg, revision)


def test_busy_reader_or_old_snapshot_rejects_maintenance():
    cfg = config()
    with owned_database():
        command.upgrade(cfg, "0026")

        def bounded_wait(connection):
            connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")

        with engine().connect() as reader:
            require_owned_database(reader)
            assert reader.scalar(text("SELECT count(*) FROM cw1_reading_groups")) == 0
            event.listen(engine(), "begin", bounded_wait)
            try:
                with pytest.raises(DBAPIError) as err:
                    command.downgrade(cfg, "0025")
                assert err.value.orig.sqlstate == "55P03"
            finally:
                event.remove(engine(), "begin", bounded_wait)

        def stale(connection):
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

        event.listen(engine(), "begin", stale)
        try:
            with pytest.raises(RuntimeError, match="reading_downgrade_requires_read_committed"):
                command.downgrade(cfg, "0025")
        finally:
            event.remove(engine(), "begin", stale)
        with engine().connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0026"
            assert db.scalar(text("SELECT count(*) FROM cw1_reading_groups")) == 0


def test_existing_reading_survives_upgrade_and_cleared_group_blocks_downgrade():
    cfg = config()
    with owned_database():
        command.upgrade(cfg, "0025")
        ws, scope = metadata()
        turn, revision = uuid4(), uuid4()
        with engine().begin() as db:
            require_owned_database(db)
            db.execute(
                text("""INSERT INTO cw1_reading_turns
                    (id,thread_id,workspace_id,kb_id,key,fingerprint,payload,digest,created_at)
                    VALUES (:id,:id,:ws,:kb,'synthetic-turn',:sha,'{}',:sha,now())"""),
                dict(id=turn, ws=ws, kb=scope.kb_id, sha="0" * 64),
            )
            before = db.scalar(text("SELECT to_jsonb(t) FROM cw1_reading_turns t"))
        command.upgrade(cfg, "0026")
        command.upgrade(cfg, "0026")
        with engine().begin() as db:
            assert db.scalar(text("SELECT to_jsonb(t) FROM cw1_reading_turns t")) == before
            db.execute(
                text("""INSERT INTO cw1_reading_groups (thread_id,revision,payload,digest)
                        VALUES (:id,:revision,:body,:sha)"""),
                dict(id=turn, revision=revision, body='{"checks":[]}', sha="1" * 64),
            )
        with pytest.raises(RuntimeError, match="reading_groups_present_preserve_before_downgrade"):
            command.downgrade(cfg, "0025")
        with engine().connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0026"
            assert db.scalar(text("SELECT revision FROM cw1_reading_groups")) == revision
            assert db.scalar(text("SELECT to_jsonb(t) FROM cw1_reading_turns t")) == before


def test_saved_reader_pointer_blocks_destructive_downgrade():
    cfg = config()
    with owned_database():
        command.upgrade(cfg, "0030")
        key = uuid4()
        with engine().begin() as db:
            require_owned_database(db)
            db.execute(
                text("""INSERT INTO cw1_research_revisions
                (id,topic_id,workspace_id,fingerprint,payload,digest,created_at)
                VALUES (:id,:id,:ws,:sha,'{}',:sha,now())"""),
                dict(id=key, ws=uuid4(), sha="0" * 64),
            )
            db.execute(
                text("""INSERT INTO cw1_research_focus (revision_id,label,digest)
                VALUES (:id,'X2',:sha)"""),
                dict(id=key, sha="a" * 64),
            )
        with pytest.raises(RuntimeError, match="research_focus_present"):
            command.downgrade(cfg, "0029")
        with engine().connect() as db:
            require_owned_database(db)
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0030"
            assert (
                db.scalar(text("SELECT label FROM cw1_research_focus WHERE revision_id=:k"), dict(k=key))
                == "X2"
            )


def test_personal_decision_blocks_downgrade_even_after_the_source_ledger_is_complete():
    cfg = config()
    with owned_database():
        command.upgrade(cfg, "0031")
        key = uuid4()
        pair = uuid4()
        ws = uuid4()
        with engine().begin() as db:
            require_owned_database(db)
            db.execute(
                text("""INSERT INTO cw1_research_revisions
                (id,topic_id,workspace_id,fingerprint,payload,digest,created_at)
                VALUES (:id,:id,:ws,:sha,'{}',:sha,now())"""),
                dict(id=key, ws=ws, sha="0" * 64),
            )
            db.execute(
                text("""INSERT INTO cw1_research_pairs
                (id,topic_id,workspace_id,text_revision_id,payload,digest,created_at)
                VALUES (:pair,:id,:ws,:id,'{}',:sha,now())"""),
                dict(pair=pair, id=key, ws=ws, sha="a" * 64),
            )
        with pytest.raises(RuntimeError, match="research_pairs_present"):
            command.downgrade(cfg, "0030")
        with engine().connect() as db:
            require_owned_database(db)
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0031"
            assert db.scalar(text("SELECT id FROM cw1_research_pairs")) == pair


def test_page_labels_do_not_rewrite_history_and_cannot_be_discarded():
    cfg = config()
    with owned_database():
        command.upgrade(cfg, "0031")
        key = uuid4()
        query = text("SELECT payload,digest FROM cw1_research_revisions WHERE id=:key")
        with engine().begin() as db:
            require_owned_database(db)
            db.execute(
                text("""INSERT INTO cw1_research_revisions
                (id,topic_id,workspace_id,fingerprint,payload,digest,created_at)
                VALUES (:id,:id,:ws,:sha,'{}',:sha,now())"""),
                dict(id=key, ws=uuid4(), sha="2" * 64),
            )
            old = db.execute(query, dict(key=key)).one()
        command.upgrade(cfg, "0032")
        command.downgrade(cfg, "0031")
        command.upgrade(cfg, "0032")
        with engine().begin() as db:
            require_owned_database(db)
            assert db.execute(query, dict(key=key)).one() == old
            assert db.scalar(text("SELECT page_navigation FROM cw1_research_revisions")) is None
            db.execute(
                text("""INSERT INTO cw1_research_revisions
                (id,topic_id,workspace_id,fingerprint,payload,digest,created_at,page_navigation)
                VALUES (:id,:id,:ws,:sha,'{}',:sha,now(),'{}')"""),
                dict(id=uuid4(), ws=uuid4(), sha="3" * 64),
            )
        with pytest.raises(RuntimeError, match="page_navigation_present"):
            command.downgrade(cfg, "0031")
        with engine().connect() as db:
            require_owned_database(db)
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0032"
            assert db.scalar(text("SELECT count(page_navigation) FROM cw1_research_revisions")) == 1
