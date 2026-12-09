"""Summarize saved Memory runs without dispatching any model or altering receipts."""

import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import median

from citeweave.costs import maximum_cost
from citeweave.retrieval import BM25Encoder
from citeweave.settings import ROOT

CAMPAIGNS = {
    "development": ("development", ("current", "oracle")),
    "candidate-pilot": ("development", ("candidate",)),
    "confirmation": ("confirmation", ("current", "candidate")),
    "reserve": ("reserve", ("candidate", "guidance")),
    "serial": ("serial", ("current", "candidate")),
    "browser-proof": ("development", ("candidate",)),
}


def read(path):
    return json.loads(path.read_bytes()) if path.is_file() else None


def canonical_body(path):
    return (read(path) or {}).get("body", {})


def history_competitors(prefix, current, question):
    eligible = [
        row
        for row in prefix
        if row["request"]["scope"]["kb_id"] == current["kb_id"]
        and set(row["request"]["scope"]["version_ids"]) <= set(current["version_ids"])
    ]
    recent = eligible[-2:]
    older = eligible[:-2]
    selected = recent
    if older:
        profile = BM25Encoder.fit([row["request"]["question"] for row in older])
        scores = profile.scores(question)
        top = sorted(range(len(scores)), key=lambda i: (scores[i], i), reverse=True)[:2]
        selected = [*recent, *(older[i] for i in top if scores[i] > 0)]
    return {
        "recent2": [row["accepted"]["turn_id"] for row in recent],
        "recent2_plus_bm25_top2": [row["accepted"]["turn_id"] for row in selected],
        "all_scoped": [row["accepted"]["turn_id"] for row in eligible],
        "all_scoped_question_bytes": sum(len(row["request"]["question"].encode("utf8")) for row in eligible),
    }


def at_position(root, case, arm, phases):
    path = root / "positions" / case["id"] / arm
    outcome = read(path / "outcome.json")
    if not outcome:
        return {"case": case["id"], "arm": arm, "status": "NOT_RUN"}
    prefix = read(path / "prefix-fixture.json")
    gold = (prefix["gold"] or {}).get("turn_id")
    request = read(path / "request.json")["body"]
    turn_scope = request["scope"]
    result = (canonical_body(path / "run.json").get("accepted") or {}).get("result") or {}
    trace = canonical_body(path / "trace.json")
    run_path = root / "runs" / str(outcome["run_id"])
    entry = read(run_path / "history.json") or {}
    history = entry.get("selection", {})
    offered = [source for group in history.get("candidates", ()) for source in group["sources"]]
    offered_ids = [s["acceptance"]["turn_id"] for s in offered]
    offered_bytes = sum(len(s["request"]["question"].encode("utf8")) for s in offered)
    used = [ref["turn_id"] for ref in trace.get("history_sources") or ()]
    declared = None
    usage_by_phase = {}
    for item in sorted((run_path / "provider").glob("*/request.json")):
        data = read(item)
        phase = "interpretation" if data["thinking"]["type"] == "disabled" else "generation"
        state = phases.get(item.parent.name, {})
        usage_by_phase[phase] = {
            "state": state.get("kind"),
            "tokens": state.get("usage"),
            "wire_bytes": item.stat().st_size,
        }
        if phase == "interpretation" and (item.parent / "output.txt").is_file():
            try:
                declared = [
                    ref["turn_id"]
                    for ref in json.loads((item.parent / "output.txt").read_text("utf8")).get(
                        "relevant_sources", []
                    )
                ]
            except (ValueError, KeyError, TypeError, AttributeError):
                pass
    citations = result.get("citations") or []
    expected_conversation = outcome["conversation_id"]
    versions = set(turn_scope["version_ids"])
    foreign = [
        s["acceptance"]["turn_id"]
        for s in offered
        if s["acceptance"]["conversation_id"] != expected_conversation
        or s["request"]["scope"]["kb_id"] != turn_scope["kb_id"]
        or not set(s["request"]["scope"]["version_ids"]) <= versions
    ]
    failures = [
        {"phase": event.get("phase"), "code": event["error_code"]}
        for event in (trace.get("operational") or {}).get("timeline", [])
        if event.get("error_code")
    ]
    return {
        **outcome,
        "case": case["id"],
        "arm": arm,
        "kind": result.get("kind"),
        "gold_turn": gold,
        "offered": offered_ids,
        "offered_groups": len(history.get("candidates", [])),
        "offered_question_bytes": offered_bytes,
        "lexical": [s["acceptance"]["turn_id"] for s in offered if "lexical" in s["origins"]],
        "declared": declared,
        "used": used,
        "working_state_items": len(history.get("state_projection", [])),
        "used_state_items": len(trace.get("input_state_item_ids") or ()),
        "history_ms": entry.get("elapsed_ms"),
        "history_rows": history.get("materialized_rows"),
        "history_payload_bytes": history.get("payload_bytes"),
        "history_trips": history.get("round_trips"),
        "interpretation": trace.get("interpretation_mode"),
        "citation_count": len(citations),
        "citation_scope_mismatch": [
            c["label"] for c in citations if c["document_version_id"] not in versions
        ],
        "history_scope_mismatch": foreign,
        "proof": canonical_body(path / "context.json").get("availability"),
        "phases": usage_by_phase,
        "earliest_failure": failures[0] if failures else None,
        "offline": history_competitors(prefix["turns"], turn_scope, request["question"]),
    }


