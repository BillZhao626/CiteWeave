"""Distinct local14B receipts, preserving prior model identities and zero fees."""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

LOCAL = """provider IS DISTINCT FROM 'llama_cpp_local' OR (
 model IS NOT NULL AND {models} AND price_revision IS NOT NULL AND price_revision='local-inference-zero-provider-fee-v1' AND reserved_yuan=0 AND
 (estimated_yuan IS NULL OR estimated_yuan=0) AND transport_limit=1 AND
 (conversation_run_id IS NOT NULL OR agent_run_id IS NOT NULL) AND query_run_id IS NULL AND eval_run_id IS NULL AND
 prompt_revision IS NOT NULL AND prompt_revision LIKE 'local:%')"""


def constraint(models):
    op.drop_constraint("ck_local_provider_identity", "cw4_provider_phases", type_="check")
    op.create_check_constraint(
        "ck_local_provider_identity", "cw4_provider_phases", LOCAL.format(models=models)
    )


def upgrade():
    constraint("model IN ('cw-local-qwen3-4b-q4km','cw-local-qwen3-8b-q4km','cw-local-qwen3-14b-q4km')")


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM cw4_provider_phases WHERE provider='llama_cpp_local' AND model='cw-local-qwen3-14b-q4km')"
        )
    ):
        raise RuntimeError("local_comparison_receipts_retained_use_fix_forward")
    constraint("model IN ('cw-local-qwen3-4b-q4km','cw-local-qwen3-8b-q4km')")
