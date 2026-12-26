"""Transactional, reference-only reading journals on immutable source versions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw1_reading_turns",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("thread_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_reading_turns.id"), nullable=True),
        sa.Column("workspace_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("kb_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_knowledge_bases.id"), nullable=False),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "key", name="uq_reading_request"),
        sa.UniqueConstraint("parent_id", name="uq_reading_successor"),
    )
    op.create_index("ix_reading_history", "cw1_reading_turns", ["workspace_id", "kb_id", "created_at"])
    op.create_index("ix_reading_thread", "cw1_reading_turns", ["thread_id", "created_at"])


def downgrade():
    # No save may commit between the empty check and DROP. Never wait behind an active reader.
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_reading_turns IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_reading_turns)")):
        raise RuntimeError("reading_history_present_preserve_before_downgrade")
    op.drop_table("cw1_reading_turns")
