"""Owned 0014->0015 upgrade, rollback refusal, full-dump restore/readback."""

import hashlib
import subprocess
from uuid import uuid4

from alembic import command
from alembic.config import Config
from evaluation_e4bc import load
from evaluation_e4bc_pilot import load_admin_config
from evaluation_e5b import Store
from rc_readiness import RUN
from sqlalchemy import inspect, text

from citeweave import catalog, schemas
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.settings import ROOT


def run():
    load_admin_config(RUN / "environment-01/test-admin.json")
    store = Store(RUN / "upgrade-rollback")
    pg = load(RUN / "environment-01/verified.json")["resources"][0]
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    workspace = uuid4()
    with owned_database() as owner:
        command.upgrade(cfg, "0014")
        kb, _ = catalog.create_kb(
            workspace, schemas.KnowledgeBaseCreate(name="RC original licensed fixture"), "rc-upgrade"
        )
        dump = subprocess.run(
            [
                "docker",
                "exec",
                pg["id"],
                "pg_dump",
                "-U",
                "postgres",
                "-Fc",
                "--no-owner",
                "--no-privileges",
                owner.name,
            ],
            capture_output=True,
            timeout=60,
        )
        if dump.returncode:
            raise RuntimeError("owned_backup_failed_error_body_withheld")
        store.bytes("preupgrade.pgdump", dump.stdout)
        migrate()
        migrate()
        with transaction() as db:
            require_owned_database(db.connection())
            before = sorted(inspect(db.connection()).get_table_names())
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0015"
            assert (
                db.scalar(text("SELECT name FROM cw1_knowledge_bases WHERE id=:id"), dict(id=kb.id))
                == "RC original licensed fixture"
            )
        try:
            command.downgrade(cfg, "0014")
        except RuntimeError as exc:
            assert str(exc) == "agent_receipts_are_durable_use_fix_forward"
        else:
            raise AssertionError("durable_agent_downgrade_unexpectedly_allowed")
        with transaction() as db:
            require_owned_database(db.connection())
            assert sorted(inspect(db.connection()).get_table_names()) == before
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0015"
        store.write(
            "upgrade",
            dict(
                owner=dict(name=owner.name, oid=owner.oid, marker=owner.marker),
                from_revision="0014",
                to_revision="0015",
                repeated=True,
                kb_id=str(kb.id),
                tables=before,
                downgrade="REFUSED_WITH_DATA_PRESERVED",
                backup_sha256=hashlib.sha256(dump.stdout).hexdigest(),
            ),
        )
    with owned_database() as restored:
        result = subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                pg["id"],
                "pg_restore",
                "-U",
                "postgres",
                "-d",
                restored.name,
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--role=cw_e4bc_test_admin",
            ],
            input=dump.stdout,
            capture_output=True,
            timeout=60,
        )
        if result.returncode:
            raise RuntimeError("owned_restore_failed_error_body_withheld")
        with transaction() as db:
            require_owned_database(db.connection())
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0014"
            assert (
                db.scalar(text("SELECT name FROM cw1_knowledge_bases WHERE id=:id"), dict(id=kb.id))
                == "RC original licensed fixture"
            )
        migrate()
        store.write(
            "restore",
            dict(
                owner=dict(name=restored.name, oid=restored.oid, marker=restored.marker),
                restored_revision="0014",
                readback=True,
                reupgrade="0015",
                production_restore="NOT_RUN",
                limit="Synthetic single-KB 0014 dump; not historical full-database recovery certification",
            ),
        )
    print("OWNED_UPGRADE_ROLLBACK_RESTORE PASS", flush=True)


if __name__ == "__main__":
    run()
