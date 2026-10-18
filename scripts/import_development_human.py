"""Import actual Owner-attested nonblind Development submissions without rewriting runs."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from real_e2e_environment import load
from review_canonical_stream import load_review_packet
from verify_release_quality_review import sha, verify

from citeweave.evaluation.foundation.contracts import ArtifactRef, canonical, digest
from citeweave.evaluation.foundation.development_human import (
    DevelopmentHumanSubmission,
    development_result,
)
from citeweave.evaluation.foundation.hybrid import ReviewPlan
from citeweave.settings import ROOT

EDITABLE = {"decision", "custom_status", "comment", "reviewer_id", "reviewed_at"}


def cohort_metrics(records, imported):
    """Report each actual execution separately; missing Human remains in its denominator."""
    groups = {}
    for record in records.values():
        groups.setdefault(record["execution_name"], []).append(record)
    result = {}
    for name, rows in groups.items():
        main = [r for r in rows if r["planned"]["execution_class"] != "SOURCE_VERSION_GOVERNANCE"]
        human = [imported[r["position_id"]] for r in main if r["position_id"] in imported]
        submitted_complete = len(human) == len(main) and bool(main)
        complete = submitted_complete and all(h["task_pass"] is not None for h in human)
        unscorable = sum(h.get("unscorable_aspect_count", 0) for h in human)
        aspect_denominator = sum(len(r["required_aspects"]) for r in main)
        support_denominator = sum(h["critical_support_denominator"] for h in human)
        support_pass = sum(h["critical_support_pass"] for h in human)
        roles_complete = submitted_complete and all(not h["claim_roles_incomplete"] for h in human)
        severity_complete = complete and all(h["severe_errors"] is not None for h in human)
        by_type = {}
        for kind in {r["task_kind"] for r in main}:
            subset = [r for r in main if r["task_kind"] == kind]
            by_type[kind] = dict(
                planned=len(subset),
                submitted=sum(r["position_id"] in imported for r in subset),
                observed_complete_pass=sum(
                    imported[r["position_id"]]["task_pass"] is True
                    for r in subset
                    if r["position_id"] in imported
                ),
            )
        result[name] = dict(
            status="ACTUAL_HUMAN_ALL_PLANNED_SUBMITTED"
            if complete
            else "HUMAN_PENDING"
            if not human
            else "HUMAN_PARTIAL_PENDING",
            fixed33_scope=len(main) == 32 and len(rows) == 33,
            main_task_denominator=len(main),
            submitted_main=len(human),
            observed_task_pass=sum(h["task_pass"] is True for h in human),
            task_success_rate=sum(h["task_pass"] is True for h in human) / len(main) if complete else None,
            aspect_denominator=aspect_denominator,
            unscorable_required_aspects=unscorable,
            unresolved_submitted_tasks=sum(h["task_pass"] is None for h in human),
            observed_aspect_pass=sum(h["aspect_pass"] for h in human),
            aspect_coverage=sum(h["aspect_pass"] for h in human) / aspect_denominator
            if submitted_complete and not unscorable and aspect_denominator
            else None,
            critical_support_rate=support_pass / support_denominator
            if roles_complete and support_denominator
            else None,
            observed_critical_support_pass=support_pass,
            observed_critical_support_denominator=support_denominator,
            critical_role_assessment_complete=roles_complete,
            observed_critical_support_missing=sum(h["critical_support_missing"] for h in human),
            blocking_severe_error_count=sum(h["severe_errors"] for h in human) if severity_complete else None,
            runtime_success=sum(bool(r["actual"].get("accepted")) for r in main),
            runtime_denominator=len(main),
            by_type=by_type,
            governance_positions=[
                r["position_id"]
                for r in rows
                if r["planned"]["execution_class"] == "SOURCE_VERSION_GOVERNANCE"
            ],
            gold_governance="SEPARATE_ACTUAL_GOLD_APPROVAL_REQUIRED",
            independent_test="NOT_ELIGIBLE",
        )
    return result


def read_csv(path):
    return parse_csv(Path(path).read_bytes())


def parse_csv(raw):
    with io.StringIO(raw.decode("utf-8-sig"), newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("unique_csv_header_required")
        rows = list(reader)
    if any(None in row or any(v is None for v in row.values()) for row in rows):
        raise ValueError("csv_column_membership_mismatch")
    return rows


def csv_key(row):
    return row["position_id"], row["item_kind"], row["item_id"]


def validate_csv(original, edited):
    expected = {csv_key(row): row for row in original}
    if len(expected) != len(original) or len(edited) != len(original):
        raise ValueError("csv_planned_unit_count_mismatch")
    actual = {}
    for row in edited:
        key = csv_key(row)
        if key not in expected or key in actual or set(row) != set(expected[key]):
            raise ValueError("csv_unit_identity_mismatch")
        if any(row[k] != expected[key][k] for k in set(row) - EDITABLE):
            raise ValueError("csv_receipt_output_gold_or_ai_tampered")
        statuses = (
            {"", "CRITICAL", "ANCILLARY", "STRUCTURAL", "UNSURE"}
            if row["item_kind"] == "claim_role"
            else {"", "APPROVE", "REVISE", "UNSURE"}
            if row["item_kind"] == "gold_candidate"
            else {"", "PASS", "PARTIAL", "FAIL", "UNSURE"}
        )
        if (
            row["decision"] not in {"", "agree", "reject", "custom"}
            or row["custom_status"] not in statuses
            or row["decision"] == "custom"
            and not row["custom_status"]
        ):
            raise ValueError("csv_decision_invalid")
        actual[key] = row
    return actual


def csv_submission(form, plan, rows):
    """CSV choices become Human labels only alongside a real explicit submission."""
    form = json.loads(json.dumps(form))
    position = form["position_id"]

    def choice(kind, item):
        row = rows[(position, kind, item)]
        if not row["decision"]:
            raise ValueError("human_unit_decision_missing")
        if row["reviewer_id"] != form["reviewer"]["id"] or row["reviewed_at"] != form["timestamp"]:
            raise ValueError("actual_csv_human_identity_or_timestamp_required")
        status = (
            row["custom_status"]
            if row["decision"] == "custom"
            else row["ai_status"]
            if row["decision"] == "agree"
            else "UNSURE"
        )
        reason = row["comment"].strip()
        if not reason and row["decision"] == "agree":
            reason = "Human explicitly adopted AI_PROVISIONAL suggestion: " + row["ai_reason"]
        if not reason:
            raise ValueError("actual_human_unit_reason_required")
        return status, reason

    if form["grade"]["plan_sha256"] != digest(plan):
        raise ValueError("human_form_plan_identity_mismatch")
    labels = {}
    for metric, ids in plan.units.items():
        labels[metric] = []
        for item in ids:
            status, reason = choice("core:" + metric, item)
            labels[metric].append(
                dict(
                    item_id=item,
                    verdict=status if status in {"PASS", "FAIL"} else "UNCERTAIN",
                    reference=reason,
                )
            )
    form["grade"]["labels"] = labels
    form["task_verdict"], form["task_reason"] = choice("task", "whole_task")
    form["gold_candidate_decision"], form["gold_reason"] = choice("gold_candidate", "current_version")
    severity, form["severity_reason"] = choice("dimension", "severity")
    form["severe_blocking_error"] = False if severity == "PASS" else True if severity == "FAIL" else None
    for item in plan.judge_input.planned_claims:
        form["claim_roles"][item], form["claim_role_reasons"][item] = choice("claim_role", item)
    return DevelopmentHumanSubmission.model_validate(form)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--submissions", type=Path, required=True)
    parser.add_argument("--owner-attestation", type=Path, required=True)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.review)
    packet = load_review_packet(args.review)
    if digest({k: v for k, v in packet.items() if k != "receipt_sha256"}) != result["receipt_sha256"]:
        raise ValueError("review_changed_after_verification")
    owner_bytes = args.owner_attestation.read_bytes()
    owner = json.loads(owner_bytes)
    # This is an externally supplied declaration, not an authentication substitute.
    if (
        owner.get("method") != "HUMAN_OWNER"
        or not owner.get("authorized_reviewer_ids")
        or not owner.get("source_reference")
    ):
        raise ValueError("actual_owner_identity_attestation_required")
    attestation = ArtifactRef(id=owner["id"], version=owner["version"], sha256=digest(owner))
    owner_policy = ArtifactRef(
        id="owner-release-quality-request", version="20261017", sha256=packet["source_request_sha256"]
    )
    submission_bytes = args.submissions.read_bytes()
    raw = json.loads(submission_bytes)
    forms = raw if isinstance(raw, list) else [raw]
    csv_bytes = args.csv.read_bytes() if args.csv else None
    original_csv = (args.review / "human-decisions.csv").read_bytes()
    if (
        hashlib.sha256(original_csv).hexdigest()
        != load(args.review / "manifest.json")["members"]["human-decisions.csv"]
    ):
        raise ValueError("review_csv_changed_after_verification")
    edited = validate_csv(parse_csv(original_csv), parse_csv(csv_bytes)) if csv_bytes is not None else None
    records = {r["position_id"]: r for r in packet["records"]}
    imported = {}
    submissions = []
    for form in forms:
        position = form["position_id"]
        if position not in records or position in imported:
            raise ValueError("unique_actual_submission_position_required")
        record = records[position]
        plan = ReviewPlan.model_validate(record["human_core_plan"])
        human = (
            csv_submission(form, plan, edited)
            if edited is not None
            else DevelopmentHumanSubmission.model_validate(form)
        )
        if (
            human.reviewer.id not in owner["authorized_reviewer_ids"]
            or human.reviewer.owner_attestation != attestation
        ):
            raise ValueError("actual_owner_attested_reviewer_required")
        imported[position] = development_result(
            plan,
            human,
            receipt_sha256=packet["receipt_sha256"],
            position_id=position,
            owner_policy=owner_policy,
            scoring_scope=record.get("owner_scoring_scope"),
        )
        submissions.append(human.model_dump(mode="json"))
    if not submissions:
        raise ValueError("actual_human_submissions_required")
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(
        (ROOT / ".runtime/evaluation/release-quality-20261017").resolve()
    ):
        raise ValueError("fresh_private_human_import_directory_required")
    report = dict(
        revision="actual-development-human-import-v1",
        receipt_sha256=packet["receipt_sha256"],
        review_verification=result,
        imported=imported,
        cohort_metrics=cohort_metrics(records, imported),
        planned_positions=len(records),
        submitted_positions=len(imported),
        pending_positions=sorted(set(records) - set(imported)),
        denominator_rule="No pooling candidates/runs. Fixed33 GateB32 + governance1 remain separate. Missing submissions remain HUMAN_PENDING; runtime failures remain task failures.",
        independent_test="NOT_ELIGIBLE_EXPOSED_DEVELOPMENT",
        gold_governance="SEPARATE_ACTUAL_GOLD_APPROVAL_REQUIRED",
        release="NO_AUTOMATIC_GO",
        provenance=dict(
            submissions_byte_sha256=hashlib.sha256(submission_bytes).hexdigest(),
            csv_byte_sha256=hashlib.sha256(csv_bytes).hexdigest() if csv_bytes is not None else None,
            owner_attestation_byte_sha256=hashlib.sha256(owner_bytes).hexdigest(),
            owner_attestation=attestation.model_dump(mode="json"),
        ),
    )
    output.mkdir(parents=True)
    (output / "raw-submissions.json").write_bytes(submission_bytes)
    (output / "raw-owner-attestation.json").write_bytes(owner_bytes)
    if csv_bytes is not None:
        (output / "raw-human-decisions.csv").write_bytes(csv_bytes)
    (output / "submissions.json").write_bytes(canonical(submissions))
    (output / "owner-attestation.json").write_bytes(canonical(owner))
    (output / "quality-results.json").write_bytes(canonical(report))
    (output / "manifest.json").write_bytes(
        canonical(
            dict(receipt_sha256=packet["receipt_sha256"], members={p.name: sha(p) for p in output.iterdir()})
        )
    )
    print(
        json.dumps(
            dict(
                actual_submitted=len(imported),
                pending=len(records) - len(imported),
                release="NO_AUTOMATIC_GO",
            )
        )
    )


if __name__ == "__main__":
    main()
