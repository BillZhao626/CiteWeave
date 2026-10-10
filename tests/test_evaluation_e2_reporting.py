import pytest

from citeweave.evaluation.foundation.contracts import Dataset, Task, digest
from citeweave.evaluation.foundation.e2_reporting import durable_cost_report, system_report, usage_report


def dataset():
    tasks = tuple(
        Task(
            id=f"t{i}",
            family_id="f" if i < 3 else "g",
            split="Development",
            question="Q",
            source_ids=("s",),
            source_groups=("shared-publisher",),
            correlation_keys=("shared",),
            dimensions=("multi_aspect",),
        )
        for i in range(1, 4)
    )
    return Dataset(
        id="d",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license="original",
        provenance="original fixtures",
        tasks=tasks,
    )


def test_runtime_acceptance_does_not_fill_semantic_quality_or_drop_unknown_and_notrun():
    data = dataset()
    records = [
        dict(
            task_id="t1",
            task_sha256=digest(data.tasks[0]),
            status="ACCEPTED",
            accepted=True,
            elapsed_ms=100,
            provider=[dict(usage=None)],
        ),
        dict(
            task_id="t2", task_sha256=digest(data.tasks[1]), status="UNKNOWN", accepted=False, elapsed_ms=900
        ),
    ]
    report = system_report(
        data, records, planned_task_ids=[t.id for t in data.tasks], metadata={}, budget_summary={}
    )
    assert (report["planned"], report["accepted"], report["unknown"], report["not_run"]) == (3, 1, 1, 1)
    assert report["formal_semantic"]["missing"] == 3
    assert report["formal_semantic"]["task_success"] is None
    assert report["latency"]["all_attempted"]["p95_ms"] == 900
    assert report["latency"]["accepted"]["p95_ms"] == 100
    assert report["provider"]["observed_usage"]["missing_usage_calls"] == 1
    assert report["families"]["f"]["planned"] == 2


