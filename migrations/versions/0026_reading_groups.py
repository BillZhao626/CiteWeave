"""A user-saved comparison group is separate from immutable turn evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cw1_reading_groups",
        sa.Column(
            "thread_id", pg.UUID(as_uuid=True), sa.ForeignKey("cw1_reading_turns.id"), primary_key=True
        ),
        sa.Column("revision", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
    )


def downgrade():
    # No save may commit between the empty check and DROP. Never wait behind an active reader.
    if op.get_bind().scalar(sa.text("SHOW transaction_isolation")) != "read committed":
        raise RuntimeError("reading_downgrade_requires_read_committed")
    op.execute("LOCK TABLE cw1_reading_groups IN ACCESS EXCLUSIVE MODE NOWAIT")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM cw1_reading_groups)")):
        raise RuntimeError("reading_groups_present_preserve_before_downgrade")
    op.drop_table("cw1_reading_groups")
