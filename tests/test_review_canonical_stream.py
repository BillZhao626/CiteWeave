"""Canonical streaming preserves the complete existing hash identity."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_canonical_stream import canonical_chunks, load_review_packet, stream_digest, write_canonical

from citeweave.evaluation.foundation.contracts import canonical, digest


@pytest.mark.parametrize(
    "value", [{"中文": ["a\nb", "🧪", True, None, 1.0, -0.0], "nested": {"z": 2, "a": "x"}}, {}, [1, 2, 3]]
)
def test_stream_has_exact_canonical_bytes_and_hash(tmp_path, value):
    path = tmp_path / "receipt.json"
    write_canonical(path, value)
    assert path.read_bytes() == canonical(value) == b"".join(canonical_chunks(value))
    assert stream_digest(value) == digest(value)


def test_full_json_is_verified_against_all_split_records_and_shared_receipt(tmp_path):
    records = [{"position": "one", "actual_answer": "真实答案"}, {"position": "two", "actual_answer": None}]
    shared = {"receipt_sha256": "synthetic", "status": "HUMAN_PENDING"}
    (tmp_path / "records").mkdir()
    members = {}
    for n, row in enumerate(records, 1):
        name = f"records/r{n:04d}.json"
        write_canonical(tmp_path / name, row)
        members[name] = hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
    write_canonical(tmp_path / "shared-receipt.json", shared)
    write_canonical(tmp_path / "manifest.json", {"members": members})
    packet = dict(shared, records=records)
    write_canonical(tmp_path / "review.json", packet)
    assert load_review_packet(tmp_path) == packet
    (tmp_path / "review.json").write_bytes(canonical(dict(packet, records=records[:1])))
    with pytest.raises(ValueError, match="complete_review_json_canonical_identity"):
        load_review_packet(tmp_path)


def test_nonfinite_values_remain_rejected():
    with pytest.raises(ValueError):
        stream_digest({"value": float("nan")})
