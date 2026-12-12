"""Exact product receipts, complete denominators and hash-bound manual grading.

No model calls, automatic semantic score, missing-result credit or state mutation.
"""

import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path

from benchmarks import memory_study as base
from benchmarks import system_quality_metrics as metrics
from benchmarks.system_quality_audit import cohort, retrieval, source_audit
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, exposure
from citeweave.settings import ROOT


def collect():
    roots = {
        name: ROOT / ".runtime" / name
        for name in (
            "product-reference-ready-20261212",
            "product-candidate-ready-20261212",
            "product-reference-final-20261212",
            "product-candidate-final-20261212",
        )
    }
    spec = base.read(ROOT / "benchmarks/product_candidate_validation.json")
    async_case = next(
        c
        for c in base.read(ROOT / "benchmarks/evidence_neighborhood_cases.json")["cases"]
        if c["id"] == "ASY04"
    )
    plans = []
    for case in spec["screening"]:
        for arm, name in (
            ("A", "product-reference-ready-20261212"),
            ("D", "product-candidate-ready-20261212"),
        ):
            plans.append((case, arm, roots[name], "screening"))
    plans.append(
        (spec["long_conversation"], "D", roots["product-candidate-final-20261212"], "long_confirmation")
    )
    for arm, name in (("A", "product-reference-final-20261212"), ("D", "product-candidate-final-20261212")):
        plans.append((spec["heldout"], arm, roots[name], "frozen_transfer"))
    for case in base.read(ROOT / "benchmarks/product_crossdomain_cases.json")["cases"]:
        for arm, name in (
            ("A", "product-reference-final-20261212"),
            ("D", "product-candidate-final-20261212"),
        ):
            plans.append((case, arm, roots[name], "crossdomain_confirmation"))
    browser = ROOT / "benchmarks/product_browser_case.json"
    if browser.exists():
        plans.append(
            (base.read(browser), "D", roots["product-candidate-final-20261212"], "browser_crossdomain_use")
        )
    repair = roots["product-candidate-final-20261212"] / "validation/PC01-repair/turn-06"
    rows = []
    for case, arm, root, group in plans:
        for n, turn in enumerate(case.get("turns") or [case], 1):
            row = metrics.position(
                root / "validation" / case["id"] / f"turn-{n:02}",
                list(roots.values()),
                key=f"{case['id']}/{arm}/{n:02}",
                parent=case["id"],
                arm=arm,
                question=turn["question"],
                required=turn["required"],
                cohort=group,
                groups=async_case["groups"] if case["id"] == "PC01" and n == 2 else case.get("groups", ()),
            )
            row["evidence_groups"] = (
                async_case["groups"] if case["id"] == "PC01" and n == 2 else case.get("groups", ())
            )
            rows.append(row)
    if (repair / "outcome.json").exists():
        turn = spec["screening"][0]["turns"][5]
        rows.append(
            metrics.position(
                repair,
                list(roots.values()),
                key="PC01-repair/D/06",
                parent="PC01-repair",
                arm="D",
                question=turn["question"],
                required=turn["required"],
                cohort="exposed_followup_not_replacement_of_failed_score",
            )
        )
    for row in rows:
        path = Path(row["path"])
        row["state_sha256"] = (
            base.sha((path / "published-state.json").read_bytes())
            if (path / "published-state.json").exists()
            else None
        )
        row["context_sha256"] = (
            base.sha((path / "context.json").read_bytes()) if (path / "context.json").exists() else None
        )
        row["elapsed_ms"] = metrics.read(path / "submission.json", {}).get("elapsed_ms")
        if row["elapsed_ms"] is None:
            from datetime import datetime

            run = metrics.body(path / "run.json")
            if run.get("completed_at") and run.get("created_at"):
                row["elapsed_ms"] = (
                    datetime.fromisoformat(run["completed_at"]) - datetime.fromisoformat(run["created_at"])
                ).total_seconds() * 1000
        row["native_interpreter"] = []
        if row["run_id"]:
            folder = Path(row["owner"]) / "runs" / row["run_id"]
            for request in sorted((folder / "provider").glob("*/request.json")):
                wire = base.read(request)
                if wire["max_tokens"] == 2048 and request.with_name("output.txt").exists():
                    row["native_interpreter"].append(
                        dict(
                            request_sha256=base.sha(request.read_bytes()),
                            response_sha256=base.sha(request.with_name("output.txt").read_bytes()),
                            actual_response=base.read(request.with_name("output.txt")),
                        )
                    )
    return rows, roots


def retrieval_diagnostics(rows):
    result = retrieval(rows)
    for arm, summary in result.items():
        selected = [r for r in rows if r["arm"] == arm]
        summary["gold_scored_retrieval_records"] = summary.pop("actual_retrieval_records")
        summary["actual_retrieval_records"] = sum(bool(r["retrieval_metrics"]) for r in selected)
        summary["positions_without_frozen_evidence_groups"] = sum(
            not r.get("evidence_groups") for r in selected
        )
        summary["missing_retrieval_records"] = sum(not r["retrieval_metrics"] for r in selected)
        summary["rank_metric_unit"] = (
            "Complete frozen multi-marker evidence group in a single child. Zero MRR/nDCG does not mean no partial or joint recall; Recall@K combines the ranked prefix. Do not infer answer gains."
        )
    return result


