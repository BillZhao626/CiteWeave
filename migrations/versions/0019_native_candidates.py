"""Retain native candidates without granting review, retry or publication authority."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw7_native_candidates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_run_id", sa.Uuid(), sa.ForeignKey("cw5_runs.id")),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("cw6_agent_runs.id")),
        sa.Column("provider_phase_id", sa.Uuid(), sa.ForeignKey("cw4_provider_phases.id"), nullable=False),
        sa.Column("request_wire", sa.Text(), nullable=False),
        sa.Column("raw_output", sa.Text(), nullable=False),
        sa.Column("candidate_text", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("conversation_run_id"),
        sa.UniqueConstraint("agent_run_id"),
        sa.UniqueConstraint("provider_phase_id"),
        sa.CheckConstraint(
            "(conversation_run_id IS NOT NULL)::int + (agent_run_id IS NOT NULL)::int = 1",
            name="ck_native_candidate_owner",
        ),
        sa.CheckConstraint("payload_sha256 ~ '^[0-9a-f]{64}$'", name="ck_native_candidate_hash"),
    )
    op.execute("""
    CREATE FUNCTION cw7_native_candidate_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE p cw4_provider_phases%ROWTYPE; a cw6_agent_runs%ROWTYPE;
            r cw5_runs%ROWTYPE; c cw5_conversations%ROWTYPE;
    BEGIN
      IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'native_candidate_immutable' USING ERRCODE='23514';
      END IF;
      IF NEW.conversation_run_id IS NOT NULL THEN
        SELECT cv.* INTO c FROM cw5_conversations cv JOIN cw5_runs cr
          ON cr.conversation_id=cv.id WHERE cr.id=NEW.conversation_run_id FOR UPDATE OF cv;
        SELECT * INTO r FROM cw5_runs WHERE id=NEW.conversation_run_id;
        IF r.id IS NULL OR c.workspace_id IS DISTINCT FROM NEW.workspace_id
          OR r.status <> 'ADMITTED' OR r.deadline <= clock_timestamp()
          OR r.fence <> c.fence THEN
          RAISE EXCEPTION 'native_candidate_run_inactive' USING ERRCODE='23514';
        END IF;
      ELSE
        SELECT * INTO a FROM cw6_agent_runs WHERE id=NEW.agent_run_id FOR UPDATE;
        IF a.id IS NULL OR a.workspace_id IS DISTINCT FROM NEW.workspace_id
          OR a.status <> 'RUNNING' OR a.deadline <= clock_timestamp() THEN
          RAISE EXCEPTION 'native_candidate_run_inactive' USING ERRCODE='23514';
        END IF;
      END IF;
      SELECT * INTO p FROM cw4_provider_phases WHERE id=NEW.provider_phase_id;
      IF p.id IS NULL OR p.state <> 'COMPLETED'
        OR p.conversation_run_id IS DISTINCT FROM NEW.conversation_run_id
        OR p.agent_run_id IS DISTINCT FROM NEW.agent_run_id
        OR p.phase IS DISTINCT FROM (CASE WHEN NEW.agent_run_id IS NULL THEN 'generation' ELSE 'agent-decision' END)
        OR p.owner IS DISTINCT FROM (CASE WHEN NEW.agent_run_id IS NULL THEN r.owner ELSE a.owner END)
        OR (NEW.agent_run_id IS NULL AND p.fence <> r.fence)
        OR p.request_hash IS DISTINCT FROM encode(sha256(convert_to(NEW.request_wire,'UTF8')),'hex')
        OR (NEW.agent_run_id IS NULL AND
            p.result_hash IS DISTINCT FROM encode(sha256(convert_to(NEW.raw_output,'UTF8')),'hex'))
        OR (NEW.agent_run_id IS NOT NULL AND
            (p.result->0->'choices'->0->'message'->>'content') IS DISTINCT FROM NEW.raw_output)
      THEN RAISE EXCEPTION 'native_candidate_phase_identity' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER cw7_native_candidate_guard BEFORE INSERT OR UPDATE OR DELETE
      ON cw7_native_candidates FOR EACH ROW EXECUTE FUNCTION cw7_native_candidate_guard();
    """)


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw7_native_candidates)")):
        raise RuntimeError("native_candidate_receipts_retained_fix_forward_required")
    op.drop_table("cw7_native_candidates")
    op.execute("DROP FUNCTION cw7_native_candidate_guard()")
