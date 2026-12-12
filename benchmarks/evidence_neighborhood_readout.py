"""Provider-free, hash-bound readout for the frozen independent Evidence study.

Assessments remain human supplied. The fixed-Interpreter pair is never pooled
into the fully autonomous cohort; missing publication receives no content credit.
"""

import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import median

from benchmarks import memory_study as base
from benchmarks import system_quality_metrics as metrics
from benchmarks.evidence_neighborhood import spec
from benchmarks.system_quality_audit import cohort, source_audit
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, exposure
from citeweave.settings import ROOT


def collect(root):
    first = ROOT / ".runtime/evidence-neighborhood-20261212"
    cases = {c["id"]: c for c in spec()["micro_cases"]}
    rows = []
    for identity in ("ASY03", "ASY01", "ASY04", "ASY05"):
        for arm in ("T", "U"):
            owner = first if identity == "ASY03" or (identity, arm) == ("ASY01", "U") else root
            path = owner / "positions" / identity / arm
            case = cases[identity]
            row = metrics.position(
                path,
                [first, root],
                key=f"{identity}/{arm}",
                parent=identity,
                arm=arm,
                question=case["question"],
                required=case["required"],
                groups=case["groups"],
                cohort="development" if identity in {"ASY01", "ASY03"} else "confirmation",
            )
            run = metrics.body(path / "run.json")
            row["durable_elapsed_ms"] = (
                round(
                    (
                        datetime.fromisoformat(run["completed_at"])
                        - datetime.fromisoformat(run["created_at"])
                    ).total_seconds()
                    * 1000,
                    3,
                )
                if run.get("created_at") and run.get("completed_at")
                else None
            )
            row["comparison"] = "fixed_actual_interpreter" if identity == "ASY05" else "fully_autonomous"
            folder = owner / "runs" / str(row["run_id"])
            row["exact_interpreter_control"] = metrics.read(folder / "exact-interpreter-control.json")
            row["effective_profile"] = metrics.read(folder / "effective-profile.json")
            row["phase_usage"] = [
                dict(phase=p["phase"], state=p["state"], usage=p.get("usage"))
                for p in base.read(path / "phase-ledger.json")
            ]
            row["receipt_sha256"] = {
                str(p.relative_to(owner)): base.sha(p.read_bytes())
                for p in [
                    *(path / name for name in ("outcome.json", "result.json", "trace.json", "context.json")),
                    *(folder / "retrieval").glob("*.json"),
                ]
                if p.is_file()
            }
            rows.append(row)
    return rows


def resources(rows):
    return {
        arm: dict(
            planned_positions=len(selected),
            real_provider_phases=sum(r["provider_phases"] for r in selected),
            actual_input_tokens=sum(r["prompt_tokens"] for r in selected),
            actual_output_tokens=sum(r["completion_tokens"] for r in selected),
            median_durable_elapsed_ms=median(r["durable_elapsed_ms"] for r in selected),
            missing_results=sum(not r["published"] for r in selected),
            definition="All planned positions, including unpublished; fixed-Interpreter source cost is not charged twice",
        )
        for arm in ("T", "U")
        if (selected := [r for r in rows if r["arm"] == arm])
    }


def pair(rows, identity):
    selected = {r["arm"]: r for r in rows if r["parent_id"] == identity}
    t, u = selected["T"], selected["U"]

    def retrieval(row):
        path = Path(row["owner"]) / "runs" / row["run_id"] / "retrieval/01.json"
        return base.read(path)

    tv, uv = retrieval(t), retrieval(u)
    tids = {s["evidence_id"] for s in tv["pack"]["spans"]}
    uids = {s["evidence_id"] for s in uv["pack"]["spans"]}
    return dict(
        parent_id=identity,
        comparison=t["comparison"],
        both_published=t["published"] and u["published"],
        strict_delta=int(u["strict"]) - int(t["strict"]),
        necessary_delta=sum(u["assessment"]["covered"]) - sum(t["assessment"]["covered"]),
        publication_delta=int(u["published"]) - int(t["published"]),
        query_equal=tv["query"] == uv["query"],
        full_rank_order_equal=tv["ordered"] == uv["ordered"],
        original_seeds_equal=tv["pack"]["seed_child_ids"] == uv["pack"]["seed_child_ids"],
        original_pack_members_retained=tids <= uids,
        pack_tokens=[tv["pack"]["serialized_tokens"], uv["pack"]["serialized_tokens"]],
        pack_members=[len(tids), len(uids)],
        content_vs_publication="Content gains are separate from refusal protocol and missing publication",
    )


