"""Provider-free readout of frozen live Memory trajectories and old S05 scores."""

import argparse
from decimal import Decimal
from pathlib import Path

from benchmarks import memory_study as base
from benchmarks import system_quality_metrics as metrics
from benchmarks.system_quality_audit import cohort, source_audit
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, exposure, response_proven
from citeweave.settings import ROOT


def collect(root):
    spec = base.read(root / "frozen-manifest.json")["memory_replacement"]
    ledger = SettledCampaignBudget(root, RecoveryCampaignGrant.model_validate(base.read(root / "grant.json")))
    journal = ledger.evidence()
    ledger.check_unresolved(journal)
    rows = []
    for case in spec["cases"]:
        for n, question in enumerate(case["turns"], 1):
            path = root / "lifecycle" / case["id"] / "M" / f"turn-{n:02}"
            row = metrics.position(
                path,
                [root],
                key=f"{case['id']}/M/{n:02}",
                parent=case["id"],
                arm="M",
                question=question,
                required=case["required"][n - 1],
                cohort="development"
                if case["id"] == "MR01"
                else "ordinary_protection"
                if case["id"] == "MT02"
                else "first_use_bilingual",
            )
            row["published_state_sha256"] = (
                base.sha((path / "published-state.json").read_bytes())
                if (path / "published-state.json").exists()
                else None
            )
            row["context_sha256"] = (
                base.sha((path / "context.json").read_bytes()) if (path / "context.json").exists() else None
            )
            native = []
            for reservation in journal:
                if reservation["kind"] != "RESERVED" or reservation["task_id"] != row["run_id"]:
                    continue
                folder = root / "runs" / row["run_id"] / "provider" / reservation["call_id"]
                request = base.read(folder / "request.json")
                if request["max_tokens"] != 2048:
                    continue
                terminal = next(r for r in reversed(journal) if r["call_id"] == reservation["call_id"])
                if terminal["kind"] != "COMPLETED" or not response_proven(
                    folder / "output.txt", terminal["response_sha256"]
                ):
                    raise ValueError("actual_interpreter_response_identity_required")
                native.append(
                    dict(
                        request_sha256=reservation["request_sha256"],
                        response_sha256=terminal["response_sha256"],
                        actual_response=base.read(folder / "output.txt"),
                    )
                )
            row["native_interpreter_responses"] = native
            rows.append(row)
    return rows, journal, ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    rows, journal, ledger = collect(root)
    if args.assessment is None:
        base.save(args.out / "actual-answers.json", rows)
        base.save(
            args.out / "assessment-template.json",
            {
                r["key"]: dict(
                    answer_sha256=r["answer_sha256"],
                    published_state_sha256=r["published_state_sha256"],
                    context_sha256=r["context_sha256"],
                    covered=[None] * len(r["required"]),
                    material_error=None,
                    reason="",
                )
                for r in rows
            },
        )
        print("Actual answers and hash-bound assessment template saved; no model calls.")
        return
    assessments = base.read(args.assessment)
    if set(assessments) != {r["key"] for r in rows}:
        raise ValueError("full_planned_memory_denominator_required")
    for row in rows:
        assessment = assessments[row["key"]]
        if (
            any(
                assessment[k] != row[k] for k in ("answer_sha256", "published_state_sha256", "context_sha256")
            )
            or len(assessment["covered"]) != len(row["required"])
            or any(type(v) is not bool for v in assessment["covered"])
            or type(assessment["material_error"]) is not bool
            or (not row["published"] and any(assessment["covered"]))
        ):
            raise ValueError("memory_assessment_identity_or_rubric_mismatch")
        row["assessment"] = assessment
        row["strict"] = bool(
            row["published"] and all(assessment["covered"]) and not assessment["material_error"]
        )
    old_metrics = base.read(ROOT / ".runtime/quality-assessment/metrics.json")
    old = [r for r in old_metrics["rows"] if r["parent_id"] == "S05"]
    if len(old) != 3:
        raise ValueError("retained_original_S05_score_required")
    for row in old:
        actual = metrics.body(Path(row["path"]) / "result.json").get("result", {})
        checksum = base.sha(actual["text"].encode("utf8")) if actual else None
        if checksum != row["answer_sha256"]:
            raise ValueError("retained_original_answer_identity")
    reservations = [r for r in journal if r["kind"] == "RESERVED"]
    held = exposure(root, journal, reservations)
    authority = base.read(root / "settlement-authority.json")
    shared = Decimal(authority["prior_shared_peak_yuan"]) + held
    limit = authority["maximum_new_calls"]
    if (
        len(reservations) > limit
        or held > Decimal(authority["maximum_new_peak_exposure_yuan"])
        or shared > Decimal("1.50")
    ):
        raise ValueError("approved_memory_budget_exceeded")
    development = [r for r in rows if r["parent_id"] == "MR01"]
    old_cover = sum(sum(r["assessment"]["covered"]) for r in old)
    original_criteria = (
        [
            development[0]["assessment"]["covered"][0],
            *[all(r["assessment"]["covered"]) for r in development[1:]],
        ]
        if development
        else []
    )
    physical = source_audit(rows, args.corpus)
    cohorts = {
        name: cohort([r for r in rows if r["cohort"] == name]) for name in sorted({r["cohort"] for r in rows})
    }
    result = dict(
        status="GOAL_ACTIVE_NOT_COMPLETE; RETAIN_MEMORY_CANDIDATE_OPT_IN_ONLY",
        scorer="Implementer open assessment, not independent/blind; frozen aspects; missing publication is failure",
        rows=rows,
        cohorts=cohorts,
        all_parents=cohort(rows),
        retained_S05_development_comparison=dict(
            original_criteria=base.read(ROOT / "benchmarks/system_quality_followup.json")["case"]["required"],
            old_required=old_cover,
            new_required=sum(original_criteria),
            denominator=3,
            old_parent_strict=all(r["strict"] for r in old),
            new_parent_strict=all(original_criteria),
            old_actual_rows=old,
            limitation="Exposed historical development reference, not a new simultaneous A/B; no confirmation success follows",
        )
        if development
        else None,
        physical_citations=physical,
        budget=dict(
            new_requests=len(reservations),
            maximum_new_requests=limit,
            unused_request_slots=limit - len(reservations),
            new_peak_safe_yuan=str(held),
            shared_requests=authority["prior_shared_calls"] + len(reservations),
            shared_peak_safe_yuan=str(shared),
            shared_fee_ceiling="1.50",
            lifetime_requests=authority["prior_calls"] + len(reservations),
            lifetime_peak_safe_yuan=str(Decimal(authority["prior_peak_usage_yuan"]) + held),
            all_external_states=ledger._states(journal),
            no_unknown_request_resent=True,
        ),
        limitations=[
            "Original20-round chains still fail; no new long-chain PASS",
            "No real withdrawal confirmation in this batch",
            *(
                [
                    "MR02 conflicts by inheriting the replaced True value; no retrieval or Writer runs",
                    "Native replace intent is not accepted state; failed action gets no credit",
                ]
                if development
                else [
                    "One fresh bilingual trajectory and one exposed ordinary control; no population or long-chain claim",
                    "Prior MR02 failure remains unchanged; new raw state-use declarations are measured separately",
                ]
            ),
            "Independent Evidence candidate and original stable defaults remain unchanged",
        ],
    )
    base.save(args.out / "readout.json", result)
    lines = [
        "# Actual Memory replacement study",
        "",
        result["status"],
        "",
        result["scorer"],
        "",
        "| Parent | Design | Published | Strict parent | Necessary aspects |",
        "|---|---|---:|---:|---:|",
    ]
    for name, group in cohorts.items():
        value = group["M"]
        lines.append(
            f"| {name} | independent empty conversation | {value['published']}/{value['positions']} | {value['strict_parents']}/{value['parents']} | {value['covered']}/{value['necessary']} |"
        )
    lines += [
        "",
        "Original S05 frozen criteria remain unchanged: historical1/3 to current3/3; exposed development only."
        if development
        else "Fresh expressions use a new native role contract; prior failed outputs are unchanged and not rescored.",
        "",
        "## Exact actual turns",
        "",
    ]
    for row in rows:
        lines += [
            f"### {row['key']} · {row['status']}",
            "",
            row["question"],
            "",
            row["actual_answer"] or "MISSING/UNPUBLISHED: zero quality credit",
            "",
            row["assessment"]["reason"],
            "",
            f"Run `{row['run_id']}`; Acceptance `{row['acceptance_id']}`.",
            "",
        ]
    lines += [
        "## Unresolved limits",
        "",
        *["- " + text for text in result["limitations"]],
        "",
        "Adjacent readout.json retains actual native operations, contexts, traces, state/answer hashes, original assessments, source checks and cost denominators.",
        "",
    ]
    (args.out / "readout.md").write_text("\n".join(lines), encoding="utf8")
    print(dict(cohorts=cohorts, physical=physical, budget=result["budget"]))


if __name__ == "__main__":
    main()