def median_value(values):
    values = list(values)
    return round(median(values), 3) if values else None


def profile(rows):
    with_gold = [row for row in rows if row.get("gold_turn")]
    actual = [row for row in rows if row.get("offered") is not None]
    scores = {
        name: sum(row["gold_turn"] in (row.get(name) or []) for row in with_gold)
        for name in ("offered", "declared", "used")
    }
    retrieval = {
        name: {
            "hits": sum(row["gold_turn"] in row["offline"][name] for row in with_gold),
            "offered": sum(len(row["offline"][name]) for row in with_gold),
        }
        for name in ("recent2", "recent2_plus_bm25_top2", "all_scoped")
    }
    return {
        "planned": len(rows),
        "statuses": dict(Counter(row["status"] for row in rows)),
        "accepted_kinds": dict(Counter(row["kind"] for row in actual if row["status"] == "ACCEPTED")),
        "gold_rows": len(with_gold),
        "gold_hits": scores,
        "offered_comparable_count": sum(len(row["offered"]) for row in with_gold),
        "declared_comparable_count": sum(len(row["declared"] or []) for row in with_gold),
        "used_comparable_count": sum(len(row["used"]) for row in with_gold),
        "offline": retrieval,
        "history_median_ms": median_value(r["history_ms"] for r in actual if r["history_ms"] is not None),
        "median_rows": median_value(r["history_rows"] for r in actual if r["history_rows"] is not None),
        "median_history_bytes": median_value(
            r["history_payload_bytes"] for r in actual if r["history_payload_bytes"] is not None
        ),
        "trips": dict(Counter(r["history_trips"] for r in actual)),
        "all_wall_median_ms": median_value(r["elapsed_ms"] for r in actual),
        "accepted_citations": sum(r["citation_count"] for r in actual),
        "wrong_scope_history_sources": sum(len(r["history_scope_mismatch"]) for r in actual),
        "wrong_scope_citations": sum(len(r["citation_scope_mismatch"]) for r in actual),
        "strict": sum(row.get("assessment", {}).get("strict", False) for row in rows),
        "necessary": sum(sum(row.get("assessment", {}).get("covered", [])) for row in rows),
        "assessed": sum("assessment" in row for row in rows),
    }


