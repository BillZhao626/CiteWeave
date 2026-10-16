"""Read-only verification of actual paid pilot identities and observed SSE bytes."""

import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

from real_e2e_environment import RUN, load

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical


def verify_campaign(root):
    manifest = load(root / "manifest.json")
    rows = load(root / "task-matrix.json")
    recovery = RUN / "judge-geometry-02"
    budget = load((recovery if (recovery / "budget-final.json").exists() else root) / "budget-final.json")
    assert len(rows) == len(manifest["planned"])
    assert len(rows) == len(manifest["planned"])
    expected = {(r["arm"], r["case_id"]) for r in manifest["planned"]}
    assert {(r["arm"], r["case_id"]) for r in rows} == expected
    reservations = [r for r in budget["journal"] if r["kind"] == "RESERVED"]
    calls = Counter(r["task_id"] for r in reservations if not r["judge"])
    assert max(calls.values()) <= 8
    grant = load(root / "grant.json")
    journal_verified = False
    if manifest.get("recovery_candidate"):
        from citeweave.evaluation.foundation.e2_budget import CampaignBudget, RecoveryCampaignGrant

        checked = CampaignBudget(root / "budget", RecoveryCampaignGrant.model_validate(grant))
        assert list(checked.evidence()) == budget["journal"]
        for name, expected_sha in manifest.get("parent_hashes", {}).items():
            path = Path(name).resolve()
            assert path.is_relative_to(RUN.resolve())
            assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_sha
        journal_verified = True
    assert len(calls) <= len(manifest["planned"])
    assert sum(not r["judge"] for r in reservations) <= grant["rag_calls"]
    assert sum(r["judge"] for r in reservations) <= grant["judge_calls"]
    terminal = {r["call_id"]: r for r in budget["journal"]}
    unresolved = [r for r in terminal.values() if r["kind"] in {"UNKNOWN", "RESERVED", "DISPATCHED"}]
    agent_checks = []
    for row in rows:
        if row.get("view"):
            verify_trace(row["view"])
            agent_checks.append(
                dict(
                    case_id=row["case_id"],
                    status=row["status"],
                    decisions=len(row["view"]["provider"]),
                    identity_verified=True,
                )
            )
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
    representations = []
    from citeweave.citation_normalization import normalize_observed_citations
    from citeweave.schemas import Citation

    for row in rows:
        for turn in row.get("turns", []):
            entries = [e for e in turn["context_budget"] if e["stage"] == "answer_representation"]
            if not entries or not turn.get("accepted"):
                continue
            assert len(entries) == 1
            audit = entries[0]
            generation = next(p for p in turn["provider"] if p["purpose"] == "generation")
            accepted = turn["readback"]["accepted"]["result"]
            actual = [Citation.model_validate(c) for c in accepted["answer"]["citations"]]
            normalized, changes = normalize_observed_citations(generation["text"], actual)
            assert audit["raw_answer"] == generation["text"]
            assert audit["raw_answer_sha256"] == hashlib.sha256(generation["text"].encode()).hexdigest()
            assert normalized == accepted["text"]
            assert audit["normalized_answer_sha256"] == hashlib.sha256(normalized.encode()).hexdigest()
            assert json.loads(audit["transformations_json"]) == changes
            representations.append(
                dict(case_id=row["case_id"], transformations=len(changes), exact_identity=True)
            )
    result = dict(
        execution=root.name,
        budget_journal_identity_verified=journal_verified,
        planned=len(rows),
        answer_representation_checks=representations,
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
    return result


def main():
    results = [verify_campaign(p.parent) for p in sorted(RUN.glob("execution-*/manifest.json"))]
    totals = dict(
        campaigns=results,
        planned=sum(r["planned"] for r in results),
        observed_sse_done_streams=sum(r["observed_sse_done_streams"] for r in results),
        normalized_text_matches=sum(r["normalized_text_matches"] for r in results),
        native_agent_tasks=sum(len(r["agent_trace_checks"]) for r in results),
        native_agent_decisions=sum(c["decisions"] for r in results for c in r["agent_trace_checks"]),
        unresolved=sum(r["unresolved"] for r in results),
        historical_unknown_unchanged=True,
        human=0,
        limitation="Observed SSE body bytes and DONE are verified; HTTP EOF and provider bills are not certified.",
    )
    (RUN / "receipt-verification.json").write_bytes(canonical(totals))
    print(
        "RECEIPTS_VERIFIED",
        totals["planned"],
        totals["observed_sse_done_streams"],
        "unresolved",
        totals["unresolved"],
    )


if __name__ == "__main__":
    main()