def test_duplicate_or_wrong_task_cannot_improve_report():
    data = dataset()
    row = dict(task_id="t1", task_sha256=digest(data.tasks[0]), status="FAILED", accepted=False)
    with pytest.raises(ValueError, match="duplicate"):
        system_report(data, [row, row], planned_task_ids=["t1"], metadata={}, budget_summary={})
    row["task_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="identity"):
        system_report(data, [row], planned_task_ids=["t1"], metadata={}, budget_summary={})


def test_known_cost_subset_never_becomes_total_or_actual_bill():
    report = durable_cost_report(
        [dict(provider_durable=dict(phases=[dict(estimated_yuan="0.1"), dict(estimated_yuan=None)]))]
    )
    assert report["known_estimated_yuan"] == "0.1"
    assert report["missing_estimate_phases"] == 1
    assert report["estimated_total_yuan"] is None
    assert report["actual_charge"] == "UNAVAILABLE"


def test_partial_usage_fields_preserve_known_subtotals_and_missing_totals():
    usage = usage_report(
        [
            dict(usage=dict(prompt_tokens=5, total_tokens=9)),
            dict(usage=dict(prompt_tokens=0, completion_tokens=3)),
            dict(usage=None),
        ]
    )
    assert usage["fields"]["prompt_tokens"] == dict(
        known_subtotal=5, observed_calls=2, missing_calls=1, complete_total=None
    )
    assert usage["fields"]["completion_tokens"]["known_subtotal"] == 3
    assert usage["fields"]["completion_tokens"]["missing_calls"] == 2
    assert usage["fields"]["total_tokens"]["known_subtotal"] == 9
    assert usage["fields"]["prompt_cache_hit_tokens"]["complete_total"] is None
    assert usage["prompt_tokens"] is None and usage["completion_tokens"] is None
    assert usage["missing_usage_calls"] == 2
    complete = usage_report([dict(usage=dict(prompt_tokens=0, completion_tokens=4))])
    assert complete["prompt_tokens"] == 0 and complete["completion_tokens"] == 4
    assert complete["fields"]["total_tokens"]["complete_total"] is None


@pytest.mark.parametrize("value", [-1, True, "5", 2.5])
def test_invalid_usage_does_not_enter_known_subtotal(value):
    with pytest.raises(ValueError, match="usage_invalid"):
        usage_report([dict(usage=dict(prompt_tokens=value))])


@pytest.mark.parametrize(
    ("status", "accepted"), [("FAILED", True), ("UNKNOWN", True), ("ACCEPTED", False), ("ACCEPTED", 1)]
)
def test_status_and_accepted_must_agree_in_both_directions(status, accepted):
    data = dataset()
    record = dict(task_id="t1", task_sha256=digest(data.tasks[0]), status=status, accepted=accepted)
    with pytest.raises(ValueError, match="acceptance_conflict"):
        system_report(data, [record], planned_task_ids=["t1"], metadata={}, budget_summary={})


def accepted_record(data, index, result):
    identity = data.tasks[index].id
    return dict(
        task_id=identity,
        task_sha256=digest(data.tasks[index]),
        status="ACCEPTED",
        accepted=True,
        run_id="run-" + identity,
        acceptance_id="acceptance-" + identity,
        readback=dict(
            run=dict(id="run-" + identity, status="ACCEPTED"),
            accepted=dict(id="acceptance-" + identity, run_id="run-" + identity, result=result),
        ),
    )


def documentary_result(kind="documentary_answer"):
    # Synthetic durable-readback shape tests reporting, not real PG validation.
    return dict(
        revision="conversation-documentary-v1",
        kind=kind,
        answer=dict(citations=[dict(label="E1"), dict(label="E2")]),
        trace=dict(validation="CURRENT_PACK_PHYSICAL_ONLY"),
    )


def test_accepted_control_and_documentary_outcomes_keep_distinct_denominators():
    data = dataset()
    records = [
        accepted_record(data, 0, documentary_result()),
        accepted_record(data, 1, dict(kind="clarification")),
        accepted_record(data, 2, dict(kind="evidence_insufficient")),
    ]
    report = system_report(
        data, records, planned_task_ids=[t.id for t in data.tasks], metadata={}, budget_summary={}
    )
    assert report["accepted"] == 3
    assert report["accepted_result_kinds"] == dict(
        documentary_answer=1, clarification=1, evidence_insufficient=1
    )
    assert report["outcomes"]["ACCEPTED:clarification"] == 1
    physical = report["physical_citations"]
    assert physical["accepted_documentary_results"] == 1
    assert physical["accepted_citations"] == physical["durable_rule_accepted_citations"] == 2
    assert physical["rule_acceptance_rate"] == 1
    assert physical["evidence"][0]["result_sha256"] == digest(documentary_result())
    assert report["formal_semantic"]["measured"] == 0


@pytest.mark.parametrize("defect", ["acceptance_id", "run_id", "run_status", "validation"])
def test_citation_rule_evidence_needs_exact_durable_acceptance_identity(defect):
    data = dataset()
    row = accepted_record(data, 0, documentary_result())
    if defect in {"acceptance_id", "run_id"}:
        row[defect] = "different"
    elif defect == "run_status":
        row["readback"]["run"]["status"] = "UNKNOWN"
    else:
        row["readback"]["accepted"]["result"]["trace"]["validation"] = "SEMANTIC_SUPPORT"
    report = system_report(data, [row], planned_task_ids=["t1"], metadata={}, budget_summary={})
    assert report["physical_citations"]["accepted_citations"] == 2
    assert report["physical_citations"]["durable_rule_accepted_citations"] == 0
    assert report["physical_citations"]["missing_rule_evidence_results"] == 1
    assert report["physical_citations"]["rule_acceptance_rate"] is None


def test_zero_citations_or_missing_accepted_bundle_never_proves_full_validity():
    data = dataset()
    result = documentary_result("evidence_insufficient")
    result["answer"]["citations"] = []
    row = accepted_record(data, 0, result)
    report = system_report(data, [row], planned_task_ids=["t1"], metadata={}, budget_summary={})
    assert report["physical_citations"]["accepted_citations"] == 0
    assert report["physical_citations"]["rule_acceptance_rate"] is None
    del row["readback"]
    report = system_report(data, [row], planned_task_ids=["t1"], metadata={}, budget_summary={})
    assert report["accepted_result_kinds"] == {"MISSING": 1}
    assert report["physical_citations"]["missing_rule_evidence_results"] == 1


def test_physical_dispatch_history_is_separate_from_reserved_calls_and_observations():
    data = dataset()
    row = dict(
        task_id="t1",
        task_sha256=digest(data.tasks[0]),
        status="FAILED",
        accepted=False,
        provider=[
            dict(call_id="sent", dispatch_committed=True),
            dict(call_id="reserved", dispatch_committed=False),
        ],
        provider_durable=dict(
            phases=[
                dict(id="p1", dispatched_at="2026-10-10T00:00:00Z", state="KNOWN_NOT_SENT"),
                dict(id="p2", dispatched_at=None, state="PREPARED"),
            ]
        ),
    )
    report = system_report(
        data,
        [row],
        planned_task_ids=["t1", "t2"],
        metadata={},
        budget_summary=dict(reserved_calls=3),
        budget_evidence=[
            dict(kind="RESERVED", call_id="sent"),
            dict(kind="DISPATCHED", call_id="sent"),
            dict(kind="KNOWN_NOT_SENT", call_id="sent"),
            dict(kind="RESERVED", call_id="reserved"),
        ],
    )
    provider = report["provider"]
    assert provider["observed_calls"] == 2
    assert provider["observed_dispatch_commits"] == provider["durable_dispatched_phases"] == 1
    assert provider["campaign_journal_dispatched_calls"] == 1
    assert provider["campaign_reserved_calls"] == 3
    assert report["outcomes"] == dict(FAILED=1, NOT_RUN=1)
