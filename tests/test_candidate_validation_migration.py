"""Populated 0019 -> 0020 is additive; old facts and identities cannot change."""

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_grounded_review_postgres import active, completed

from citeweave import conversations as core
from citeweave.conversation_contract import Admission
from citeweave.db import engine
from citeweave.evaluation.foundation.database_safety import owned_database
from citeweave.settings import ROOT


def test_populated_0019_upgrade_and_empty_downgrade_keep_all_old_table_facts():
    with owned_database():
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        command.upgrade(cfg, "0019")
        workspace, scope = metadata()
        conversation = core.create(workspace, "before-validation")
        sample = (
            workspace,
            conversation.id,
            Admission(question="Original authored migration case", scope=scope, expected_head=None),
        )
        run = active(sample, max_calls=2)
        completed(sample, run, "generation")
        with engine().connect() as db:
            tables = list(
                db.scalars(
                    text(
                        "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'cw%' ORDER BY tablename"
                    )
                )
            )

        def facts():
            with engine().connect() as db:
                return {
                    t: db.scalar(
                        text(
                            "SELECT md5(COALESCE(jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)::text)::text,'[]')) FROM \""
                            + t
                            + '" r'
                        )
                    )
                    for t in tables
                }

        before = facts()
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        assert facts() == before
        with engine().connect() as db:
            assert db.scalar(text("SELECT count(*) FROM cw7_candidate_validations")) == 0
            assert db.scalar(text("SELECT count(*) FROM cw7_run_validation_policies")) == 0
        command.downgrade(cfg, "0019")
        assert facts() == before
        command.upgrade(cfg, "head")
        assert facts() == before
