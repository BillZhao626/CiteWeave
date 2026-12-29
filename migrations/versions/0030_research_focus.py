"""Bind an optional reader focus to a collected excerpt without changing its payload."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw1_research_focus",
        sa.Column(
            "revision_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_research_revisions.id"), primary_key=True
        ),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_research_focus IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_research_focus)")):
        raise RuntimeError("research_focus_present_preserve_before_downgrade")
    op.drop_table("cw1_research_focus")
