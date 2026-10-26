"""Declare reversible native JSON storage support without rewriting old artifacts.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade():
    # JSONB DDL and domain data do not change. The version records that newly
    # written storage envelopes require the corresponding application reader.
    pass


def downgrade():
    encoded = op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM cw3_structure_nodes "
            "WHERE details ? '_citeweave_native_details_storage')"
        )
    )
    if encoded:
        # Never delete source-bearing rows or silently deploy a reader that
        # cannot recover their full immutable domain representation.
        raise RuntimeError("native_details_codec_downgrade_requires_compatible_storage")
