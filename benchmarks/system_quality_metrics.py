"""Read actual receipts, mask assessment inputs and aggregate parent-level results.

No inference, rerun, automatic semantic grading or source-authority mutation.
"""

import argparse
import hashlib
import json
import math
import random
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import median

from benchmarks.memory_study import save
from citeweave.costs import maximum_cost
from citeweave.settings import ROOT


def read(path, default=None):
    return json.loads(path.read_bytes()) if path.is_file() else default


def body(path):
    return (read(path, {}) or {}).get("body", {})


def normalized(text):
    return re.sub(r"[^\w]+", " ", text.casefold()).strip()


def source_hits(text, groups):
    text = normalized(text)
    return [all(normalized(n) in text for n in g["needles"]) for g in groups]


def retrieval_metrics(value, groups):
    if not groups:
        return None
    atoms, candidates = value["atoms"], value["candidates"]
    texts = {
        c["child_id"]: " ".join(atoms[e]["text"] for e in c["evidence_ids"] if e in atoms) for c in candidates
    }
    result = {}
    for stage in ("dense", "bm25", "rrf", "bge"):
        ranked = []
        for c in candidates:
            ranks = (
                [h["rank"] for h in c["retrieval"] if h["branch"] == stage]
                if stage in {"dense", "bm25"}
                else [c["rrf_rank"]]
                if stage == "rrf"
                else [c["bge"]["output_rank"]]
                if c.get("bge")
                else []
            )
            if ranks:
                ranked.append((min(ranks), c["child_id"]))
        ranked.sort()
        seen, dcg, first, rows = set(), 0.0, None, []
        for rank, identity in ranked:
            relevant = {i for i, hit in enumerate(source_hits(texts[identity], groups)) if hit}
            novel = relevant - seen
            if novel and first is None:
                first = rank
            # Binary gain per newly useful retrieved unit, with groups deduped.
            if novel and rank <= 10:
                dcg += 1 / math.log2(rank + 1)
            seen.update(relevant)
            rows.append((rank, texts[identity]))
        idcg = sum(1 / math.log2(i + 2) for i in range(min(len(groups), 10)))
        result[stage] = dict(
            recall_at_10=sum(source_hits(" ".join(t for r, t in rows if r <= 10), groups)) / len(groups),
            recall_full=sum(source_hits(" ".join(t for _, t in rows), groups)) / len(groups),
            reciprocal_rank=1 / first if first else 0,
            group_deduplicated_unit_ndcg_at_10=dcg / idcg if idcg else None,
        )
    pack = value.get("pack")
    evidence = json.loads(pack["prompt_json"])["evidence"] if pack else []
    result["pack"] = dict(
        covered=source_hits(" ".join(e["text"] for e in evidence), groups),
        necessary_groups=len(groups),
        serialized_tokens=pack["serialized_tokens"] if pack else None,
    )
    return result


def position(path, roots, *, key, parent, arm, required, question, cohort, groups=()):
    owner = next((r for r in roots if path.is_relative_to(r)), None)
    outcome = read(path / "outcome.json", {})
    status = outcome.get("status", "NOT_RUN")
    result_response = read(path / "result.json", {})
    published = (
        (result_response.get("body") or {}).get("result") if result_response.get("status") == 200 else None
    )
    if status != "ACCEPTED":
        published = None
    trace, context = body(path / "trace.json"), body(path / "context.json")
    run_path = owner / "runs" / str(outcome.get("run_id")) if owner else None
    history = read(run_path / "history.json", {}) if run_path else {}
    phases = read(path / "phase-ledger.json", [])
    usage = [p["usage"] for p in phases if p.get("usage")]
    versions = (read(path / "request.json", {}).get("body") or {}).get("scope", {}).get("version_ids", [])
    citations = (published or {}).get("citations", [])
    retrieval = []
    if run_path:
        retrieval = [dict(path=str(p), **read(p)) for p in sorted((run_path / "retrieval").glob("*.json"))]
    state = read(path / "published-state.json")
    return dict(
        key=key,
        parent_id=parent,
        arm=arm,
        cohort=cohort,
        path=str(path),
        owner=str(owner) if owner else None,
        question=question,
        required=required,
        status=status,
        run_id=outcome.get("run_id"),
        actual_answer=(published or {}).get("text"),
        kind=(published or {}).get("kind"),
        published=bool(published),
        acceptance_id=result_response.get("body", {}).get("acceptance_id"),
        answer_sha256=hashlib.sha256((published or {}).get("text", "").encode("utf8")).hexdigest()
        if published
        else None,
        citation_count=len(citations),
        citation_scope_errors=[c["label"] for c in citations if c["document_version_id"] not in versions],
        elapsed_ms=outcome.get("elapsed_ms"),
        prompt_tokens=sum(u.get("prompt_tokens", 0) for u in usage),
        completion_tokens=sum(u.get("completion_tokens", 0) for u in usage),
        provider_phases=len(phases),
        two_completed_phases=len(usage) == 2,
        history=history,
        context=context,
        trace=trace,
        published_state=state,
        retrieval_metrics=[retrieval_metrics(v, groups) for v in retrieval],
        assessment=None,
    )