def budget(root):
    roots = [
        ROOT / ".runtime/evidence-micro-20261212",
        ROOT / ".runtime/evidence-neighborhood-20261212",
        ROOT / ".runtime/evidence-neighborhood-resume-20261212",
        root,
    ]
    phases = []
    for phase in roots:
        grant = RecoveryCampaignGrant.model_validate(base.read(phase / "grant.json"))
        ledger = SettledCampaignBudget(phase, grant)
        rows = ledger.evidence()  # Verify append-only hash chain.
        ledger.check_unresolved(rows)  # Reprove narrow terminal receipts, never redispatch.
        reservations = [r for r in rows if r["kind"] == "RESERVED"]
        states = ledger._states(rows)
        phases.append(
            dict(
                root=str(phase),
                reservations=len(reservations),
                states=dict(Counter(states.values())),
                safe_peak_yuan=str(exposure(phase, rows, reservations)),
                journal_sha256=base.sha((phase / "campaign-journal.jsonl").read_bytes()),
            )
        )
    calls = sum(p["reservations"] for p in phases)
    safe = sum(Decimal(p["safe_peak_yuan"]) for p in phases)
    if calls > 40 or safe > Decimal("1.50"):
        raise ValueError("shared_phase_authorization_exceeded")
    return dict(
        phases=phases,
        shared_reservations=calls,
        shared_peak_safe_yuan=str(safe),
        lifetime_reservations=150 + calls,
        lifetime_peak_safe_yuan=str(Decimal("2.019970") + safe),
        remaining_authorized_requests=40 - calls,
        unused_fee_headroom_is_not_request_authorization=True,
        cost_basis="Peak/cache-miss actual usage only after proof; rejected length and known-not-sent retain full holds; not an invoice",
    )


