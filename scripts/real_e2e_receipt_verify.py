"""Read-only verification of actual paid pilot identities and observed SSE bytes."""

import hashlib
import json
import zlib
from collections import Counter

from real_e2e_environment import RUN, load

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical


def main():
    root = RUN / "execution-01"
    manifest = load(root / "manifest.json")
    rows = load(root / "task-matrix.json")
    recovery = RUN / "judge-geometry-02"
    budget = load((recovery if (recovery / "budget-final.json").exists() else root) / "budget-final.json")
    assert len(rows) == len(manifest["planned"])
    assert len(rows) == (43 if manifest.get("recovery_candidate") else 41)
    expected = {(r["arm"], r["case_id"]) for r in manifest["planned"]}
    assert {(r["arm"], r["case_id"]) for r in rows} == expected
    reservations = [r for r in budget["journal"] if r["kind"] == "RESERVED"]
    calls = Counter(r["task_id"] for r in reservations if not r["judge"])
    assert max(calls.values()) <= 8
    assert len(calls) <= 44
    assert sum(not r["judge"] for r in reservations) <= 180
    assert sum(r["judge"] for r in reservations) <= 30
    terminal = {r["call_id"]: r for r in budget["journal"]}
    unresolved = [r for r in terminal.values() if r["kind"] in {"UNKNOWN", "RESERVED", "DISPATCHED"}]
    agent_checks = []
    for row in rows:
        if row.get("view"):
            verify_trace(row["view"])
            agent_checks.append(dict(case_id=row["case_id"], status=row["status"], identity_verified=True))
    request_matches, streams, http_eof, gzip_eof = 0, 0, 0, 0
    meta_paths = list(root.rglob("response-wire-*.json")) + list(recovery.rglob("response-wire-*.json"))
    for meta_path in meta_paths:
        meta = load(meta_path)
        if not meta.get("file"):
            continue
        raw = (meta_path.parent / meta["file"]).read_bytes()
        assert len(raw) == meta["bytes"]
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
        if meta["content_encoding"] == "gzip":
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            decoded = decoder.decompress(raw)
            gzip_eof += decoder.eof
        else:
            decoded = raw
        messages = [
            line[5:].strip() for line in decoded.decode("utf8").splitlines() if line.startswith("data:")
        ]
        assert messages and messages[-1] == "[DONE]"
        chunks = [json.loads(m) for m in messages[:-1]]
        text = "".join(
            c["choices"][0].get("delta", {}).get("content") or "" for c in chunks if c.get("choices")
        )
        candidates = [
            load(p)
            for p in meta_path.parent.glob("provider-result-*.json")
            if load(p).get("request_sha256") == meta["request_sha256"]
        ]
        # Judge receipts use the same wire observer but store result inside judge-result.
        if candidates:
            assert len(candidates) == 1
            assert candidates[0]["text"] == text
            request_matches += 1
        streams += 1
        http_eof += meta["body_complete"]
    result = dict(
        planned=41,
        complete_task_denominator=True,
        per_case_reserved=dict(calls),
        transport_terminal=dict(Counter(r["kind"] for r in terminal.values())),
        unresolved=len(unresolved),
        agent_trace_checks=agent_checks,
        observed_sse_done_streams=streams,
        normalized_text_matches=request_matches,
        observed_http_iterator_eof=http_eof,
        observed_gzip_eof=gzip_eof,
        limitation="Provider stops at SSE DONE; captured bytes are exact observed body bytes, not proof of HTTP EOF",
    )
    (RUN / "receipt-verification.json").write_bytes(canonical(result))
    print("RECEIPTS_VERIFIED", streams, request_matches, "unresolved", len(unresolved))


if __name__ == "__main__":
    main()