def collect(roots):
    from benchmarks.system_quality import frozen_spec

    spec = frozen_spec()
    schedule = read(ROOT / "benchmarks/system_quality_schedule.json")
    cases = {c["id"]: c for c in spec["historical"] + spec["confirmation"]}
    old_groups = {
        "D01": [dict(page=11, needles=["strict", "True", "XPASS", "fail the test suite"])],
        "H08": [dict(page=2, needles=["--warmup 3", "before the actual benchmark"])],
        "I02": [
            dict(
                page=3,
                needles=[
                    "When specifying",
                    "only files or directories matched by those",
                    "options will be deleted",
                ],
            )
        ],
        "I03": [dict(page=3, needles=["without an intermediate shell", "cannot use shell syntax"])],
    }
    rows = []
    primary_roots = [
        r for r in roots if read(r / "service.json", {}).get("retrieval_profile") != "adjacent-ranked-v1"
    ]
    for identity in schedule["historical_real_pairs"] + schedule["new_real_pairs"]:
        case = cases[identity]
        arms = (
            ["A", "B", "C", "D"]
            if identity in schedule["additional_B_C"]
            else ["A", "B", "D"]
            if identity in schedule.get("additional_B", [])
            else ["A", "D"]
        )
        for arm in arms:
            path = next(
                (
                    r / "positions" / identity / arm
                    for r in reversed(primary_roots)
                    if (r / "positions" / identity / arm / "outcome.json").is_file()
                ),
                roots[-1] / "positions" / identity / arm,
            )
            rows.append(
                position(
                    path,
                    roots,
                    key=f"{identity}/{arm}",
                    parent=identity,
                    arm=arm,
                    required=case["required"],
                    question=case["question"],
                    cohort="historical" if identity in schedule["historical_real_pairs"] else "confirmation",
                    groups=case.get("groups", old_groups.get(identity, [])),
                )
            )
    long = spec["long_conversation"]
    for arm in ("A", "D"):
        for index, turn in enumerate(long["turns"], 1):
            relative = Path("live") / long["id"] / arm / f"turn-{index:02}"
            path = next(
                (r / relative for r in roots if (r / relative / "outcome.json").is_file()),
                roots[-1] / relative,
            )
            rows.append(
                position(
                    path,
                    roots,
                    key=f"L01/{arm}/{index:02}",
                    parent="L01",
                    arm=arm,
                    required=turn["required"],
                    question=turn["question"],
                    cohort="fully_live",
                )
            )
    for case in spec["lifecycle_scenarios"]:
        if case["id"] not in schedule["independent_lifecycle"]:
            continue
        for index, question in enumerate(case["turns"], 1):
            relative = Path("lifecycle") / case["id"] / "D" / f"turn-{index:02}"
            path = next(
                (r / relative for r in roots if (r / relative / "outcome.json").is_file()),
                roots[-1] / relative,
            )
            rows.append(
                position(
                    path,
                    roots,
                    key=f"{case['id']}/D/{index:02}",
                    parent=case["id"],
                    arm="D",
                    required=[case["required"][index - 1]],
                    question=question,
                    cohort="lifecycle",
                )
            )
    for root in roots:
        if read(root / "service.json", {}).get("retrieval_profile") != "adjacent-ranked-v1":
            continue
        for identity, arms, cohort in [
            ("I02", ["D"], "retrieval_iteration2_development"),
            ("R01", ["A", "D"], "retrieval_iteration2_confirmation"),
        ]:
            case = cases[identity]
            for arm in arms:
                rows.append(
                    position(
                        root / "positions" / identity / arm,
                        roots,
                        key=f"R2/{identity}/{arm}",
                        parent=identity + "-R2",
                        arm=arm,
                        required=case["required"],
                        question=case["question"],
                        cohort=cohort,
                        groups=case.get("groups", old_groups.get(identity, [])),
                    )
                )
    return rows


def masked_review(rows, out):
    # The mapping is separate from the review, not an independent-rater claim.
    shuffled = list(rows)
    random.Random(20261211).shuffle(shuffled)
    mapping, review = {}, []
    for i, row in enumerate(shuffled, 1):
        identity = f"Q{i:03}"
        mapping[identity] = dict(key=row["key"], answer_sha256=row["answer_sha256"])
        review.append(
            dict(
                id=identity,
                question=row["question"],
                required=row["required"],
                published=row["published"],
                actual_answer=row["actual_answer"],
                kind=row["kind"],
            )
        )
    save(out / "mask-map.private.json", mapping)
    save(out / "masked-review.json", review)
    save(
        out / "assessment-template.json",
        {
            r["id"]: dict(
                covered=[None] * len(r["required"]),
                material_error=None,
                local_citation_support=None,
                note=None,
            )
            for r in review
        },
    )


