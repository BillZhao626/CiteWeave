"""Personal judgments with explicit references to text and PDF research revisions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade():
    table = "cw1_research_pairs"
    study = "cw1_research_revisions.id"
    op.create_table(
        table,
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("topic_id", pg.UUID(as_uuid=True), sa.ForeignKey(study), nullable=False),
        sa.Column("parent_id", pg.UUID(as_uuid=True), sa.ForeignKey(table + ".id")),
        sa.Column("workspace_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("text_revision_id", pg.UUID(as_uuid=True), sa.ForeignKey(study), nullable=False),
        sa.Column("figure_revision_id", pg.UUID(as_uuid=True), sa.ForeignKey(study)),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("parent_id", name="uq_research_pair_successor"),
    )
    op.create_index(
        "uq_research_pair_root",
        table,
        ["topic_id"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )
    op.create_index("ix_research_pairs", table, ["workspace_id", "topic_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_research_pairs IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_research_pairs)")):
        raise RuntimeError("research_pairs_present_preserve_before_downgrade")
    op.drop_table("cw1_research_pairs")