def budgets(roots):
    output = []
    for root in roots.values():
        if not (root / "grant.json").exists():
            continue
        journal = SettledCampaignBudget(
            root, RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
        )
        rows = journal.evidence()
        journal.check_unresolved(rows)
        reserved = [r for r in rows if r["kind"] == "RESERVED"]
        output.append(
            dict(
                root=str(root),
                calls=len(reserved),
                peak_safe_yuan=str(exposure(root, rows, reserved)),
                states=dict(Counter(journal._states(rows).values())),
                grant_call_ceiling=journal.grant.rag_calls,
                grant_fee_ceiling=str(journal.grant.max_yuan),
            )
        )
    for arm, fragment, limit, fee in (
        ("A", "reference", 18, Decimal("0.45")),
        ("D", "candidate", 58, Decimal("1.45")),
    ):
        selected = [r for r in output if fragment in Path(r["root"]).name]
        if (
            sum(r["calls"] for r in selected) > limit
            or sum((Decimal(r["peak_safe_yuan"]) for r in selected), Decimal(0)) > fee
        ):
            raise ValueError("final_arm_authorization_exceeded")
    calls = sum(r["calls"] for r in output)
    safe = sum((Decimal(r["peak_safe_yuan"]) for r in output), Decimal(0))
    if calls > 76 or safe > Decimal("1.90"):
        raise ValueError("final_batch_authorization_exceeded")
    return dict(
        roots=output,
        calls=calls,
        peak_safe_yuan=str(safe),
        lifetime_calls=207 + calls,
        lifetime_peak_safe_yuan=str(Decimal("2.875884") + safe),
        actual_charge="UNAVAILABLE; completed peak usage plus full non-completed holds",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(ROOT / ".runtime"):
        raise ValueError("ignored_readout_required")
    rows, roots = collect()
    if args.assessment is None:
        base.save(args.out / "actual-answers.json", rows)
        metrics.masked_review(rows, args.out)
        base.save(
            args.out / "assessment-template.json",
            {
                r["key"]: dict(
                    answer_sha256=r["answer_sha256"],
                    state_sha256=r["state_sha256"],
                    context_sha256=r["context_sha256"],
                    covered=[None] * len(r["required"]),
                    material_error=None,
                    semantic_citation_support=None,
                    note="",
                )
                for r in rows
            },
        )
        print("ACTUAL_RECEIPTS_AND_TEMPLATE", len(rows), "NO_MODEL_CALLS")
        return
    assessment = base.read(args.assessment)
    if set(assessment) != {r["key"] for r in rows}:
        raise ValueError("complete_planned_assessment_required")
    for row in rows:
        a = assessment[row["key"]]
        if (
            any(a[k] != row[k] for k in ("answer_sha256", "state_sha256", "context_sha256"))
            or len(a["covered"]) != len(row["required"])
            or any(type(v) is not bool for v in a["covered"])
            or type(a["material_error"]) is not bool
            or not row["published"]
            and any(a["covered"])
        ):
            raise ValueError("assessment_identity_or_missing_credit")
        row["assessment"] = a
        row["strict"] = row["published"] and all(a["covered"]) and not a["material_error"]
    paired = []
    for parent in ("PC01", "F02", "R08", "R05", "F05"):
        old = [r for r in rows if r["parent_id"] == parent and r["arm"] == "A"]
        new = [r for r in rows if r["parent_id"] == parent and r["arm"] == "D"]
        paired.append(
            dict(
                parent=parent,
                complete_parent_strict=[all(r["strict"] for r in old), all(r["strict"] for r in new)],
                both_published_positions=sum(
                    a["published"] and d["published"] for a, d in zip(old, new, strict=True)
                ),
                full_positions_per_arm=len(old),
                aspect_delta=sum(sum(r["assessment"]["covered"]) for r in new)
                - sum(sum(r["assessment"]["covered"]) for r in old),
                publication_delta=sum(r["published"] for r in new) - sum(r["published"] for r in old),
                both_published_aspect_delta=sum(
                    sum(d["assessment"]["covered"]) - sum(a["assessment"]["covered"])
                    for a, d in zip(old, new, strict=True)
                    if a["published"] and d["published"]
                ),
            )
        )
    result = dict(
        status="PRODUCT_RESULTS_NOT_AUTOMATIC_GOAL_COMPLETION_OR_DEFAULT_PROMOTION",
        scorer="Implementer; masked content export available, identities known during state diagnosis; not independent blind judging",
        cohorts={
            c: cohort([r for r in rows if r["cohort"] == c]) for c in sorted({r["cohort"] for r in rows})
        },
        pairs=paired,
        retrieval=retrieval_diagnostics(rows),
        budget=budgets(roots),
        physical_citations=source_audit(rows, args.corpus) if args.corpus else None,
        rows=rows,
        limitations=[
            "Related turns are one parent; exposed repair does not replace original failure",
            "Missing and unpublished remain incorrect in complete denominator",
            "Publication-only wins are not claimed as content causality",
            "One long candidate trajectory has historical baseline references, not a newly rerun long-pair control",
            "Four small source families are not broad technical-domain generalization",
        ],
    )
    base.save(args.out / "readout.json", result)
    lines = [
        "# Actual integrated product results",
        "",
        result["scorer"],
        "",
        f"Budget: {result['budget']['calls']}/76 requests; peak-safe CNY{result['budget']['peak_safe_yuan']}/1.90.",
        "",
    ]
    for row in rows:
        lines += [
            f"## {row['key']} · {row['status']} · Strict {row['strict']}",
            "",
            row["question"],
            "",
            row["actual_answer"] or "NO PUBLISHED ANSWER",
            "",
            f"Required: {row['assessment']['covered']}; {row['assessment']['note']}",
            "",
        ]
    (args.out / "readout.md").write_text("\n".join(lines), encoding="utf-8")
    print("PRODUCT_READOUT", len(rows), "BUDGET", result["budget"]["calls"], "NO_MODEL_CALLS")


if __name__ == "__main__":
    main()