def assess(rows, assessments):
    if set(assessments) != {r["key"] for r in rows}:
        raise ValueError("assessment_complete_planned_denominator_required")
    for row in rows:
        value = assessments[row["key"]]
        if value["answer_sha256"] != row["answer_sha256"] or (
            len(value["covered"]) != len(row["required"])
            or any(type(v) is not bool for v in value["covered"])
            or type(value["material_error"]) is not bool
            or (not row["published"] and any(value["covered"]))
        ):
            raise ValueError("assessment_identity_or_rubric_mismatch")
        row["assessment"] = value
        row["strict"] = bool(row["published"] and all(value["covered"]) and not value["material_error"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = collect(args.root.resolve())
    if args.assessment is None:
        base.save(
            args.out / "assessment-template.json",
            {
                r["key"]: dict(
                    answer_sha256=r["answer_sha256"],
                    covered=[None] * len(r["required"]),
                    material_error=None,
                    reason="",
                )
                for r in rows
            },
        )
        base.save(args.out / "actual-answers.json", rows)
        print("Assessment template and actual answers saved; no scoring or model calls.")
        return
    assess(rows, base.read(args.assessment))
    pairs = [pair(rows, identity) for identity in ("ASY03", "ASY01", "ASY04", "ASY05")]
    both = {p["parent_id"] for p in pairs if p["both_published"]}
    result = dict(
        status="ACTIVE_GOAL_NOT_COMPLETE; RETAIN_INDEPENDENT_OPT_IN; STABLE_DEFAULT_UNCHANGED",
        scorer="Implementing assistant, open identities, not independent or blind; frozen aspects with conservative missing credit",
        exposure="Two first-use questions from one already exposed document; no source-domain generalization claim",
        rows=rows,
        pairs=pairs,
        paired_directions={
            "strict_wins": sum(p["strict_delta"] > 0 for p in pairs),
            "strict_ties": sum(p["strict_delta"] == 0 for p in pairs),
            "strict_losses": sum(p["strict_delta"] < 0 for p in pairs),
            "aspect_wins": sum(p["necessary_delta"] > 0 for p in pairs),
            "aspect_ties": sum(p["necessary_delta"] == 0 for p in pairs),
            "aspect_losses": sum(p["necessary_delta"] < 0 for p in pairs),
            "publication_losses": sum(p["publication_delta"] < 0 for p in pairs),
            "mixed_design_warning": "One fixed actual Interpreter pair; use separate cohorts below for autonomous claims",
        },
        resources={
            "autonomous": resources([r for r in rows if r["comparison"] == "fully_autonomous"]),
            "fixed_actual_interpreter": resources(
                [r for r in rows if r["comparison"] == "fixed_actual_interpreter"]
            ),
        },
        retrieval_metric_definitions={
            "source_groups": "Pre-output frozen original-text needle groups; lexical diagnostic, not semantic relevance judgments",
            "recall_at_10_and_full": "Group completion in concatenated retrieved units; can require multiple units",
            "mrr_and_group_unit_ndcg_at_10": "Credit only a single retrieved child containing a complete group; groups deduped; zero can coexist with joint recall",
            "pack_coverage": "Necessary original-text group completion in the actual serialized Writer Pack",
            "strict": "Manual contextual-answer aspects plus publication and no material error; never inferred from source coverage",
        },
        cohorts={
            "development": cohort([r for r in rows if r["cohort"] == "development"]),
            "autonomous_all": cohort([r for r in rows if r["comparison"] == "fully_autonomous"]),
            "first_use_autonomous": cohort([r for r in rows if r["parent_id"] == "ASY04"]),
            "first_use_fixed_interpreter": cohort([r for r in rows if r["parent_id"] == "ASY05"]),
            "both_published_conditional_mixed_design": cohort([r for r in rows if r["parent_id"] in both]),
        },
        physical_citations=source_audit(rows, args.corpus),
        budget=budget(args.root.resolve()),
    )
    base.save(args.out / "readout.json", result)
    lines = [
        "# Independent Evidence study: actual product readout",
        "",
        result["status"],
        "",
        result["scorer"],
        "",
        "| Case | Design | T Strict / aspects / published | U Strict / aspects / published | Pack tokens |",
        "|---|---|---|---|---|",
    ]
    for p in pairs:
        positions = {r["arm"]: r for r in rows if r["parent_id"] == p["parent_id"]}

        def cell(arm):
            r = positions[arm]
            return (
                f"{r['strict']} / {sum(r['assessment']['covered'])}/{len(r['required'])} / {r['published']}"
            )

        lines.append(
            f"| {p['parent_id']} | {p['comparison']} | {cell('T')} | {cell('U')} | {p['pack_tokens']} |"
        )
    lines += ["", result["exposure"], "", "## Exact actual questions and answers", ""]
    for row in rows:
        lines += [
            f"### {row['key']} · {row['status']}",
            "",
            row["question"],
            "",
            row["actual_answer"] or "MISSING/UNPUBLISHED: no content credit",
            "",
            row["assessment"]["reason"],
            "",
            f"Run `{row['run_id']}`; Acceptance `{row['acceptance_id']}`; answer SHA `{row['answer_sha256']}`.",
            "",
        ]
    lines += [
        "## Full metrics and source checks",
        "",
        "See adjacent readout.json for full denominators, actual contexts, traces, physical audit, usage and budget proofs.",
        "",
    ]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "readout.md").write_text("\n".join(lines), encoding="utf8")
    print(
        {"cohorts": result["cohorts"], "physical": result["physical_citations"], "budget": result["budget"]}
    )


if __name__ == "__main__":
    main()
