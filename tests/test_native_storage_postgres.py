"""Actual JSONB controls for a fresh owned DB. No model or Qdrant is involved."""

import json
import os
from uuid import uuid4

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, insert, select, text
from test_native_storage import synthetic_details

from citeweave.db import transaction
from citeweave.domain import StructureNodeRow
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.native_storage import MARKER, NativeStructureDetailsJSONB

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("CW_RUN_INTEGRATION"), reason="requires explicit owned PostgreSQL admin"
    ),
]


def test_actual_jsonb_codec_old_rows_sql_order_and_ten_second_budget():
    # This test must be run by the root harness, not inside another active owned_database.
    with owned_database():
        with transaction() as db:
            require_owned_database(db.connection())
            assert db.scalar(text("SELECT current_setting('statement_timeout')")) == "10s"
            name = "cw_native_storage_codec_" + uuid4().hex
            table = Table(
                name,
                MetaData(),
                Column("id", Integer, primary_key=True),
                Column("details", NativeStructureDetailsJSONB()),
                prefixes=["TEMPORARY"],
                postgresql_on_commit="DROP",
            )
            assert type(table.c.details.type) is type(StructureNodeRow.__table__.c.details.type)
            table.create(db.connection())
            large = synthetic_details(order=3, repetitions=35000)
            older = synthetic_details(order=1, repetitions=35000)
            older["native_metadata"]["revision"] = "native-ooxml-source-locators-v2-segmented"
            small = synthetic_details(order=2)
            rows = [{"id": 3, "details": large}, {"id": 1, "details": older}, {"id": 2, "details": small}]
            db.execute(insert(table), rows)
            actual = (
                db.execute(select(table).order_by(table.c.details["artifact_order"].as_integer()))
                .mappings()
                .all()
            )
            assert [row["id"] for row in actual] == [1, 2, 3]
            assert [row["details"] for row in actual] == [older, small, large]
            physical = db.execute(text('SELECT id, details::text FROM "' + name + '" ORDER BY id')).all()
            stored = {key: json.loads(value) for key, value in physical}
            assert stored[1] == older and stored[2] == small
            assert MARKER in stored[3] and stored[3]["artifact_order"] == 3
            assert len(physical[2][1].encode()) < len(json.dumps(large).encode())
