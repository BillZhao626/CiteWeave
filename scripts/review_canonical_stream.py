"""Bounded serialization with the exact existing canonical receipt bytes."""

import hashlib
import json


def canonical_chunks(value):
    encoder = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    for chunk in encoder.iterencode(value):
        yield chunk.encode("utf8")
    yield b"\n"


def stream_digest(value):
    result = hashlib.sha256()
    for chunk in canonical_chunks(value):
        result.update(chunk)
    return result.hexdigest()


def write_canonical(path, value):
    with path.open("wb") as stream:
        for chunk in canonical_chunks(value):
            stream.write(chunk)


def load_review_packet(directory):
    """Full review.json is byte-verified against every split record, never skipped."""
    shared = json.loads((directory / "shared-receipt.json").read_bytes())
    manifest = json.loads((directory / "manifest.json").read_bytes())
    files = sorted(
        name for name in manifest["members"] if name.startswith("records/") and name.endswith(".json")
    )
    packet = dict(shared, records=[json.loads((directory / name).read_bytes()) for name in files])
    actual = hashlib.sha256()
    with (directory / "review.json").open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            actual.update(block)
    if actual.hexdigest() != stream_digest(packet):
        raise ValueError("complete_review_json_canonical_identity_mismatch")
    return packet
