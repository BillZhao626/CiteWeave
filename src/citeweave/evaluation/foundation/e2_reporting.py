"""Descriptive E2 accounting with complete plans and explicit semantic missingness."""

import math
from collections import Counter, defaultdict
from decimal import Decimal

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.e1b_reporting import diagnostic_stage_report


def quantiles(values):
    values = sorted(values)
    if not values:
        return dict(n=0, p50_ms=None, p95_ms=None, method="nearest-rank; descriptive")
    return dict(
        n=len(values),
        p50_ms=values[max(0, math.ceil(len(values) * 0.5) - 1)],
        p95_ms=values[max(0, math.ceil(len(values) * 0.95) - 1)],
        method="nearest-rank; descriptive",
    )


def usage_report(calls):
    fields = (
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "prompt_cache_hit_tokens",
        "prompt_cache_miss_tokens",
    )
    output = {}
    for field in fields:
        known = []
        for call in calls:
            value = (call.get("usage") or {}).get(field)
            if value is not None:
                if type(value) is not int or value < 0:
                    raise ValueError("e2_report_usage_invalid")
                known.append(value)
        output[field] = dict(
            known_subtotal=sum(known),
            observed_calls=len(known),
            missing_calls=len(calls) - len(known),
            complete_total=sum(known) if len(known) == len(calls) else None,
        )
    return dict(
        fields=output,
        prompt_tokens=output["prompt_tokens"]["complete_total"],
        completion_tokens=output["completion_tokens"]["complete_total"],
        missing_usage_calls=sum(
            any((c.get("usage") or {}).get(f) is None for f in fields[:2]) for c in calls
        ),
        limitation="Observed calls only; each missing field remains missing, never zero",
    )


def citation_rule_report(records):
    """Count inherited durable physical-rule acceptance, never semantic support.

    The caller supplies immutable durable readback. This report does not perform
    another PostgreSQL authorization/span validation or inspect rejected drafts.
    """
    denominator = rule_accepted = documentary = missing = 0
    evidence = []
    for row in records:
        if not row["accepted"]:
            continue
        readback = row.get("readback") or {}
        accepted = readback.get("accepted") or {}
        result = accepted.get("result") or {}
        if result.get("revision") != "conversation-documentary-v1":
            if result.get("kind") not in {"clarification", "evidence_insufficient"}:
                missing += 1
            continue
        documentary += 1
        citations = (result.get("answer") or {}).get("citations")
        if not isinstance(citations, list):
            missing += 1
            continue
        denominator += len(citations)
        run = readback.get("run") or {}
        bound = (
            row.get("run_id") is not None
            and row.get("acceptance_id") is not None
            and run.get("id") == row["run_id"]
            and run.get("status") == "ACCEPTED"
            and accepted.get("id") == row["acceptance_id"]
            and accepted.get("run_id") == row["run_id"]
            and (result.get("trace") or {}).get("validation") == "CURRENT_PACK_PHYSICAL_ONLY"
        )
        if bound:
            rule_accepted += len(citations)
            evidence.append(
                dict(
                    task_id=row["task_id"],
                    run_id=row["run_id"],
                    acceptance_id=row["acceptance_id"],
                    result_sha256=digest(result),
                    citations=len(citations),
                    rule="CURRENT_PACK_PHYSICAL_ONLY",
                )
            )
        else:
            missing += 1
    return dict(
        accepted_documentary_results=documentary,
        accepted_citations=denominator,
        durable_rule_accepted_citations=rule_accepted,
        missing_rule_evidence_results=missing,
        rule_acceptance_rate=rule_accepted / denominator if denominator and not missing else None,
        evidence=evidence,
        limitation="Inherited immutable PG Acceptance physical checks; quote validity does not prove semantic support",
    )


