"""Explicit adoption of this campaign's surviving UUID/OID/marker; never name-only."""

from contextlib import contextmanager
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import create_engine, event, text

from citeweave.db import engine
from citeweave.evaluation.foundation import database_safety as safety
from citeweave.settings import settings


@contextmanager
def reuse_owned_database(record):
    if safety.ownership_active():
        raise RuntimeError("nested_owned_database_forbidden")
    name, oid, marker = record["name"], record["oid"], record["marker"]
    suffix = name.removeprefix("cw_conversation_test_")
    if name != "cw_conversation_test_" + UUID(suffix).hex or not marker.startswith(
        "citeweave-evaluation-owner:"
    ):
        raise ValueError("development_saved_ownership_invalid")
    url = safety.test_admin_url()
    target = url.set(database=name)
    admin = create_engine(
        url, isolation_level="AUTOCOMMIT", pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
    config = settings()
    original = config.database_url
    owner = safety.OwnedDatabase(name, oid, marker, target)
    owned_engine = None
    with admin.connect() as db:
        actual = db.execute(
            text("SELECT oid, shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"),
            {"name": name},
        ).one_or_none()
        if actual is None or tuple(actual) != (oid, marker):
            admin.dispose()
            raise ValueError("development_saved_database_identity_drift")
    try:
        safety._active = owner
        config.database_url = SecretStr(target.render_as_string(hide_password=False))
        engine.cache_clear()
        owned_engine = engine()

        @event.listens_for(owned_engine, "before_cursor_execute")
        def guard(connection, cursor, statement, parameters, context, executemany):
            safety.require_owned_configuration()

        with owned_engine.connect() as db:
            safety.require_owned_database(db)
        yield owner
    finally:
        if owned_engine is not None:
            owned_engine.dispose()
        engine.cache_clear()
        config.database_url = original
        safety._active = None
        try:
            with admin.connect() as db:
                actual = db.execute(
                    text(
                        "SELECT oid,shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"
                    ),
                    {"name": name},
                ).one_or_none()
                if actual is None or tuple(actual) != (oid, marker):
                    raise RuntimeError("owned_database_cleanup_identity_mismatch_preserve_resource")
                db.execute(text('DROP DATABASE "' + name + '"'))
        finally:
            admin.dispose()
