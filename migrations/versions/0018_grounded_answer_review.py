"""Explicit single-send review phases; existing grants and outcomes are retained."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_provider_conversation_authorization", "cw4_provider_phases")
    op.create_check_constraint(
        "ck_provider_conversation_authorization",
        "cw4_provider_phases",
        "conversation_run_id IS NULL OR ("
        "provider IS NOT NULL AND model IS NOT NULL AND price_revision IS NOT NULL AND "
        "authorization_id IS NOT NULL AND authorization_deadline IS NOT NULL AND "
        "input_tokens IS NOT NULL AND input_tokens > 0 AND "
        "output_tokens IS NOT NULL AND output_tokens > 0 AND reserved_yuan > 0 AND "
        "prompt_revision IS NOT NULL AND request_hash IS NOT NULL AND "
        "phase IN ('interpretation','generation','generation_review') AND phase_attempt = 1)",
    )
    op.drop_constraint("ck_provider_agent_owner", "cw4_provider_phases")
    op.create_check_constraint(
        "ck_provider_agent_owner",
        "cw4_provider_phases",
        "agent_run_id IS NULL OR (conversation_run_id IS NULL AND query_run_id IS NULL "
        "AND eval_run_id IS NULL AND case_id IS NULL AND phase IN ('agent-decision','agent-review') "
        "AND phase_attempt=1 AND transport_limit=1 AND authorization_id IS NOT NULL "
        "AND authorization_deadline IS NOT NULL AND request_hash IS NOT NULL "
        "AND input_tokens > 0 AND output_tokens > 0 AND reserved_yuan > 0)",
    )
    for name, column in (
        ("uq_provider_agent_review_run", "agent_run_id"),
        ("uq_provider_agent_review_authority", "authorization_id"),
    ):
        op.create_index(
            name,
            "cw4_provider_phases",
            [column],
            unique=True,
            postgresql_where=sa.text("agent_run_id IS NOT NULL AND phase='agent-review'"),
        )
    # Expand only the recognized purpose; do not remove the original immutable
    # identity, case, state, accounting or aggregate application checks.
    db = op.get_bind()
    definition = db.scalar(sa.text("SELECT pg_get_functiondef('cw6_dev_phase_immutable()'::regprocedure)"))
    previous = "NEW.phase NOT IN ('interpretation','generation')"
    if not definition or definition.count(previous) != 1:
        raise RuntimeError("grounded_review_dev_trigger_identity_unknown")
    op.execute(
        definition.replace(previous, "NEW.phase NOT IN ('interpretation','generation','generation_review')")
    )
    op.execute("""
    CREATE FUNCTION cw7_review_phase_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE a cw6_agent_runs%ROWTYPE; review_policy jsonb; dev_policy jsonb; limits jsonb; slot jsonb;
    BEGIN
      IF NEW.phase='agent-decision' AND NEW.agent_run_id IS NOT NULL THEN
        IF (SELECT count(*) FROM cw4_provider_phases
            WHERE agent_run_id=NEW.agent_run_id AND phase='agent-decision') >= 4
          OR EXISTS (SELECT 1 FROM cw4_provider_phases
                     WHERE agent_run_id=NEW.agent_run_id AND phase='agent-review')
        THEN RAISE EXCEPTION 'agent_native_loop_limit' USING ERRCODE='23514'; END IF;
      ELSIF NEW.phase IN ('generation_review','agent-review') THEN
        IF NEW.transport_limit <> 1 OR NEW.phase_attempt <> 1 THEN
          RAISE EXCEPTION 'review_single_send_required' USING ERRCODE='23514'; END IF;
        IF NEW.phase='agent-review' THEN
          SELECT * INTO a FROM cw6_agent_runs WHERE id=NEW.agent_run_id FOR UPDATE;
          review_policy := a.configuration->'answer_review_authorization';
          IF NOT FOUND OR a.status <> 'RUNNING' OR a.owner IS DISTINCT FROM NEW.owner
            OR review_policy IS NULL OR review_policy->>'id' IS DISTINCT FROM NEW.authorization_id::text
            OR review_policy->>'request_sha256' IS DISTINCT FROM a.fingerprint
            OR review_policy->>'workspace_id' IS DISTINCT FROM a.workspace_id::text
            OR review_policy->>'max_calls' IS DISTINCT FROM '1'
            OR NOT COALESCE((review_policy->>'max_input_tokens')::bigint BETWEEN 1 AND 32000,false)
            OR NOT COALESCE((review_policy->>'max_output_tokens')::int BETWEEN 1 AND 4096,false)
            OR NOT COALESCE((review_policy->>'max_yuan')::numeric > 0,false)
            OR NOT COALESCE((review_policy->>'expires_at')::timestamptz > clock_timestamp(),false)
            OR NEW.input_tokens > (review_policy->>'max_input_tokens')::bigint
            OR NEW.output_tokens > (review_policy->>'max_output_tokens')::bigint
            OR NEW.reserved_yuan > (review_policy->>'max_yuan')::numeric
            OR NEW.authorization_deadline > LEAST(a.deadline,(review_policy->>'expires_at')::timestamptz)
            OR NOT EXISTS (SELECT 1 FROM cw4_provider_phases
                           WHERE agent_run_id=a.id AND phase='agent-decision')
            OR EXISTS (SELECT 1 FROM cw4_provider_phases
                       WHERE agent_run_id=a.id AND state <> 'COMPLETED')
            OR (SELECT count(*) FROM cw4_provider_phases
                WHERE agent_run_id=a.id AND phase='agent-decision') > 4
            OR COALESCE((SELECT sum(reserved_yuan) FROM cw4_provider_phases
                         WHERE agent_run_id=a.id),0) + NEW.reserved_yuan
               > a.max_yuan + (review_policy->>'max_yuan')::numeric
          THEN RAISE EXCEPTION 'agent_review_authority_or_predecessor' USING ERRCODE='23514'; END IF;
        ELSIF NEW.conversation_run_id IS NOT NULL THEN
          IF NOT EXISTS (SELECT 1 FROM cw4_provider_phases
              WHERE conversation_run_id=NEW.conversation_run_id AND phase='generation'
                AND state='COMPLETED' AND owner=NEW.owner AND fence=NEW.fence)
          THEN RAISE EXCEPTION 'review_generation_predecessor' USING ERRCODE='23514'; END IF;
        ELSIF NEW.eval_run_id IS NOT NULL AND NEW.case_id IS NOT NULL THEN
          IF NOT EXISTS (SELECT 1 FROM cw4_provider_phases
              WHERE eval_run_id=NEW.eval_run_id AND case_id=NEW.case_id AND phase='generation'
                AND state='COMPLETED' AND owner=NEW.owner AND fence=NEW.fence)
          THEN RAISE EXCEPTION 'review_generation_predecessor' USING ERRCODE='23514'; END IF;
          SELECT policy INTO dev_policy FROM cw6_dev_campaigns WHERE id=NEW.eval_run_id FOR UPDATE;
          IF FOUND THEN
            SELECT value INTO slot FROM jsonb_array_elements(dev_policy->'slots')
              WHERE value->>'case'=NEW.case_id AND value->>'purpose'='generation_review';
            limits := CASE dev_policy->>'mode' WHEN 'SYNTHETIC' THEN dev_policy->'proposed'
                      WHEN 'HUMAN' THEN dev_policy->'grant' ELSE NULL END;
            IF slot IS NULL OR limits IS NULL
              OR NOT COALESCE(NEW.input_tokens <= (slot->>'input_tokens')::bigint,false)
              OR NOT COALESCE(NEW.output_tokens = (slot->>'output_tokens')::bigint,false)
              OR NOT COALESCE((SELECT count(*)+1 FROM cw4_provider_phases WHERE eval_run_id=NEW.eval_run_id)
                   <= (limits->>'calls')::bigint,false)
              OR NOT COALESCE(COALESCE((SELECT sum(input_tokens) FROM cw4_provider_phases WHERE eval_run_id=NEW.eval_run_id),0)+NEW.input_tokens
                   <= (limits->>'input_tokens')::bigint,false)
              OR NOT COALESCE(COALESCE((SELECT sum(output_tokens) FROM cw4_provider_phases WHERE eval_run_id=NEW.eval_run_id),0)+NEW.output_tokens
                   <= (limits->>'output_tokens')::bigint,false)
              OR NOT COALESCE(COALESCE((SELECT sum(input_tokens+output_tokens) FROM cw4_provider_phases WHERE eval_run_id=NEW.eval_run_id),0)+NEW.input_tokens+NEW.output_tokens
                   <= (limits->>'total_tokens')::bigint,false)
              OR NOT COALESCE(COALESCE((SELECT sum(reserved_yuan) FROM cw4_provider_phases WHERE eval_run_id=NEW.eval_run_id),0)+NEW.reserved_yuan
                   <= (limits->>'yuan')::numeric,false)
            THEN RAISE EXCEPTION 'review_dev_slot_or_aggregate' USING ERRCODE='23514'; END IF;
          END IF;
        ELSE
          RAISE EXCEPTION 'review_owner_required' USING ERRCODE='23514';
        END IF;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER cw7_review_phase_guard BEFORE INSERT ON cw4_provider_phases
      FOR EACH ROW EXECUTE FUNCTION cw7_review_phase_guard();
    """)


def downgrade():
    # Existing 0010/0012/0015 also use fix-forward. Never delete paid outcomes or
    # reintroduce a constraint that would invalidate retained review phases.
    raise RuntimeError("grounded_review_receipts_are_durable_use_fix_forward")