def system_report(
    dataset,
    records,
    *,
    planned_task_ids,
    metadata,
    budget_summary,
    stage_diagnostics=None,
    budget_evidence=None,
):
    tasks = {t.id: t for t in dataset.tasks}
    if len(planned_task_ids) != len(set(planned_task_ids)) or not set(planned_task_ids) <= tasks.keys():
        raise ValueError("e2_report_plan_invalid")
    by_id = {}
    for row in records:
        identity = row["task_id"]
        if identity in by_id or identity not in planned_task_ids:
            raise ValueError("e2_report_unplanned_or_duplicate_execution")
        if row.get("task_sha256") != digest(tasks[identity]):
            raise ValueError("e2_report_task_identity_conflict")
        by_id[identity] = row
    statuses, result_kinds, outcomes = Counter(), Counter(), Counter()
    families, strata = defaultdict(list), defaultdict(list)
    rows, calls, latencies, accepted_latencies = [], [], [], []
    for identity in planned_task_ids:
        task, record = tasks[identity], by_id.get(identity)
        status = record["status"] if record else "NOT_RUN"
        if record and (
            type(record.get("accepted")) is not bool or record["accepted"] != (status == "ACCEPTED")
        ):
            raise ValueError("e2_report_acceptance_conflict")
        statuses[status] += 1
        families[task.family_id].append(identity)
        for tag in task.dimensions:
            strata[tag].append(identity)
        row = dict(
            task_id=identity,
            family_id=task.family_id,
            status=status,
            difficulty=task.difficulty,
            source_ids=task.source_ids,
            gold_status="PROVISIONAL",
            formal_semantic_status="MISSING",
            formal_task_success=None,
            necessary_aspect_completeness=None,
            claim_correctness=None,
            semantic_support=None,
            correct_refusal=None,
            incorrect_refusal=None,
            source_attribution=None,
            unsupported_claim=None,
            overanswer=None,
            evidence_sufficiency=None,
            multi_turn_success=None,
            missing_reason="NO_APPLICABLE_ACTUAL_HUMAN_LABELS",
            metadata=metadata.get(identity, {}),
            stage_diagnostic=(stage_diagnostics or {}).get(identity),
        )
        if record:
            result = ((record.get("readback") or {}).get("accepted") or {}).get("result") or {}
            kind = result.get("kind") if record["accepted"] else None
            if record["accepted"]:
                kind = kind or "MISSING"
                result_kinds[kind] += 1
            outcome = f"ACCEPTED:{kind}" if record["accepted"] else status
            row.update(
                run_id=record.get("run_id"),
                acceptance_id=record.get("acceptance_id"),
                error_code=record.get("error_code"),
                reason=record.get("reason"),
                elapsed_ms=record.get("elapsed_ms"),
                provider_calls=len(record.get("provider", [])),
                result_kind=kind,
                outcome=outcome,
            )
            calls.extend(record.get("provider", []))
            if record.get("elapsed_ms") is not None:
                latencies.append(record["elapsed_ms"])
                if record.get("accepted"):
                    accepted_latencies.append(record["elapsed_ms"])
        else:
            outcome = status
            row.update(result_kind=None, outcome=outcome)
        outcomes[outcome] += 1
        rows.append(row)
    task_rows = {r["task_id"]: r for r in rows}
    phases = [p for r in records for p in r.get("provider_durable", {}).get("phases", [])]
    phase_ids = [p["id"] for p in phases]
    if len(phase_ids) != len(set(phase_ids)):
        raise ValueError("e2_report_duplicate_provider_phase")
    dispatched = [p for p in phases if p.get("dispatched_at") is not None]
    journal_dispatches = (
        {r["call_id"] for r in budget_evidence if r["kind"] == "DISPATCHED"}
        if budget_evidence is not None
        else None
    )
    # PG remains accounting authority; caller supplies its complete journal summary.
    return dict(
        revision="e2-development-system-report-v1",
        dataset_sha256=digest(dataset),
        planned=len(planned_task_ids),
        planned_families=len(families),
        statuses=dict(statuses),
        accepted_result_kinds=dict(result_kinds),
        outcomes=dict(outcomes),
        attempted=sum(v for k, v in statuses.items() if k != "NOT_RUN"),
        accepted=statuses["ACCEPTED"],
        failed=sum(v for k, v in statuses.items() if k not in {"ACCEPTED", "UNKNOWN", "NOT_RUN"}),
        unknown=statuses["UNKNOWN"],
        not_run=statuses["NOT_RUN"],
        formal_semantic=dict(
            status="MISSING",
            planned=len(planned_task_ids),
            measured=0,
            missing=len(planned_task_ids),
            task_success=None,
            reason="PROVISIONAL_GOLD_AND_NO_ACTUAL_APPLICABLE_HUMAN_ASSESSMENTS",
        ),
        rows=rows,
        families={
            f: dict(
                planned=len(ids),
                accepted=sum(task_rows[i]["status"] == "ACCEPTED" for i in ids),
                task_ids=ids,
                formal_success=None,
            )
            for f, ids in families.items()
        },
        strata={
            tag: dict(
                planned=len(ids),
                accepted=sum(task_rows[i]["status"] == "ACCEPTED" for i in ids),
                formal_success=None,
            )
            for tag, ids in strata.items()
        },
        latency=dict(all_attempted=quantiles(latencies), accepted=quantiles(accepted_latencies)),
        provider=dict(
            observed_calls=len(calls),
            observed_dispatch_commits=sum(c.get("dispatch_committed") is True for c in calls),
            durable_dispatched_phases=len(dispatched),
            durable_readback_missing_records=sum(
                "provider_durable" not in r for r in records if r.get("run_id")
            ),
            campaign_journal_dispatched_calls=len(journal_dispatches)
            if journal_dispatches is not None
            else None,
            campaign_reserved_calls=budget_summary.get("reserved_calls"),
            dispatch_limitation="Dispatch commits/send attempts, including known-not-sent outcomes; not successful HTTP responses or reservations",
            observed_usage=usage_report(calls),
            campaign_budget=budget_summary,
            cost_per_semantically_successful_task=None,
            actual_charge="UNAVAILABLE",
        ),
        physical_citations=citation_rule_report(records),
        judge=dict(status="NOT_MEASURED", calls=0, reason="NO_MATCHING_ACTUAL_HUMAN_LABELS"),
        inference_boundary="Quota Development diagnostics; dependent families/sources; no Confirmation or SLO claim",
    )


