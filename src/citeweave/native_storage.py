"""Reversible physical JSONB encoding; domain structure and source identities stay exact."""

import base64
import binascii
import hashlib
import json
import math
import re
import zlib

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator

from citeweave.omml_source import PARSER_REVISION

MARKER = "_citeweave_native_details_storage"
REVISION = "zlib-base64-json-v1"
MIN_ENCODE_BYTES = 1024 * 1024
# A finite physical-JSON safety ceiling, not an increase in parser/source,
# atom/child, task or model-context limits. Oversized domain values keep the
# existing plaintext path; no previously accepted source is rejected by encoding.
MAX_JSON_BYTES = (1 << 30) - 1
ENVELOPE_KEYS = {MARKER, "artifact_order", "raw_bytes", "raw_sha256", "payload"}
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _modern_native_root(value):
    if type(value) is not dict or value.get("source_format") != "DOCX":
        return False
    metadata = value.get("native_metadata")
    return (
        type(metadata) is dict
        and metadata.get("revision")
        in {PARSER_REVISION, "native-ooxml-source-locators-v4-equation-native-v1"}
        and metadata.get("source_format") == "DOCX"
        and type(value.get("native_locators")) is dict
        and type(value.get("canonical_blocks")) is dict
        and type(value.get("native_math")) is list
    )


def encode_native_details(value):
    """Only optional storage encoding; never mutates or reseals the input value."""
    if not _modern_native_root(value):
        return value
    if MARKER in value:
        raise ValueError("native_details_storage_nested_marker")
    raw = _canonical(value).encode("utf8")
    if not MIN_ENCODE_BYTES <= len(raw) <= MAX_JSON_BYTES:
        return value
    order = value.get("artifact_order")
    if type(order) is not int or order < 0:
        raise ValueError("native_details_storage_order_invalid")
    result = {
        MARKER: REVISION,
        "artifact_order": order,
        "raw_bytes": len(raw),
        "raw_sha256": _digest(raw),
        "payload": base64.b64encode(zlib.compress(raw, level=6)).decode("ascii"),
    }
    stored_bytes = len(_canonical(result).encode("utf8"))
    if stored_bytes >= len(raw) or stored_bytes > MAX_JSON_BYTES:
        return value
    return result


def _unique_pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("native_details_storage_duplicate_json_key")
        value[key] = item
    return value


def _reject_constant(value):
    raise ValueError("native_details_storage_nonfinite_json")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("native_details_storage_nonfinite_json")
    return number


def decode_native_details(value):
    """Legacy raw JSON is unchanged; recognized envelopes validate before use."""
    if type(value) is not dict or MARKER not in value:
        return value
    if set(value) != ENVELOPE_KEYS or value[MARKER] != REVISION:
        raise ValueError("native_details_storage_envelope_invalid")
    size, digest, order, payload = (
        value["raw_bytes"],
        value["raw_sha256"],
        value["artifact_order"],
        value["payload"],
    )
    if (
        type(size) is not int
        or not 0 < size <= MAX_JSON_BYTES
        or type(digest) is not str
        or not SHA256.fullmatch(digest)
        or type(order) is not int
        or order < 0
        or type(payload) is not str
        or not 0 < len(payload) <= MAX_JSON_BYTES
    ):
        raise ValueError("native_details_storage_header_invalid")
    try:
        compressed = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("native_details_storage_payload_invalid") from None
    try:
        inflater = zlib.decompressobj()
        # Bound the expansion independently of compressed data or its declared
        # checksum. Do not flush an unconsumed stream without an output bound.
        raw = inflater.decompress(compressed, size + 1)
        if len(raw) != size or not inflater.eof or inflater.unconsumed_tail or inflater.unused_data:
            raise ValueError("native_details_storage_stream_invalid")
        if _digest(raw) != digest:
            raise ValueError("native_details_storage_digest_mismatch")
        restored = json.loads(
            raw.decode("utf8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
    except (binascii.Error, zlib.error, UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("native_details_storage_payload_invalid") from None
    if not _modern_native_root(restored) or MARKER in restored:
        raise ValueError("native_details_storage_domain_invalid")
    if type(restored.get("artifact_order")) is not int or restored["artifact_order"] != order:
        raise ValueError("native_details_storage_order_mismatch")
    return restored


class NativeStructureDetailsJSONB(TypeDecorator):
    """The physical column stays JSONB; all ORM readers receive the domain dict."""

    impl = JSONB
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encode_native_details(value)

    def process_result_value(self, value, dialect):
        return decode_native_details(value)

    def coerce_compared_value(self, op, value):
        # JSON index keys must retain JSONB's key types, rather than being
        # interpreted as root detail values by this storage decorator.
        return self.impl.coerce_compared_value(op, value)
