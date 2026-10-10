"""Owned PG negative tests; no connection or write to configured business database."""

import os

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, text

from citeweave.db import engine
from citeweave.evaluation.foundation.database_safety import (
    owned_database,
    require_owned_configuration,
    require_owned_database,
)
from citeweave.evaluation.foundation.database_safety import test_admin_url as admin_url
from citeweave.settings import settings

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("CW_RUN_INTEGRATION"), reason="requires explicit test admin DSN"),
]


def test_configuration_override_rejected_and_failed_test_cleanup_is_exact():
    original = settings().database_url
    name = None
    with pytest.raises(RuntimeError, match="injected_test_failure"):
        with owned_database() as owner:
            name = owner.name
            with engine().connect() as db:
                assert require_owned_database(db) == owner.name
                owned_url = settings().database_url
                settings().database_url = SecretStr(
                    owner.url.set(database="postgres").render_as_string(hide_password=False)
                )
                try:
                    with pytest.raises(RuntimeError, match="ownership_required"):
                        db.execute(text("CREATE TABLE audit_blocked_write (id integer)"))
                finally:
                    settings().database_url = owned_url
                assert db.scalar(text("SELECT to_regclass('audit_blocked_write')")) is None
            settings().database_url = SecretStr(
                owner.url.set(database="postgres").render_as_string(hide_password=False)
            )
            with pytest.raises(RuntimeError, match="ownership_required"):
                require_owned_configuration()
            raise RuntimeError("injected_test_failure")
    assert settings().database_url == original
    admin = create_engine(admin_url())
    try:
        with admin.connect() as db:
            assert (
                db.scalar(text("SELECT count(*) FROM pg_database WHERE datname=:name"), {"name": name}) == 0
            )
    finally:
        admin.dispose()


def test_uuid_name_without_matching_marker_cannot_be_migrated_or_cleaned():
    admin = create_engine(admin_url(), isolation_level="AUTOCOMMIT")
    owner = None
    try:
        with pytest.raises(RuntimeError, match="cleanup_identity_mismatch"):
            with owned_database() as owner:
                with admin.connect() as db:
                    db.execute(text('COMMENT ON DATABASE "' + owner.name + '" IS NULL'))
                with engine().connect() as db:
                    with pytest.raises(RuntimeError, match="ownership_mismatch"):
                        require_owned_database(db)
        with admin.connect() as db:
            assert (
                db.scalar(text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": owner.name})
                == owner.oid
            )
            # Explicit recovery of this test's own recorded OID; never arbitrary name cleanup.
            db.execute(text('COMMENT ON DATABASE "' + owner.name + "\" IS '" + owner.marker + "'"))
            actual = db.execute(
                text("SELECT oid, shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"),
                {"name": owner.name},
            ).one()
            assert tuple(actual) == (owner.oid, owner.marker)
            db.execute(text('DROP DATABASE "' + owner.name + '"'))
    finally:
        admin.dispose()
