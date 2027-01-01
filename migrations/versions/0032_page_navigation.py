"""Bind reader-owned PDF navigation to an append-only topic revision."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade():
    # Existing revision digests and payloads must not be rewritten.
    op.add_column("cw1_research_revisions", sa.Column("page_navigation", pg.JSONB(), nullable=True))


def downgrade():
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_research_revisions IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM cw1_research_revisions WHERE page_navigation IS NOT NULL)")
    ):
        raise RuntimeError("page_navigation_present_preserve_before_downgrade")
    op.drop_column("cw1_research_revisions", "page_navigation")
