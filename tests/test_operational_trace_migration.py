"""A populated 0013 event upgrades unchanged; historical facts remain absent."""

from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.db import engine
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.settings import ROOT


def test_populated_0013_event_upgrade_preserves_all_facts():
    with owned_database():
        target = engine()
        with target.connect() as connection:
            require_owned_database(connection)
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        assert head is not None
        command.upgrade(cfg, "0013")
        c, t, r, e = (uuid4() for _ in range(4))
        with target.begin() as db:
            db.execute(
                text("INSERT INTO cw5_conversations (id,workspace_id,key,fence) VALUES (:c,:w,'old',1)"),
                {"c": c, "w": uuid4()},
            )
            db.execute(
                text("INSERT INTO cw5_turns (id,conversation_id,request) VALUES (:t,:c,'{}')"),
                {"t": t, "c": c},
            )
            db.execute(
                text(
                    "INSERT INTO cw5_runs (id,conversation_id,turn_id,key,fingerprint,owner,fence,deadline,status) VALUES (:r,:c,:t,'old',:hash,:owner,1,now()+interval '5 minutes','ADMITTED')"
                ),
                {"r": r, "c": c, "t": t, "hash": "a" * 64, "owner": uuid4()},
            )
            db.execute(
                text(
                    "INSERT INTO cw5_run_events (id,run_id,created_at,kind,fence) VALUES (:e,:r,clock_timestamp(),'admitted',1)"
                ),
                {"e": e, "r": r},
            )
            before = db.scalar(text("SELECT to_jsonb(e) FROM cw5_run_events e"))
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        with target.connect() as db:
            after = db.scalar(text("SELECT to_jsonb(e) FROM cw5_run_events e"))
            assert all(after[k] == v for k, v in before.items())
            assert after["phase"] is None and after["current_fence"] is None
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == head
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM pg_trigger WHERE tgrelid='cw5_run_events'::regclass AND NOT tgisinternal"
                    )
                )
                == 2
            )
