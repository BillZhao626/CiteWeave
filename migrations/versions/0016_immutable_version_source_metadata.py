"""Keep registered source authority on the immutable source version."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "cw1_document_versions",
        sa.Column("source_metadata", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_check_constraint(
        "ck_version_source_metadata_object",
        "cw1_document_versions",
        "jsonb_typeof(source_metadata) = 'object'",
    )
    op.execute("""
      CREATE FUNCTION cw_version_source_metadata_guard() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF OLD.source_metadata IS DISTINCT FROM NEW.source_metadata THEN
          RAISE EXCEPTION 'version_source_metadata_immutable' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
      END $$;
      CREATE TRIGGER cw_version_source_metadata_identity BEFORE UPDATE ON cw1_document_versions
        FOR EACH ROW EXECUTE FUNCTION cw_version_source_metadata_guard();
    """)


def downgrade():
    raise RuntimeError("source_metadata_downgrade_requires_explicit_data_preserving_migration")
