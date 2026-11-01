"""Immutable finite validation/correction receipts; no new dispatch authority."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw7_run_validation_policies",
        sa.Column("conversation_run_id", sa.Uuid(), sa.ForeignKey("cw5_runs.id"), primary_key=True),
        sa.Column("revision", sa.String(80), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("fence", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "cw7_candidate_validations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("candidate_id", sa.Uuid(), sa.ForeignKey("cw7_native_candidates.id"), nullable=False),
        sa.Column("revision", sa.String(80), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("fence", sa.Integer()),
        sa.Column("native_sha256", sa.String(64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("candidate_id", "revision"),
        sa.CheckConstraint(
            "revision = 'bounded-source-validation-v1'", name="ck_candidate_validation_revision"
        ),
    )
    op.execute("""
    CREATE FUNCTION cw7_candidate_validation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE n cw7_native_candidates%ROWTYPE; r cw5_runs%ROWTYPE;
            c cw5_conversations%ROWTYPE; a cw6_agent_runs%ROWTYPE;
    BEGIN
      IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'candidate_validation_immutable' USING ERRCODE='23514';
      END IF;
      SELECT * INTO n FROM cw7_native_candidates WHERE id=NEW.candidate_id;
      IF n.id IS NULL OR NEW.native_sha256 IS DISTINCT FROM (n.payload->>'candidate_sha256')
        OR NEW.payload->>'original_sha256' IS DISTINCT FROM NEW.native_sha256
        OR NEW.payload->>'candidate_sha256' IS DISTINCT FROM encode(sha256(convert_to(NEW.text,'UTF8')),'hex')
        OR NEW.payload->>'revision' IS DISTINCT FROM NEW.revision THEN
        RAISE EXCEPTION 'candidate_validation_identity' USING ERRCODE='23514';
      END IF;
      IF n.conversation_run_id IS NOT NULL THEN
        SELECT cv.* INTO c FROM cw5_conversations cv JOIN cw5_runs cr
          ON cr.conversation_id=cv.id WHERE cr.id=n.conversation_run_id FOR UPDATE OF cv;
        SELECT * INTO r FROM cw5_runs WHERE id=n.conversation_run_id;
        IF r.status <> 'ADMITTED' OR r.deadline <= clock_timestamp()
          OR r.owner IS DISTINCT FROM NEW.owner OR r.fence IS DISTINCT FROM NEW.fence OR r.fence <> c.fence THEN
          RAISE EXCEPTION 'candidate_validation_run_inactive' USING ERRCODE='23514';
        END IF;
      ELSE
        SELECT * INTO a FROM cw6_agent_runs WHERE id=n.agent_run_id FOR UPDATE;
        IF a.status <> 'RUNNING' OR a.deadline <= clock_timestamp()
          OR a.owner IS DISTINCT FROM NEW.owner OR NEW.fence IS NOT NULL THEN
          RAISE EXCEPTION 'candidate_validation_run_inactive' USING ERRCODE='23514';
        END IF;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER cw7_candidate_validation_guard BEFORE INSERT OR UPDATE OR DELETE
      ON cw7_candidate_validations FOR EACH ROW EXECUTE FUNCTION cw7_candidate_validation_guard();
    CREATE FUNCTION cw7_run_validation_policy_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE r cw5_runs%ROWTYPE; c cw5_conversations%ROWTYPE;
    BEGIN
      IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'run_validation_policy_immutable' USING ERRCODE='23514';
      END IF;
      SELECT cv.* INTO c FROM cw5_conversations cv JOIN cw5_runs cr
        ON cr.conversation_id=cv.id WHERE cr.id=NEW.conversation_run_id FOR UPDATE OF cv;
      SELECT * INTO r FROM cw5_runs WHERE id=NEW.conversation_run_id;
      IF r.id IS NULL OR r.status <> 'ADMITTED' OR r.deadline <= clock_timestamp()
        OR r.owner IS DISTINCT FROM NEW.owner OR r.fence <> NEW.fence OR c.fence <> NEW.fence
        OR NEW.revision <> 'bounded-source-validation-v1'
        OR EXISTS (SELECT 1 FROM cw4_provider_phases p
                   WHERE p.conversation_run_id=r.id AND p.phase='generation') THEN
        RAISE EXCEPTION 'run_validation_policy_not_predeclared' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER cw7_run_validation_policy_guard BEFORE INSERT OR UPDATE OR DELETE
      ON cw7_run_validation_policies FOR EACH ROW EXECUTE FUNCTION cw7_run_validation_policy_guard();
    CREATE FUNCTION cw7_publication_validation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE rid uuid; proposed text; required boolean;
    BEGIN
      IF TG_TABLE_NAME='cw5_acceptances' THEN
        rid := NEW.run_id; proposed := NEW.result->>'text';
        required := (NEW.result->>'kind')='documentary_answer' AND EXISTS
          (SELECT 1 FROM cw7_run_validation_policies WHERE conversation_run_id=rid);
      ELSE
        rid := NEW.id; proposed := NEW.result->>'answer';
        required := NEW.status='COMPLETED' AND
          NEW.configuration->>'answer_validation'='bounded-source-validation-v1' AND
          jsonb_array_length(COALESCE(NEW.result->'citations','[]'::jsonb))>0;
      END IF;
      IF required AND NOT EXISTS (
        SELECT 1 FROM cw7_native_candidates n JOIN cw7_candidate_validations v ON v.candidate_id=n.id
        WHERE (n.conversation_run_id=rid OR n.agent_run_id=rid)
          AND v.revision='bounded-source-validation-v1' AND (v.payload->>'eligible')='true'
          AND v.text=proposed
      ) THEN RAISE EXCEPTION 'publication_candidate_validation_required' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER cw7_acceptance_validation_guard BEFORE INSERT
      ON cw5_acceptances FOR EACH ROW EXECUTE FUNCTION cw7_publication_validation_guard();
    CREATE TRIGGER cw7_agent_validation_guard BEFORE UPDATE
      ON cw6_agent_runs FOR EACH ROW EXECUTE FUNCTION cw7_publication_validation_guard();
    """)


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM cw7_candidate_validations) OR EXISTS (SELECT 1 FROM cw7_run_validation_policies)"
        )
    ):
        raise RuntimeError("candidate_validation_receipts_retained_fix_forward_required")
    op.execute("DROP TRIGGER cw7_acceptance_validation_guard ON cw5_acceptances")
    op.execute("DROP TRIGGER cw7_agent_validation_guard ON cw6_agent_runs")
    op.execute("DROP FUNCTION cw7_publication_validation_guard()")
    op.drop_table("cw7_candidate_validations")
    op.execute("DROP FUNCTION cw7_candidate_validation_guard()")
    op.drop_table("cw7_run_validation_policies")
    op.execute("DROP FUNCTION cw7_run_validation_policy_guard()")
