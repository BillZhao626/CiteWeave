"""Explicit zero-provider-fee local phases; preserve paid and unknown fences."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

CONVERSATION = """conversation_run_id IS NULL OR (
 provider IS NOT NULL AND model IS NOT NULL AND price_revision IS NOT NULL AND
 authorization_id IS NOT NULL AND authorization_deadline IS NOT NULL AND
 input_tokens IS NOT NULL AND input_tokens > 0 AND output_tokens IS NOT NULL AND output_tokens > 0 AND
 {cost} AND prompt_revision IS NOT NULL AND request_hash IS NOT NULL AND
 phase IN ('interpretation','generation','generation_review') AND phase_attempt=1)"""
AGENT = """agent_run_id IS NULL OR (conversation_run_id IS NULL AND query_run_id IS NULL AND
 eval_run_id IS NULL AND case_id IS NULL AND phase IN ('agent-decision','agent-review') AND
 phase_attempt=1 AND transport_limit=1 AND authorization_id IS NOT NULL AND authorization_deadline IS NOT NULL AND
 request_hash IS NOT NULL AND input_tokens > 0 AND output_tokens > 0 AND {cost})"""
LOCAL = """provider IS DISTINCT FROM 'llama_cpp_local' OR (
 model IS NOT NULL AND model='cw-local-qwen3-4b-q4km' AND price_revision IS NOT NULL AND price_revision='local-inference-zero-provider-fee-v1' AND reserved_yuan=0 AND
 (estimated_yuan IS NULL OR estimated_yuan=0) AND transport_limit=1 AND
 (conversation_run_id IS NOT NULL OR agent_run_id IS NOT NULL) AND query_run_id IS NULL AND eval_run_id IS NULL AND
 prompt_revision IS NOT NULL AND prompt_revision LIKE 'local:%')"""


def constraints(cost):
    op.create_check_constraint(
        "ck_provider_conversation_authorization", "cw4_provider_phases", CONVERSATION.format(cost=cost)
    )
    op.create_check_constraint("ck_provider_agent_owner", "cw4_provider_phases", AGENT.format(cost=cost))


def upgrade():
    for name in ("ck_provider_conversation_authorization", "ck_provider_agent_owner"):
        op.drop_constraint(name, "cw4_provider_phases", type_="check")
    constraints(
        "((provider IS DISTINCT FROM 'llama_cpp_local' AND reserved_yuan > 0) OR (provider='llama_cpp_local' AND reserved_yuan=0))"
    )
    op.create_check_constraint("ck_local_provider_identity", "cw4_provider_phases", LOCAL)


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM cw4_provider_phases WHERE provider='llama_cpp_local')")
    ):
        raise RuntimeError("local_model_receipts_retained_use_fix_forward")
    for name in (
        "ck_local_provider_identity",
        "ck_provider_conversation_authorization",
        "ck_provider_agent_owner",
    ):
        op.drop_constraint(name, "cw4_provider_phases", type_="check")
    constraints("reserved_yuan > 0")
