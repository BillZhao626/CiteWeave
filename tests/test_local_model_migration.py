"""Owned real PG, authored ledger receipts only; no model or external provider."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_grounded_review_postgres import active, completed

from citeweave import conversation_provider as ledger
from citeweave import conversations as core
from citeweave.conversation_contract import Admission, CoreConflict
from citeweave.db import engine
from citeweave.evaluation.foundation.database_safety import owned_database
from citeweave.local_model import VerifiedLocalModel
from citeweave.settings import ROOT


@pytest.mark.parametrize(
    "local_alias", ["cw-local-qwen3-4b-q4km", "cw-local-qwen3-8b-q4km", "cw-local-qwen3-14b-q4km"]
)
def test_populated_upgrade_local_identity_unknown_fence_and_refused_lossy_downgrade(local_alias):
    with owned_database():
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        command.upgrade(cfg, "0020")
        workspace, scope = metadata()
        conversation = core.create(workspace, "authored-local-migration")
        sample = (
            workspace,
            conversation.id,
            Admission(question="Original migration control", scope=scope, expected_head=None),
        )
        run = active(sample, max_calls=3)
        completed(sample, run, "interpretation")
        with engine().connect() as db:
            before = db.scalar(text("SELECT jsonb_agg(to_jsonb(p) ORDER BY id) FROM cw4_provider_phases p"))
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        with engine().connect() as db:
            assert (
                db.scalar(text("SELECT jsonb_agg(to_jsonb(p) ORDER BY id) FROM cw4_provider_phases p"))
                == before
            )
        command.downgrade(cfg, "0020")
        command.upgrade(cfg, "head")
        # Exercise ledger admission with an explicit authored local resource policy.
        # No transport adapter is constructed and this is never a model-quality Run.
        local = object.__new__(VerifiedLocalModel)
        local.identity = "c" * 64
        local.spec = SimpleNamespace(
            model=local_alias, expires_at=datetime.now(timezone.utc) + timedelta(minutes=5), max_requests=3
        )
        grant = ledger.CallAuthorization(
            id=uuid4(),
            run_id=run.id,
            purpose="generation",
            provider="llama_cpp_local",
            model=local_alias,
            price_revision="local-inference-zero-provider-fee-v1",
            prompt_revision="local:" + local.identity + ":authored-control",
            request_hash="b" * 64,
            input_tokens=100,
            output_tokens=100,
            max_yuan=Decimal(0),
            expires_at=run.deadline,
        )
        phase = ledger.prepare(workspace, run, grant, local_policy=local)
        assert ledger.prepare(workspace, run, grant, local_policy=local).id == phase.id
        attempt = ledger.begin_attempt(workspace, run, phase.id)
        ledger.dispatch(workspace, run, phase.id, attempt=attempt)
        assert (
            ledger.fail_attempt(
                workspace, run, phase.id, attempt, "authored_response_lost", dispatched=True, latency_ms=1
            )
            == "UNKNOWN"
        )
        with pytest.raises(CoreConflict):
            ledger.begin_attempt(workspace, run, phase.id)
        with engine().connect() as db:
            original = db.scalar(text("SELECT jsonb_agg(to_jsonb(p) ORDER BY id) FROM cw4_provider_phases p"))
        with pytest.raises(RuntimeError, match="local_(model|comparison)_receipts_retained"):
            command.downgrade(cfg, "0020")
        with engine().connect() as db:
            assert (
                db.scalar(text("SELECT jsonb_agg(to_jsonb(p) ORDER BY id) FROM cw4_provider_phases p"))
                == original
            )
        # Paid phases retain their positive-cost requirement at the SQL boundary.
        with pytest.raises(IntegrityError):
            with engine().begin() as db:
                db.execute(text("UPDATE cw4_provider_phases SET reserved_yuan=0 WHERE provider='deepseek'"))
