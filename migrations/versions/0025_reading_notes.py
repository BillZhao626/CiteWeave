"""Checked source-bound translations. No provider, secrets or draft payloads."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw1_reading_notes",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("kb_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_knowledge_bases.id"), nullable=False),
        sa.Column(
            "version_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_document_versions.id"), nullable=False
        ),
        sa.Column("turn_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_reading_turns.id"), nullable=False),
        sa.Column("binding", sa.String(64), nullable=False, unique=True),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    # No save may commit between the empty check and DROP. Never wait behind an active reader.
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_reading_notes IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_reading_notes)")):
        raise RuntimeError("reading_notes_present_preserve_before_downgrade")
    op.drop_table("cw1_reading_notes")
