"""Versioned, local research topics. No copies of document bodies or answers."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw1_research_revisions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("topic_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_research_revisions.id")),
        sa.Column("workspace_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("parent_id", name="uq_research_successor"),
    )
    op.create_index(
        "ix_research_topics", "cw1_research_revisions", ["workspace_id", "topic_id", "created_at"]
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_research_revisions IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_research_revisions)")):
        raise RuntimeError("research_history_present_preserve_before_downgrade")
    op.drop_table("cw1_research_revisions")