def retrieval_report(records, resolver, groups, aspects, gold):
    from citeweave.evaluation.foundation.component_observation import ComponentTrace

    output = {}
    by_gold = {g.task_id: g for g in gold}
    for row in records:
        identity = row["task_id"]
        traces = row.get("component_traces", [])
        if not traces:
            output[identity] = dict(status="MISSING", reason="ACTUAL_COMPONENT_TRACE_MISSING")
            continue
        if len(traces) != 1:
            raise ValueError("e2_retrieval_trace_ambiguous")
        trace = ComponentTrace.model_validate(traces[0])
        output[identity] = diagnostic_stage_report(
            trace, resolver, groups[identity], aspects[identity], gold_ref=digest(by_gold[identity])
        )
    return output


def durable_cost_report(records):
    phases = [p for r in records for p in r.get("provider_durable", {}).get("phases", [])]
    values = [Decimal(str(p["estimated_yuan"])) for p in phases if p.get("estimated_yuan") is not None]
    return dict(
        durable_phases=len(phases),
        known_estimated_yuan=str(sum(values, Decimal(0))),
        missing_estimate_phases=len(phases) - len(values),
        actual_charge="UNAVAILABLE",
        estimated_total_yuan=str(sum(values, Decimal(0))) if len(values) == len(phases) else None,
        limitation="Provider usage and pinned time/cache rate estimate, not an actual bill",
    )
