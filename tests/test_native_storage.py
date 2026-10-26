"""Original synthetic controls for reversible, bounded physical root storage."""

import base64
import copy
import hashlib
import json
import zlib

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable
from test_office_math_source import first_native_payload, modern_draft

import citeweave.native_storage as storage
from citeweave.document_profiles import content_hash
from citeweave.domain import StructureNodeRow
from citeweave.omml_source import PARSER_REVISION
from citeweave.structure import seal, validate_draft


def synthetic_details(order=0, repetitions=16):
    return dict(
        source_format="DOCX",
        native_metadata=dict(source_format="DOCX", revision=PARSER_REVISION),
        native_locators={},
        canonical_blocks={},
        native_math=[dict(tree=dict(tag="original fraction", text="α / β", attributes={"font": "literal"}))],
        artifact_order=order,
        original_synthetic_text="Original owned source, literal α and β. " * repetitions,
    )


def envelope(raw, *, size=None):
    return {
        storage.MARKER: storage.REVISION,
        "artifact_order": 0,
        "raw_bytes": len(raw) if size is None else size,
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "payload": base64.b64encode(zlib.compress(raw)).decode("ascii"),
    }


@pytest.fixture
def small_threshold(monkeypatch):
    monkeypatch.setattr(storage, "MIN_ENCODE_BYTES", 0)


def test_physical_encoding_restores_exact_domain_and_does_not_mutate_input(small_threshold):
    original = synthetic_details()
    snapshot = copy.deepcopy(original)
    encoded = storage.encode_native_details(original)
    assert storage.MARKER in encoded and encoded is not original
    assert original == snapshot and storage.MARKER not in original
    restored = storage.decode_native_details(encoded)
    assert restored == original and content_hash(restored) == content_hash(original)
    assert encoded["artifact_order"] == restored["artifact_order"]
    assert len(json.dumps(encoded)) < len(json.dumps(original))


@pytest.mark.parametrize(
    "revision",
    ("native-ooxml-source-locators-v1", "native-ooxml-source-locators-v2-segmented", "glyph-structure-v2"),
)
def test_older_plaintext_native_and_pdf_details_are_not_rewritten(small_threshold, revision):
    original = synthetic_details()
    original["native_metadata"]["revision"] = revision
    assert storage.encode_native_details(original) is original
    assert storage.decode_native_details(original) is original
    for value in ({"canonical_blocks": {}}, {}, None, [], "legacy scalar"):
        assert storage.encode_native_details(value) is value
        assert storage.decode_native_details(value) is value


def test_optional_storage_bound_does_not_lower_existing_domain_admission(monkeypatch, small_threshold):
    original = synthetic_details()
    monkeypatch.setattr(storage, "MAX_JSON_BYTES", 64)
    assert storage.encode_native_details(original) is original
    # A stored envelope cannot use its own declared length to raise that bound.
    invalid = envelope(b"{}", size=65)
    with pytest.raises(ValueError, match="header_invalid"):
        storage.decode_native_details(invalid)


def test_default_threshold_keeps_small_modern_sources_plaintext():
    original = synthetic_details(repetitions=1)
    assert storage.encode_native_details(original) is original


def test_real_synthetic_math_tree_span_hashes_and_source_readback_are_identical(tmp_path, small_threshold):
    _, draft = modern_draft(tmp_path, runs=90)
    for index, node in enumerate(draft["nodes"]):
        node["details"]["artifact_order"] = index
    seal(draft)
    validate_draft(draft)
    original = copy.deepcopy(draft)
    old_payload = first_native_payload(draft)
    details = draft["nodes"][0]["details"]
    encoded = storage.encode_native_details(details)
    assert storage.MARKER in encoded
    draft["nodes"][0]["details"] = storage.decode_native_details(encoded)
    validate_draft(draft)
    assert draft == original
    assert first_native_payload(draft) == old_payload


