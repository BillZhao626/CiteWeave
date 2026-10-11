"""Bound full autonomous task receipts and synthetic fault traces into portable Core."""

import argparse
import json
import zipfile
from pathlib import Path

from evaluation_a01_review import METHODS, claims
from evaluation_a1 import CASES, RUN, plan
from evaluation_e4bc import load

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.portable_review import FILES, build, sha, verify


def package(root, out):
    root, out = root.absolute(), out.absolute()
    if not root.is_relative_to(RUN) or not out.is_relative_to(RUN):
        raise ValueError("a1_review_paths_must_stay_in_experiment")
    if out.exists():
        raise ValueError("a1_fresh_package_required")
    receipts, tasks = {}, []

    def take(path):
        name = "receipts/" + path.relative_to(RUN).as_posix()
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
        "failure.json",
    ):
        if (root / filename).exists():
            take(root / filename)
    for filename in (
        "preregistration.json",
        "fault-controls.json",
        "actual-metrics.json",
        "resource-final-verification.json",
        "historical-final-verification.json",
        "source-controls.json",
        "secret-scan.json",
        "workspace-browser-verification.json",
        "workspace-browser-process.json",
        "workspace-server-receipt.json",
    ):
        if (RUN / filename).exists():
            take(RUN / filename)
    for path in sorted(root.glob("injection-base-*.json")):
        take(path)
    for pattern in (
        "fault-controls.*",
        "owned-postgres*",
        "predispatch-diagnostic-*.json",
        "provider-free-observation-repair.json",
        "provider-readiness.json",
        "review-build-failure-*.json",
        "portable-browser-failure-*.json",
        "portable-view-*-browser-verification.json",
        "secret-scan-final-*.json",
    ):
        for path in sorted(RUN.glob(pattern)):
            if path.is_file():
                take(path)
    for directory in sorted(RUN.glob("projection-*")):
        for path in sorted(directory.glob("*.json")):
            take(path)

    def task(path, identity, category, goal, aspects, synthetic=False, key_prefix="agent/"):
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
        context_name = "receipts/projected-context-" + key_prefix.replace("/", "-") + identity + ".json"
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
        if synthetic:
            evaluation["Deterministic"] = dict(
                checks=row.get("deterministic_checks"),
                journal=row.get("journal"),
                synthetic=True,
                before=row.get("before"),
                provider_paid_calls=0,
            )
        else:
            evaluation["Deterministic"] = {}
            for prefix in ("proof-", "evaluation-"):
                other = root / (prefix + identity + ".json")
                if other.exists():
                    evaluation["Deterministic"][prefix.rstrip("-")] = load(other)
                    take(other)
        evaluation["AI Provisional"] = dict(
            category=category,
            necessary_aspects=aspects,
            atomic_claim_proposals=claims(visible),
            actual_citations=view.get("citations", []) if view else [],
            semantics="NOT_ASSESSED" if synthetic else "PENDING",
            mock_outputs=synthetic,
            tool_steps_in_goal=False if not synthetic else "SYNTHETIC_FORCED_CONTROL",
        )
        assessment = root / ("ai-assessment-" + identity + ".json")
        if assessment.exists():
            ai_name = take(assessment)
            evaluation["AI Provisional"]["assessment"] = load(assessment)
            binds.append(bind(ai_name, "", "/evaluation/AI Provisional/assessment"))
        tasks.append(
            dict(
                key=key_prefix + identity,
                identity=dict(
                    task_id=identity,
                    experiment_id=plan()["id"],
                    execution_id=view["id"] if view else None,
                    source_commit=row.get("source_commit"),
                    status=view["status"] if view else row["status"],
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    goal=goal,
                    actual_request=view["request"] if view else None,
                    fault=row.get("fault", row.get("injection")),
                    synthetic=synthetic,
                    error=(view or {}).get("error_code") or row.get("reason"),
                ),
                raw_answer=raw,
                visible_answer=visible,
                actual_generation_context=contexts,
                agent_trace=trace,
                evaluation=evaluation,
                before_after=dict(history="IMMUTABLE"),
                bindings=binds,
                identity_binding=dict(
                    receipt=name,
                    task_id=identity,
                    receipt_task_pointer="/task_id",
                    receipt_execution_pointer="/view/id" if view else None,
                ),
            )
        )

    for identity, category, goal, _, aspects in CASES:
        task(root / ("agent-" + identity + ".json"), identity, category, goal, aspects)
        form = root / ("blank-owner-form-" + identity + ".json")
        if form.exists():
            take(form)
    for directory in ("fault-receipts", "repair-fault-receipts", "repair-fault-receipts-02"):
        for path in sorted((RUN / directory).glob("*.json")):
            row = load(path)
            task(
                path,
                row["task_id"],
                "PROVIDER_FREE_FAULT",
                row["view"]["request"]["goal"],
                ("deterministic boundary only; model immunity not measured",),
                synthetic=True,
                key_prefix=directory + "/",
            )
    data = dict(
        revision="portable-owner-review-v1",
        planned_task_keys=[t["key"] for t in tasks],
        tasks=tasks,
        summary=dict(
            manifest=plan(),
            configuration=load(root / "configuration.json"),
            execution_summary=load(root / "summary.json"),
            metrics=load(RUN / "actual-metrics.json")
            if (RUN / "actual-metrics.json").exists()
            else "PENDING",
            human_labels=0,
            calibrated_judge_labels=0,
            agent_task_denominator=8,
            fault_denominator=len(tasks) - 8,
            scientific_status="PENDING; AI provisional only",
            failed_setups=[load(p) for p in sorted(RUN.glob("attempt-*/failure.json"))],
            review_build_failures=[load(p) for p in sorted(RUN.glob("review-build-failure-*.json"))],
            historical_results="IMMUTABLE; no old task/label changes",
            third_party_notices="Authorized local RFC reference with IETF notices; NIST and USGS federal text attributed in bindings. Raw sensitive materials Git ignored; no publication.",
            scope="All actual requests, responses, proposals, results, contexts and citations; synthetic controls separate",
            provider_free_repair=load(RUN / "provider-free-observation-repair.json"),
        ),
    )
    outputs = build(data, receipts)
    if outputs != build(data, receipts):
        raise ValueError("a1_review_nondeterministic")
    for name, payload in outputs.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    result = verify(outputs)
    (out / "verification.json").write_bytes(canonical(result))
    unpacked = out.parent / (out.name + "-independent-extraction")
    if unpacked.exists():
        raise ValueError("a1_fresh_extraction_required")
    with zipfile.ZipFile(out / FILES[4]) as archive:
        archive.extractall(unpacked)
    for name, payload in outputs.items():
        if name != FILES[4] and (unpacked / name).read_bytes() != payload:
            raise ValueError("a1_extracted_identity_mismatch")
    print(json.dumps(dict(**result, independent_extraction_verified=True)), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    package(args.attempt, args.output)
