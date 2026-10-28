"""Populated additive upgrade and empty rollback, in an explicitly owned database."""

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


def test_populated_0018_upgrade_preserves_runs_and_phases_without_backfill():
    with owned_database():
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        command.upgrade(cfg, "0018")
        workspace, scope = metadata()
        conversation = core.create(workspace, "authored-migration-before-candidate-table")
        sample = (
            workspace,
            conversation.id,
            Admission(question="Original authored question", scope=scope, expected_head=None),
        )
        run = active(sample, max_calls=2)
        completed(sample, run, "generation")

        def facts():
            with engine().connect() as db:
                return [
                    db.scalar(text("SELECT jsonb_agg(to_jsonb(r) ORDER BY id) FROM cw5_runs r")),
                    db.scalar(text("SELECT jsonb_agg(to_jsonb(p) ORDER BY id) FROM cw4_provider_phases p")),
                ]

        before = facts()
        command.upgrade(cfg, "0019")
        command.upgrade(cfg, "0019")
        assert facts() == before
        with engine().connect() as db:
            assert db.scalar(text("SELECT count(*) FROM cw7_native_candidates")) == 0
        command.downgrade(cfg, "0018")
        assert facts() == before
        command.upgrade(cfg, "head")
        assert facts() == before
