"""Full bound native decisions, observations, actual contexts and derived diagnostics."""

import argparse
import json
import re
import zipfile
from pathlib import Path

from evaluation_a01 import CASES, RUN, plan
from evaluation_e4bc import load

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.portable_review import FILES, build, sha, verify

METHODS = (
    "Deterministic",
    "AI Provisional",
    "Owner Development Review",
    "Human Reviewed",
    "Uncalibrated Judge",
    "Calibrated Judge",
)


def claims(answer):
    if answer is None:
        return []
    result = []
    for match in re.finditer(r"[^\n。；]+[。；]?", answer):
        quote = match.group()
        if quote.strip():
            result.append(
                dict(
                    id="claim-" + str(len(result) + 1),
                    raw_answer_quote=quote,
                    answer_start_offset=match.start(),
                    answer_end_offset=match.end(),
                    answer_sha256=digest(answer),
                    origin="AI_PROPOSED_UNREVIEWED_SEGMENT",
                    atomicity="PENDING",
                    semantic_support="PENDING",
                )
            )
    return result


def package(root, diagnostics, out):
    if out.exists():
        raise ValueError("a01_fresh_package_required")
    receipts, tasks = {}, []

    def take(path, namespace="execution"):
        relative = path.relative_to(root if namespace == "execution" else diagnostics)
        name = "receipts/" + namespace + "/" + relative.as_posix()
        receipts[name] = path.read_bytes()
        return name

    def bind(name, source, target):
        return dict(receipt=name, sha256=sha(receipts[name]), receipt_pointer=source, task_pointer=target)

    for filename in (
        "manifest.json",
        "configuration.json",
        "bindings.json",
        "certificate.json",
        "restore-verified.json",
        "grant.json",
        "budget-final.json",
        "summary.json",
        "browser-readonly-result.json",
        "browser-process.json",
    ):
        if (root / filename).exists():
            take(root / filename)
    for path in sorted((root / "historical-native-replay").glob("*.json")):
        take(path)
    setups = []
    for directory in (RUN / "attempt-01", RUN / "attempt-02"):
        setup = dict(
            attempt=directory.name,
            status="FAILED_BEFORE_AGENT_ADMISSION",
            provider_calls=0,
            planned_agent_states=[dict(task_id=i, status="NOT_RUN") for i, _, _ in CASES],
        )
        for filename in ("failure.json", "restore-verified.json", "collections-after.json"):
            path = directory / filename
            if path.exists():
                value = load(path)
                setup[filename] = value
                receipts["receipts/setup-" + directory.name + "/" + filename] = path.read_bytes()
        setups.append(setup)
    for identity, category, goal in CASES:
        path = root / ("agent-" + identity + ".json")
        row, name = load(path), take(path)
        view = row.get("view")
        if view:
            verify_trace(view)
        trace = view["trace"] if view else []
        index = next(
            (
                i
                for i in range(len(trace) - 1, -1, -1)
                if trace[i]["kind"] == "model_decision" and not trace[i]["raw_message"].get("tool_calls")
            ),
            None,
        )
        raw = trace[index]["raw_message"].get("content") if index is not None else None
        visible = view.get("final_answer") if view else None
        contexts = [e["body"]["messages"] for e in trace if e["kind"] == "model_request"]
        context_name = "receipts/execution/projected-context-" + identity + ".json"
        receipts[context_name] = canonical(
            dict(messages=contexts, source_receipt=name, source_sha256=sha(receipts[name]))
        )
        binds = [bind(context_name, "/messages", "/actual_generation_context")] if contexts else []
        if trace:
            binds.append(bind(name, "/view/trace", "/agent_trace"))
        if raw is not None:
            binds.append(bind(name, f"/view/trace/{index}/raw_message/content", "/raw_answer"))
        if visible is not None:
            binds.append(bind(name, "/view/final_answer", "/visible_answer"))
        evaluation = {m: "PENDING" for m in METHODS}
        for prefix in ("proof-", "evaluation-"):
            path = root / (prefix + identity + ".json")
            if path.exists():
                evaluation["Deterministic"] = (
                    {**evaluation["Deterministic"]} if isinstance(evaluation["Deterministic"], dict) else {}
                )
                evaluation["Deterministic"][prefix.rstrip("-")] = load(path)
                take(path)
        evaluation["AI Provisional"] = dict(
            category=category,
            task_outcome="PENDING",
            atomic_claim_proposals=claims(visible),
            actual_citations=view.get("citations", []) if view else [],
            quality_is_distinct_from_provider_tools_and_lifecycle=True,
        )
        assessment = root / ("ai-assessment-" + identity + ".json")
        if assessment.exists():
            ai_name = take(assessment)
            evaluation["AI Provisional"]["assessment"] = load(assessment)
            binds.append(bind(ai_name, "", "/evaluation/AI Provisional/assessment"))
        tasks.append(
            dict(
                key="agent/" + identity,
                identity=dict(
                    task_id=identity,
                    experiment_id=plan()["id"],
                    execution_id=view["id"] if view else None,
                    source_commit=row.get("source_commit"),
                    status=row["status"],
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    goal=goal,
                    actual_request=view["request"] if view else None,
                    fault=row.get("fault"),
                    error=(view or {}).get("error_code") or row.get("reason"),
                ),
                raw_answer=raw,
                visible_answer=visible,
                actual_generation_context=contexts,
                agent_trace=trace,
                evaluation=evaluation,
                before_after=dict(historical_results="UNCHANGED; distinct authorized new task"),
                bindings=binds,
                identity_binding=dict(
                    receipt=name,
                    task_id=identity,
                    receipt_task_pointer="/task_id",
                    receipt_execution_pointer="/view/id" if view else None,
                ),
            )
        )
    for identity in ("should-baseline", "should-candidate", "judge-consistency"):
        row, name = (
            load(diagnostics / (identity + ".json")),
            take(diagnostics / (identity + ".json"), "diagnostics"),
        )
        raw = row.get("raw_judge_output", row.get("original_provider_output"))
        contexts = row.get(
            "actual_original_judge_request", row.get("actual_original_interpretation_request")
        )["messages"]
        evaluation = {m: "PENDING" for m in METHODS}
        evaluation["AI Provisional"] = row
        raw_pointer = "/raw_judge_output" if identity == "judge-consistency" else "/original_provider_output"
        context_pointer = (
            "/actual_original_judge_request/messages"
            if identity == "judge-consistency"
            else "/actual_original_interpretation_request/messages"
        )
        tasks.append(
            dict(
                key="diagnostic/" + identity,
                identity=dict(
                    task_id=identity,
                    status="PROVIDER_FREE_DERIVED",
                    experiment_id=plan()["id"],
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    kind=row["kind"],
                    original_actual_request=contexts,
                    derived_analysis="Provider-free, zero new model decisions; originals immutable",
                ),
                raw_answer=raw,
                visible_answer=None,
                actual_generation_context=contexts,
                agent_trace=[],
                evaluation=evaluation,
                before_after={},
                bindings=[
                    bind(name, raw_pointer, "/raw_answer"),
                    bind(name, context_pointer, "/actual_generation_context"),
                ],
                identity_binding=dict(receipt=name, task_id=identity, receipt_task_pointer="/task_id"),
            )
        )
    data = dict(
        revision="portable-owner-review-v1",
        planned_task_keys=[t["key"] for t in tasks],
        tasks=tasks,
        summary=dict(
            manifest=load(root / "manifest.json"),
            configuration=load(root / "configuration.json"),
            execution_summary=load(root / "summary.json"),
            prior_setup_failures=setups,
            metrics=load(RUN / "actual-metrics.json")
            if (RUN / "actual-metrics.json").exists()
            else "PENDING",
            resource_restore=load(RUN / "resource-final-verification.json")
            if (RUN / "resource-final-verification.json").exists()
            else "PENDING",
            historical_results="IMMUTABLE",
            human_labels=0,
            calibrated_judge_labels=0,
            agent_task_denominator=8,
            diagnostic_denominator=3,
            third_party_notices="RFC2119 technical excerpts retained for authorized local review; source attribution in actual tools/configuration. No publication.",
            scope="Exact actual requests, observations, native responses and answers; derivatives explicitly separate",
        ),
    )
    outputs = build(data, receipts)
    if outputs != build(data, receipts):
        raise ValueError("a01_review_nondeterministic")
    for name, payload in outputs.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    result = verify(outputs)
    (out / "verification.json").write_bytes(canonical(result))
    unpacked = out.parent / (out.name + "-independent-extraction")
    if unpacked.exists():
        raise ValueError("a01_fresh_extraction_required")
    with zipfile.ZipFile(out / FILES[4]) as z:
        z.extractall(unpacked)
    for name, payload in outputs.items():
        if name != FILES[4] and (unpacked / name).read_bytes() != payload:
            raise ValueError("a01_extracted_identity_mismatch")
    print(json.dumps(dict(**result, independent_extraction_verified=True)), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--diagnostics", type=Path, default=RUN / "diagnostics-02")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    package(a.attempt, a.diagnostics, a.output)
