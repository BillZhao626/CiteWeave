"""Opt-in JSON string presentation recovery; no structural guessing."""

import hashlib
import json

from citeweave.agent_tools import unique_object

REVISION = "json-string-whitespace-v1"


def recover_string_whitespace(raw):
    """Escape only literal LF/CR/TAB inside JSON strings, keeping decoded text."""
    pieces, changes = [], []
    quoted = escaped = False
    escapes = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}
    for position, character in enumerate(raw):
        if quoted and ord(character) < 32:
            if character not in escapes or escaped:
                raise ValueError("json_control_invalid")
            replacement = escapes[character]
            pieces.append(replacement)
            changes.append(dict(position=position, codepoint=ord(character), replacement=replacement))
            continue
        pieces.append(character)
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
    represented = "".join(pieces)
    # No duplicate keys, nonfinite values, commas, quotes or bracket guessing.
    parsed = json.loads(represented, object_pairs_hook=unique_object)
    canonical = json.dumps(parsed, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if changes:
        # Python's strict=False is used only to prove decoded identity after
        # the scanner has rejected every other nonstandard control character.
        if json.loads(raw, strict=False, object_pairs_hook=unique_object) != parsed:
            raise ValueError("json_string_identity")
    return represented, dict(
        revision=REVISION,
        raw_sha256=hashlib.sha256(raw.encode("utf8")).hexdigest(),
        represented_sha256=hashlib.sha256(represented.encode("utf8")).hexdigest(),
        canonical_sha256=hashlib.sha256(canonical.encode("utf8")).hexdigest(),
        transformations=changes,
        decoded_identity_verified=True,
    )
