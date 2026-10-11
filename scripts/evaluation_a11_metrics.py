"""Exact descriptive A1.1 measurements; no automatic semantic success scoring."""

import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from evaluation_a11 import CASES, plan
from evaluation_a11_diagnostics import RUN
from evaluation_e4bc import load
from evaluation_e5b import Store

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.agent_observation import expand_observation


def measure(root, *, name="actual-metrics"):
    tasks = []
    for identity, category, goal, sources, aspects in CASES:
        row = load(root / ("agent-" + identity + ".json"))
        view = row.get("view")
        if not view:
            tasks.append(
                dict(
                    task_id=identity,
                    status=row["status"],
                    provider_requests=0,
                    actual_tools=0,
                    reason=row.get("reason"),
                )
            )
            continue
        verify_trace(view)
        trace = view["trace"]
        requests = [e for e in trace if e["kind"] == "model_request"]
        results = [e for e in trace if e["kind"] == "tool_result"]
        sent = {m["tool_call_id"] for e in requests for m in e["body"]["messages"] if m["role"] == "tool"}
        evidence, seen, tool_stats = [], set(), []
        all_roundtrip = True
        for e in results:
            raw = e["result"]
            members = raw["data"].get("evidence", [])
            new = [m for m in members if m["evidence_id"] not in seen]
            repeated = [m for m in members if m["evidence_id"] in seen]
            before = seen.copy()
            seen.update(m["evidence_id"] for m in members)
            evidence.extend(members)
            projection = json.loads(e["model_observation"])
            if "projection_revision" in projection:
                decoded = expand_observation(e["model_observation"])
                all_roundtrip &= decoded["untrusted_data"] == {
                    k: v for k, v in raw["data"].items() if k not in {"evidence_pack", "snapshot"}
                }
            tool_stats.append(
                dict(
                    call_id=raw["call_id"],
                    tool=raw["tool"],
                    status=raw["status"],
                    observation_sent=raw["call_id"] in sent,
                    elapsed_ms=e["elapsed_ms"],
                    observation_bytes=len(e["model_observation"].encode("utf8")),
                    evidence_members=len(members),
                    new_evidence_members=len(new),
                    repeated_evidence_members=len(repeated),
                    new_ratio=len(new) / len(members) if members else None,
                    repeated_ratio=len(repeated) / len(members) if members else None,
                    new_quote_bytes=sum(len(m["quote"].encode()) for m in new),
                    repeated_quote_bytes=sum(len(m["quote"].encode()) for m in repeated),
                    context_window=raw["data"].get("context_window"),
                    no_new_documentary_evidence=bool(members) and not (seen - before),
                )
            )
        usages = [p["usage"] for p in view["provider"] if p["usage"]]
        known_estimates = [
            Decimal(p["estimated_yuan"]) for p in view["provider"] if p["estimated_yuan"] is not None
        ]
        assessment = root / ("ai-assessment-" + identity + ".json")
        derivative = root / ("ai-assessment-v2-" + identity + ".json")
        if derivative.exists():
            assessment = derivative
        tasks.append(
            dict(
                task_id=identity,
                category=category,
                status=view["status"],
                error_code=view["error_code"],
                provider_requests=len(view["provider"]),
                provider_states=dict(Counter(p["state"] for p in view["provider"])),
                proposals=sum(
                    len(e["raw_message"].get("tool_calls") or [])
                    for e in trace
                    if e["kind"] == "model_decision"
                ),
                actual_tools=len(results),
                tool_states=dict(Counter(e["result"]["status"] for e in results)),
                observations_sent=len(sent),
                observations_not_sent=len(results) - len(sent),
                tool_measurements=tool_stats,
                actual_wire_bytes=[len(e["wire_body"].encode("utf8")) for e in requests],
                conservative_input_bytes=[e["reserved_input_tokens"] for e in requests],
                input_tokens=sum(u["prompt_tokens"] for u in usages),
                output_tokens=sum(u["completion_tokens"] for u in usages),
                usage_complete=len(usages) == len(view["provider"]),
                estimate_cny=str(sum(known_estimates, Decimal(0))),
                estimate_complete=len(known_estimates) == len(view["provider"]),
                reservation_cny=str(sum(Decimal(p["reserved_yuan"]) for p in view["provider"])),
                bill="UNAVAILABLE",
                elapsed_ms=row["elapsed_ms"],
                actual_versions=sorted({m["document_version_id"] for m in evidence}),
                unique_evidence_members=len(seen),
                evidence_members=len(evidence),
                roundtrip="BYTE_ROUNDTRIP_VALID" if all_roundtrip else "FAIL",
                documentary_final=bool(view["final_answer"] and view["citations"]),
                physical_citations=len(view["citations"]),
                necessary_aspects=aspects,
                ai_assessment=load(assessment) if assessment.exists() else "MISSING",
                formal_a4="MISSING",
                human=0,
                judge=0,
            )
        )
    summary = dict(
        planned=8,
        attempted=sum(t["status"] != "NOT_RUN" for t in tasks),
        states={
            s: sum(t["status"] == s for t in tasks)
            for s in ("COMPLETED", "REFUSED", "FAILED", "UNKNOWN", "LIMIT", "NOT_RUN", "SKIPPED")
        },
        provider_requests=sum(t["provider_requests"] for t in tasks),
        actual_tools=sum(t["actual_tools"] for t in tasks),
        proposals=sum(t.get("proposals", 0) for t in tasks),
        observations_sent=sum(t.get("observations_sent", 0) for t in tasks),
        input_tokens=sum(t.get("input_tokens", 0) for t in tasks),
        output_tokens=sum(t.get("output_tokens", 0) for t in tasks),
        estimate_cny=str(sum((Decimal(t.get("estimate_cny", "0")) for t in tasks), Decimal(0))),
        reservation_cny=str(sum((Decimal(t.get("reservation_cny", "0")) for t in tasks), Decimal(0))),
        bill="UNAVAILABLE",
        human_labels=0,
        judge_calls=0,
        science="PENDING; no automatic promotion of COMPLETED into grounded success",
    )
    result = dict(
        experiment=plan()["id"],
        summary=summary,
        tasks=tasks,
        ledger=load(root / "summary.json")["budget"],
        historical_results="IMMUTABLE",
        ceilings=plan()["limits"],
    )
    if (
        summary["provider_requests"] > 30
        or summary["attempted"] > 8
        or Decimal(summary["reservation_cny"]) > 3
    ):
        raise ValueError("a11_global_budget_exceeded")
    if name not in {"actual-metrics", "actual-metrics-02", "actual-metrics-03"}:
        raise ValueError("a11_bounded_metrics_identity_required")
    Store(RUN).write(name, result)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--name", default="actual-metrics")
    args = p.parse_args()
    measure(args.attempt, name=args.name)
