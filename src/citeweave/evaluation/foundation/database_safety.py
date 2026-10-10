"""Owned local test databases. No configured-business-DSN fallback or name-only ownership."""

import os
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL, make_url

from citeweave.db import engine
from citeweave.settings import settings


@dataclass(frozen=True)
class OwnedDatabase:
    name: str
    oid: int
    marker: str
    url: URL


_active: OwnedDatabase | None = None


def test_admin_url(value=None):
    value = value or os.environ.get("CW_TEST_POSTGRES_ADMIN_URL")
    if not value:
        raise ValueError("explicit_test_postgres_admin_url_required")
    try:
        url = make_url(value)
    except Exception:
        raise ValueError("invalid_test_postgres_admin_url") from None
    if (
        url.drivername not in {"postgresql", "postgresql+psycopg"}
        or url.host not in {"127.0.0.1", "localhost", "::1"}
        or url.database != "postgres"
        or url.query
    ):
        raise ValueError("local_postgres_admin_database_without_overrides_required")
    return url.set(drivername="postgresql+psycopg")


def require_owned_configuration():
    owner = _active
    if owner is None or make_url(settings().db_url()) != owner.url:
        raise RuntimeError("evaluation_database_ownership_required")
    return owner


def ownership_active():
    return _active is not None


def require_owned_database(connection):
    owner = require_owned_configuration()
    actual = connection.execute(
        text(
            "SELECT current_database(), oid, shobj_description(oid, 'pg_database') "
            "FROM pg_database WHERE datname=current_database()"
        )
    ).one()
    if tuple(actual) != (owner.name, owner.oid, owner.marker):
        raise RuntimeError("evaluation_database_ownership_mismatch")
    return owner.name


@contextmanager
def owned_database(admin_url=None):
    global _active
    if _active is not None:
        raise RuntimeError("nested_owned_database_forbidden")
    url = test_admin_url(admin_url)
    config = settings()
    original = config.database_url
    name = "cw_conversation_test_" + uuid4().hex
    marker = "citeweave-evaluation-owner:" + uuid4().hex
    admin = create_engine(
        url, isolation_level="AUTOCOMMIT", pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
    created = False
    owned_engine = None
    try:
        with admin.connect() as db:
            if db.scalar(text("SELECT current_database()")) != "postgres":
                raise RuntimeError("test_admin_database_mismatch")
            db.execute(text('CREATE DATABASE "' + name + '"'))
            created = True
            db.execute(text('COMMENT ON DATABASE "' + name + "\" IS '" + marker + "'"))
            oid = db.scalar(text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": name})
        target = url.set(database=name)
        _active = OwnedDatabase(name, oid, marker, target)
        config.database_url = SecretStr(target.render_as_string(hide_password=False))
        engine.cache_clear()
        owned_engine = engine()

        # Reject mutable configuration overrides before any statement, including DDL/DML.
        @event.listens_for(owned_engine, "before_cursor_execute")
        def guard_configuration(connection, cursor, statement, parameters, context, executemany):
            require_owned_configuration()

        with owned_engine.connect() as db:
            require_owned_database(db)
        yield _active
    finally:
        if owned_engine is not None:
            owned_engine.dispose()
        engine.cache_clear()
        config.database_url = original
        owner, _active = _active, None
        try:
            if created:
                if owner is None:
                    raise RuntimeError("owned_database_creation_incomplete_preserve_resource")
                with admin.connect() as db:
                    identity = db.execute(
                        text(
                            "SELECT oid, shobj_description(oid, 'pg_database') FROM pg_database WHERE datname=:name"
                        ),
                        {"name": name},
                    ).one_or_none()
                    if identity is None or tuple(identity) != (owner.oid, owner.marker):
                        raise RuntimeError("owned_database_cleanup_identity_mismatch_preserve_resource")
                    db.execute(text('DROP DATABASE "' + owner.name + '"'))
        finally:
            admin.dispose()