def summarize(rows, assessments, mapping):
    by_key = {v["key"]: (k, v) for k, v in mapping.items()}
    for row in rows:
        if row["key"] not in by_key:
            continue
        masked, binding = by_key[row["key"]]
        if binding["answer_sha256"] != row["answer_sha256"]:
            raise ValueError("assessment_answer_identity_changed")
        a = assessments.get(masked)
        if a is not None and (
            len(a["covered"]) != len(row["required"])
            or any(type(v) is not bool for v in a["covered"])
            or type(a["material_error"]) is not bool
        ):
            raise ValueError("incomplete_assessment")
        row["assessment"] = a
        row["strict"] = bool(row["published"] and a and all(a["covered"]) and not a["material_error"])
    result = {}
    focal = [r for r in rows if r["cohort"] in {"historical", "confirmation"}]
    for arm in ("A", "B", "C", "D"):
        selected = [r for r in focal if r["arm"] == arm]
        result[arm] = dict(
            planned=len(selected),
            published=sum(r["published"] for r in selected),
            statuses=dict(Counter(r["status"] for r in selected)),
            strict=sum(r.get("strict", False) for r in selected),
            covered=sum(sum((r["assessment"] or {}).get("covered", [])) for r in selected),
            necessary=sum(len(r["required"]) for r in selected),
            assessed=sum(r["assessment"] is not None for r in selected),
            citation_count=sum(r["citation_count"] for r in selected),
            citation_scope_errors=sum(len(r["citation_scope_errors"]) for r in selected),
            actual_prompt_tokens=sum(r["prompt_tokens"] for r in selected),
            actual_completion_tokens=sum(r["completion_tokens"] for r in selected),
        )
    pairs = []
    for parent in sorted({r["parent_id"] for r in focal}):
        arms = {r["arm"]: r for r in focal if r["parent_id"] == parent}
        a, d = arms["A"], arms["D"]
        pairs.append(
            dict(
                parent_id=parent,
                both_published=a["published"] and d["published"],
                a_strict=a.get("strict", False),
                d_strict=d.get("strict", False),
                strict_direction=int(d.get("strict", False)) - int(a.get("strict", False)),
                aspect_delta=sum((d["assessment"] or {}).get("covered", []))
                - sum((a["assessment"] or {}).get("covered", [])),
                publication_delta=int(d["published"]) - int(a["published"]),
            )
        )
    full = [
        (a, d)
        for parent in {r["parent_id"] for r in focal}
        for a in focal
        for d in focal
        if a["parent_id"] == d["parent_id"] == parent
        and a["arm"] == "A"
        and d["arm"] == "D"
        and a["published"]
        and d["published"]
        and a["two_completed_phases"]
        and d["two_completed_phases"]
    ]

    def med(values):
        return median(values) if values else None

    paired = dict(
        two_phase_both_published=len(full),
        median_input=[med([p[i]["prompt_tokens"] for p in full]) for i in (0, 1)],
        median_output=[med([p[i]["completion_tokens"] for p in full]) for i in (0, 1)],
        median_elapsed_ms=[med([p[i]["elapsed_ms"] for p in full]) for i in (0, 1)],
    )
    return dict(profiles=result, pairs=pairs, paired_cost=paired, rows=rows)


def budget_summary(roots):
    reserved, upper, states, calls = Decimal(0), Decimal(0), Counter(), 0
    for root in roots:
        journal = root / "campaign-journal.jsonl"
        if not journal.exists():
            continue
        entries = [json.loads(line) for line in journal.read_text("utf8").splitlines()]
        latest = {e["call_id"]: e for e in entries}
        reservations = [e for e in entries if e["kind"] == "RESERVED"]
        for entry in reservations:
            terminal = latest[entry["call_id"]]
            reserve = Decimal(entry["reserved_yuan"])
            reserved += reserve
            calls += 1
            states[terminal["kind"]] += 1
            usage = terminal.get("usage")
            upper += maximum_cost(usage["prompt_tokens"], usage["completion_tokens"]) if usage else reserve
    if calls > 300 or reserved > Decimal(10):
        raise ValueError("cumulative_owner_budget_exceeded")
    return dict(
        requests=calls,
        reserved_yuan=str(reserved),
        peak_known_usage_plus_unknown_bound_yuan=str(upper),
        states=dict(states),
        billed_charge="UNAVAILABLE",
        cumulative_limits_verified=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roots", nargs="+", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--assessment", type=Path)
    args = parser.parse_args()
    roots = [p.resolve() for p in args.roots]
    args.out.mkdir(parents=True, exist_ok=True)
    rows = collect(roots)
    if args.assessment is None:
        masked_review(rows, args.out)
        save(args.out / "unassessed-records.json", rows)
    else:
        result = summarize(rows, read(args.assessment), read(args.out / "mask-map.private.json"))
        result["budget"] = budget_summary(roots)
        save(args.out / "metrics.json", result)


if __name__ == "__main__":
    main()