def paired_cost(first, second):
    both = [r for r in zip(first, second, strict=True) if all(x["status"] == "ACCEPTED" for x in r)]
    both_full = [
        pair
        for pair in both
        if all(
            set(row["phases"]) == {"interpretation", "generation"}
            and all(p["tokens"] for p in row["phases"].values())
            for row in pair
        )
    ]
    return {
        "accepted_pairs": len(both),
        "matched_two_phase_accepted_pairs": len(both_full),
        "wall_median_ms": [median_value(pair[i]["elapsed_ms"] for pair in both_full) for i in range(2)],
        "interpretation_input_median": [
            median_value(pair[i]["phases"]["interpretation"]["tokens"]["prompt_tokens"] for pair in both_full)
            for i in range(2)
        ],
        "generation_input_median": [
            median_value(pair[i]["phases"]["generation"]["tokens"]["prompt_tokens"] for pair in both_full)
            for i in range(2)
        ],
        "total_input_median": [
            median_value(
                sum(value["tokens"]["prompt_tokens"] for value in pair[i]["phases"].values())
                for pair in both_full
            )
            for i in range(2)
        ],
        "total_completion_median": [
            median_value(
                sum(value["tokens"]["completion_tokens"] for value in pair[i]["phases"].values())
                for pair in both_full
            )
            for i in range(2)
        ],
    }


def load_journal(root):
    p = root / "campaign-journal.jsonl"
    events = [json.loads(line) for line in p.read_text("utf8").splitlines()] if p.exists() else []
    reserved = {row["call_id"]: row for row in events if row["kind"] == "RESERVED"}
    phases = {row["call_id"]: row for row in events}
    bound = Decimal(0)
    for call, item in phases.items():
        if item["kind"] == "COMPLETED":
            usage = item["usage"]
            bound += maximum_cost(usage["prompt_tokens"], usage["completion_tokens"])
        elif item["kind"] not in {"KNOWN_NOT_SENT"}:
            bound += Decimal(reserved[call]["reserved_yuan"])
    return phases, {
        "reserved": len(reserved),
        "dispatched_events": sum(row["kind"] == "DISPATCHED" for row in events),
        "states": dict(Counter(row["kind"] for row in phases.values())),
        "peak_cache_miss_yuan_upper": str(bound),
        "reserved_yuan": str(sum((Decimal(r["reserved_yuan"]) for r in reserved.values()), Decimal(0))),
    }


def summarize(study_root, assessments):
    spec = read(ROOT / "benchmarks/memory_study_cases.json")
    spec["reserve"] = read(ROOT / "benchmarks/memory_study_reserve.json")["cases"]
    spec["serial"] = read(ROOT / "benchmarks/memory_study_serial.json")["cases"]
    output = {}
    for campaign, (group, arms) in CAMPAIGNS.items():
        root = study_root / campaign
        if not root.is_dir():
            continue
        cases = spec[group]
        if campaign == "candidate-pilot":
            cases = [c for c in cases if c["id"] in {"D01", "D04", "D06", "D07"}]
        if campaign == "browser-proof":
            cases = cases[:1]
        phases, accounting = load_journal(root)
        profiles = {}
        for arm in arms:
            rows = [
                at_position(root, case, arm, phases)
                for case in cases
                if arm != "oracle" or case["gold"] not in {"none", "optional"}
            ]
            for row in rows:
                judgment = assessments.get(campaign, {}).get(row["case"], {}).get(arm)
                if judgment is not None:
                    row["assessment"] = judgment
            profiles[arm] = {"summary": profile(rows), "positions": rows}
        result = {"profiles": profiles, "accounting": accounting}
        if group in {"confirmation", "reserve", "serial"}:
            first, second = (profiles[arm]["positions"] for arm in arms)
            result["matched_cost"] = paired_cost(first, second)
            result["strict_pairs"] = dict(
                Counter(
                    "missing_assessment"
                    if not all("assessment" in r for r in pair)
                    else "win"
                    if pair[1]["assessment"]["strict"] > pair[0]["assessment"]["strict"]
                    else "loss"
                    if pair[1]["assessment"]["strict"] < pair[0]["assessment"]["strict"]
                    else "tie"
                    for pair in zip(first, second, strict=True)
                )
            )
        output[campaign] = result
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.root, read(args.assessment) if args.assessment else {})
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
