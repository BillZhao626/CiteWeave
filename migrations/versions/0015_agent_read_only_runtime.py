"""Read-only Agent lifecycle; reuse existing Provider ledger, no historical edits."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw6_agent_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False, index=True),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("request", JSONB(), nullable=False),
        sa.Column("configuration", JSONB(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("stage", sa.String(40), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("result", JSONB()),
        sa.Column("error_code", sa.String(80)),
        sa.Column("trace", JSONB(), nullable=False),
        sa.Column("max_yuan", sa.Numeric(12, 8), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "key"),
        sa.CheckConstraint("status IN ('RUNNING','COMPLETED','REFUSED','FAILED','UNKNOWN','LIMIT')"),
    )
    op.add_column("cw4_provider_phases", sa.Column("agent_run_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_provider_agent_run", "cw4_provider_phases", "cw6_agent_runs", ["agent_run_id"], ["id"]
    )
    op.create_check_constraint(
        "ck_provider_agent_owner",
        "cw4_provider_phases",
        "agent_run_id IS NULL OR (conversation_run_id IS NULL AND query_run_id IS NULL "
        "AND eval_run_id IS NULL AND case_id IS NULL AND phase='agent-decision' "
        "AND phase_attempt=1 AND transport_limit=1 AND authorization_id IS NOT NULL "
        "AND authorization_deadline IS NOT NULL AND request_hash IS NOT NULL "
        "AND input_tokens > 0 AND output_tokens > 0 AND reserved_yuan > 0)",
    )
    op.execute("""
    CREATE FUNCTION cw6_agent_identity_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME='cw6_agent_runs' THEN
        IF ROW(OLD.workspace_id,OLD.key,OLD.fingerprint,OLD.request,OLD.configuration,OLD.owner,OLD.deadline,OLD.max_yuan)
          IS DISTINCT FROM ROW(NEW.workspace_id,NEW.key,NEW.fingerprint,NEW.request,NEW.configuration,NEW.owner,NEW.deadline,NEW.max_yuan)
          OR OLD.status <> 'RUNNING' THEN
          RAISE EXCEPTION 'agent_identity_or_terminal_immutable' USING ERRCODE='23514';
        END IF;
      ELSIF OLD.agent_run_id IS NOT NULL OR NEW.agent_run_id IS NOT NULL THEN
        IF ROW(OLD.agent_run_id,OLD.conversation_run_id,OLD.query_run_id,OLD.eval_run_id,OLD.case_id,
               OLD.logical_key,OLD.phase,OLD.phase_attempt,OLD.owner,OLD.fence,OLD.provider,OLD.model,
               OLD.price_revision,OLD.authorization_id,OLD.authorization_deadline,OLD.input_tokens,
               OLD.output_tokens,OLD.prompt_revision,OLD.request_hash,OLD.reserved_yuan,OLD.reserved_at,OLD.transport_limit)
          IS DISTINCT FROM ROW(NEW.agent_run_id,NEW.conversation_run_id,NEW.query_run_id,NEW.eval_run_id,NEW.case_id,
               NEW.logical_key,NEW.phase,NEW.phase_attempt,NEW.owner,NEW.fence,NEW.provider,NEW.model,
               NEW.price_revision,NEW.authorization_id,NEW.authorization_deadline,NEW.input_tokens,
               NEW.output_tokens,NEW.prompt_revision,NEW.request_hash,NEW.reserved_yuan,NEW.reserved_at,NEW.transport_limit)
          THEN RAISE EXCEPTION 'agent_provider_identity_immutable' USING ERRCODE='23514';
        END IF;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER cw6_agent_run_identity BEFORE UPDATE ON cw6_agent_runs
      FOR EACH ROW EXECUTE FUNCTION cw6_agent_identity_guard();
    CREATE TRIGGER cw6_agent_provider_identity BEFORE UPDATE ON cw4_provider_phases
      FOR EACH ROW EXECUTE FUNCTION cw6_agent_identity_guard();
    """)


def downgrade():
    raise RuntimeError("agent_receipts_are_durable_use_fix_forward")
