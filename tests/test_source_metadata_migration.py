"""Populated 0015 upgrade preserves prior source facts and freezes registration."""

from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.db import engine
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.settings import ROOT


def test_populated_0015_registration_upgrade_is_repeatable_and_immutable():
    with owned_database():
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        command.upgrade(cfg, "0015")
        kb, doc, version = (uuid4() for _ in range(3))
        with engine().begin() as db:
            require_owned_database(db)
            db.execute(
                text(
                    "INSERT INTO cw1_knowledge_bases (id,workspace_id,name,description,status,key,fingerprint) VALUES (:k,:w,'Original fixture','','draft','old',:h)"
                ),
                dict(k=kb, w=uuid4(), h="a" * 64),
            )
            db.execute(
                text("INSERT INTO cw1_documents (id,kb_id,title) VALUES (:d,:k,'Original fixture')"),
                dict(d=doc, k=kb),
            )
            db.execute(
                text(
                    "INSERT INTO cw1_document_versions (id,document_id,kb_id,sequence,filename,license,source_sha256,blob_key,status,chunk_count,page_count,profile,key,fingerprint) VALUES (:v,:d,:k,1,'original.pdf','original',:h,:h,'PENDING',0,0,'{}','old',:h)"
                ),
                dict(v=version, d=doc, k=kb, h="a" * 64),
            )
            before = db.scalar(
                text("SELECT to_jsonb(v) FROM cw1_document_versions v WHERE id=:v"), dict(v=version)
            )
        command.upgrade(cfg, "0016")
        with pytest.raises(
            RuntimeError, match="source_metadata_downgrade_requires_explicit_data_preserving_migration"
        ):
            command.downgrade(cfg, "0015")
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        with engine().connect() as db:
            after = db.scalar(
                text("SELECT to_jsonb(v) FROM cw1_document_versions v WHERE id=:v"), dict(v=version)
            )
            assert all(after[key] == value for key, value in before.items())
            assert after["source_metadata"] == {}
            assert (
                db.scalar(text("SELECT version_num FROM alembic_version"))
                == ScriptDirectory.from_config(cfg).get_current_head()
            )
        with pytest.raises(IntegrityError, match="version_source_metadata_immutable"):
            with engine().begin() as db:
                db.execute(
                    text(
                        "UPDATE cw1_document_versions SET source_metadata='{}'::jsonb || jsonb_build_object('kind','FORMAL_STANDARD') WHERE id=:v"
                    ),
                    dict(v=version),
                )
        with engine().begin() as db:
            db.execute(
                text(
                    "UPDATE cw1_document_versions SET source_metadata=source_metadata,status='PROCESSING' WHERE id=:v"
                ),
                dict(v=version),
            )
            assert (
                db.scalar(
                    text("SELECT source_metadata FROM cw1_document_versions WHERE id=:v"), dict(v=version)
                )
                == {}
            )
        with pytest.raises(RuntimeError, match="grounded_review_receipts_are_durable_use_fix_forward"):
            command.downgrade(cfg, "0015")
