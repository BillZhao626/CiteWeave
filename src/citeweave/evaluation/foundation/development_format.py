"""Audited format-only probe; Core parser and historical Judge results stay strict."""

import hashlib
import json
import re


def json_format_probe(raw):
    if len(raw.encode("utf8")) > 65536:
        raise ValueError("development_format_output_limit")
    match = re.fullmatch(r"\s*```json\r?\n(\{[\s\S]*\})\r?\n```\s*", raw)
    normalized = match[1] if match else raw

    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("development_format_duplicate_key")
            value[key] = item
        return value

    value = json.loads(normalized, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("development_format_object_required")
    return dict(
        revision="development-json-fence-probe-v1",
        original=raw,
        normalized=normalized,
        original_sha256=hashlib.sha256(raw.encode("utf8")).hexdigest(),
        normalized_sha256=hashlib.sha256(normalized.encode("utf8")).hexdigest(),
        transformation="REMOVE_SINGLE_COMPLETE_JSON_FENCE" if match else "IDENTITY",
        historical_result_mutated=False,
        semantic_schema_verified=False,
    )