@pytest.mark.parametrize(
    "change",
    (
        "revision",
        "extra",
        "digest",
        "size",
        "order",
        "bool_order",
        "bad_payload",
        "unicode_payload",
        "bool_size",
        "negative_size",
    ),
)
def test_storage_header_corruption_fails_closed(small_threshold, change):
    item = storage.encode_native_details(synthetic_details())
    if change == "revision":
        item[storage.MARKER] = "unknown-codec"
    elif change == "extra":
        item["undeclared"] = True
    elif change == "digest":
        item["raw_sha256"] = "0" * 64
    elif change == "size":
        item["raw_bytes"] -= 1
    elif change == "order":
        item["artifact_order"] = 1
    elif change == "bool_order":
        item["artifact_order"] = True
    elif change == "bad_payload":
        item["payload"] = "!not_base64!"
    elif change == "unicode_payload":
        item["payload"] = "非ASCII"
    elif change == "bool_size":
        item["raw_bytes"] = True
    else:
        item["raw_bytes"] = -1
    with pytest.raises(ValueError, match="native_details_storage_"):
        storage.decode_native_details(item)


@pytest.mark.parametrize("change", ("truncated", "trailing", "concatenated"))
def test_storage_rejects_incomplete_and_extra_streams(small_threshold, change):
    item = storage.encode_native_details(synthetic_details())
    data = base64.b64decode(item["payload"])
    if change == "truncated":
        data = data[:-1]
    elif change == "trailing":
        data += b"extra"
    else:
        data += zlib.compress(b"another stream")
    item["payload"] = base64.b64encode(data).decode("ascii")
    with pytest.raises(ValueError, match="native_details_storage_"):
        storage.decode_native_details(item)


def test_declared_small_expansion_rejects_large_stream_without_unbounded_flush(monkeypatch):
    monkeypatch.setattr(storage, "MAX_JSON_BYTES", 100000)
    compressed = zlib.compress(b"x" * 5_000_000)
    item = envelope(b"{}", size=64)
    item["payload"] = base64.b64encode(compressed).decode("ascii")
    with pytest.raises(ValueError, match="stream_invalid"):
        storage.decode_native_details(item)


@pytest.mark.parametrize(
    "raw",
    (
        b'{"artifact_order":0,"artifact_order":0}',
        b'{"_citeweave_native_details_storage":1,"_citeweave_native_details_storage":2}',
        b'{"value":NaN}',
        b'{"value":1e999}',
        b"not JSON",
        b"\xff",
    ),
)
def test_duplicate_keys_markers_nonfinite_or_invalid_json_reject(raw):
    with pytest.raises(ValueError, match="native_details_storage_"):
        storage.decode_native_details(envelope(raw))


def test_nested_marker_and_wrong_domain_cannot_be_encoded_or_decoded(small_threshold):
    original = synthetic_details()
    original[storage.MARKER] = storage.REVISION
    with pytest.raises(ValueError, match="nested_marker"):
        storage.encode_native_details(original)
    with pytest.raises(ValueError, match="domain_invalid"):
        storage.decode_native_details(envelope(json.dumps(original).encode()))
    with pytest.raises(ValueError, match="domain_invalid"):
        storage.decode_native_details(envelope(b'{"artifact_order":0}'))


def test_decorator_keeps_jsonb_column_and_sql_index_key_coercion():
    assert isinstance(StructureNodeRow.__table__.c.details.type, storage.NativeStructureDetailsJSONB)
    assert storage.NativeStructureDetailsJSONB().compile(dialect=postgresql.dialect()) == "JSONB"
    table = Table(
        "synthetic_codec",
        MetaData(),
        Column("id", Integer),
        Column("details", storage.NativeStructureDetailsJSONB()),
    )
    expression = table.c.details["artifact_order"].as_integer()
    compiled = select(table.c.id).order_by(expression).compile(dialect=postgresql.dialect())
    assert list(compiled.params.values()) == ["artifact_order"]
    key = next(iter(compiled.binds.values()))
    assert not isinstance(key.type, storage.NativeStructureDetailsJSONB)
    assert "details JSONB" in str(CreateTable(table).compile(dialect=postgresql.dialect()))
