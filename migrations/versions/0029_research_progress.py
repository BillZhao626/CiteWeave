"""Keep one explicit research checkpoint per marked revision, without duplicating text."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw1_research_progress",
        sa.Column("position", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "revision_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_research_revisions.id"), nullable=False
        ),
        sa.Column("marked_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("revision_id", name="uq_research_progress_revision"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_research_progress IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_research_progress)")):
        raise RuntimeError("research_progress_present_preserve_before_downgrade")
    op.drop_table("cw1_research_progress")
