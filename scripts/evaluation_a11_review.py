"""Same-receipt five-format A1.1 review using the existing portable review Core."""

import argparse
import json
import zipfile
from pathlib import Path

from evaluation_a01_review import METHODS, claims
from evaluation_a11 import CASES, plan
from evaluation_a11_diagnostics import RUN
from evaluation_e4bc import load

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.portable_review import FILES, build, sha, verify


def package(root, out):
    root, out = root.absolute(), out.absolute()
    if not root.is_relative_to(RUN) or not out.is_relative_to(RUN) or out.exists():
        raise ValueError("a11_fresh_ignored_review_required")
    receipts, tasks = {}, []

    def take(path):
        name = "receipts/" + path.relative_to(RUN).as_posix()
        receipts[name] = path.read_bytes()
        return name

    def bind(name, source, target):
        return dict(receipt=name, sha256=sha(receipts[name]), receipt_pointer=source, task_pointer=target)

    for name in (
        "preregistration.json",
        "historical-hashes.json",
        "historical-diagnostics.json",
        "source-control-gate.json",
        "owned-postgres.json",
        "owned-postgres-02.json",
        "owned-postgres-final.json",
        "owned-postgres-v2.json",
        "model-owner.json",
        "actual-metrics.json",
        "actual-metrics-02.json",
        "actual-metrics-03.json",
        "actual-next-input-diagnostic.json",
        "actual-frozen-hashes.json",
        "retrieval-stage-diagnostics.json",
        "delivery-attempts.json",
        "v2-not-sent.json",
        "v2-not-sent-02.json",
        "prompt-check-repair.json",
        "resource-first-failure.json",
        "final-gates.json",
        "final-validation-summary.json",
        "final-validation-summary-02.json",
        "resource-final-verification.json",
        "resource-workspace-final-recheck.json",
        "resource-workspace-final-recheck-02.json",
        "workspace-03-failure.json",
        "historical-final-verification.json",
        "secret-scan.json",
        "failed-log-protection.json",
        "workspace-browser-verification.json",
        "workspace-browser-process.json",
        "workspace-server-receipt.json",
        "workspace-browser-verification-02.json",
        "workspace-browser-process-02.json",
        "workspace-server-receipt-02.json",
        "workspace-browser-verification-03.json",
        "workspace-browser-process-03.json",
        "workspace-server-receipt-03.json",
        "workspace-browser-verification-04.json",
        "workspace-browser-process-04.json",
        "workspace-server-receipt-04.json",
    ):
        path = RUN / name
        if path.exists():
            take(path)
    for pattern in ("historical-input-*.json", "owned-postgres*.log", "owned-postgres*.xml"):
        for path in sorted(RUN.glob(pattern)):
            take(path)
    if (RUN / "workspace-browser-04.log").exists():
        take(RUN / "workspace-browser-04.log")
    for directory in sorted(RUN.glob("source-controls-*")):
        for path in sorted(directory.glob("*.json")):
            take(path)
    for name in ("before.json", "verified.json"):
        take(RUN / "environment-01" / name)
    for path in sorted(root.glob("*.json")):
        # Explicit exclusion of transient authentication/environment material.
        if path.name not in {"browser-private.json", "test-admin.json", "workspace-private.json"}:
            take(path)
    for directory in sorted(RUN.glob("projection-*")):
        for path in sorted(directory.glob("*.json")):
            take(path)

    def task(path, identity, category, goal, aspects, *, synthetic=False, key_prefix="agent/"):
        row, name = load(path), take(path)
        view = row.get("view")
        if view:
            verify_trace(view)
        trace = view["trace"] if view else []
        index = next(
            (
                i
                for i in range(len(trace) - 1, -1, -1)
                if trace[i]["kind"] == "model_response"
                and trace[i]["response"].get("choices")
                and not trace[i]["response"]["choices"][0]["message"].get("tool_calls")
            ),
            None,
        )
        raw = trace[index]["response"]["choices"][0]["message"].get("content") if index is not None else None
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
            binds.append(bind(name, f"/view/trace/{index}/response/choices/0/message/content", "/raw_answer"))
        if visible is not None:
            binds.append(bind(name, "/view/final_answer", "/visible_answer"))
        evaluation = {m: "PENDING" for m in METHODS}
        evaluation["Deterministic"] = dict(
            synthetic=synthetic,
            paid_provider_calls=0 if synthetic else "SEE_BOUND_LEDGER",
            terminal=(view or row).get("status"),
        )
        if not synthetic:
            for prefix in ("proof-", "evaluation-"):
                other = root / (prefix + identity + ".json")
                if other.exists():
                    evaluation["Deterministic"][prefix.rstrip("-")] = load(other)
                    take(other)
        else:
            evaluation["Deterministic"]["control_receipt"] = row
        evaluation["AI Provisional"] = dict(
            category=category,
            necessary_aspects=aspects,
            atomic_claim_proposals=claims(visible),
            actual_citations=(view or {}).get("citations", []),
            semantics="PENDING; AI development only",
            mock_outputs=synthetic,
            tool_steps_in_goal=False if not synthetic else "SYNTHETIC_CONTROL",
        )
        assessment = root / ("ai-assessment-" + identity + ".json")
        derivative = root / ("ai-assessment-v2-" + identity + ".json")
        if derivative.exists():
            assessment = derivative
        if assessment.exists() and not synthetic:
            ai = take(assessment)
            evaluation["AI Provisional"]["assessment"] = load(assessment)
            binds.append(bind(ai, "", "/evaluation/AI Provisional/assessment"))
        tasks.append(
            dict(
                key=key_prefix + identity,
                identity=dict(
                    task_id=identity,
                    experiment_id=plan()["id"],
                    execution_id=view["id"] if view else None,
                    source_commit=row.get("source_commit"),
                    status=(view or row)["status"],
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    goal=goal,
                    actual_request=(view or {}).get("request"),
                    fault=row.get("fault"),
                    synthetic=synthetic,
                    error=(view or {}).get("error_code") or row.get("reason"),
                ),
                raw_answer=raw,
                visible_answer=visible,
                actual_generation_context=contexts,
                agent_trace=trace,
                evaluation=evaluation,
                before_after=dict(history="IMMUTABLE; combined profile pair only"),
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
    for directory in sorted(RUN.glob("*-fault-receipts")):
        for path in sorted(directory.glob("*.json")):
            row = load(path)
            task(
                path,
                row["task_id"],
                "PROVIDER_FREE_FAULT",
                row["view"]["request"]["goal"],
                ("deterministic boundaries only; no real model behavior",),
                synthetic=True,
                key_prefix=directory.name + "/",
            )
    data = dict(
        revision="portable-owner-review-v1",
        planned_task_keys=[t["key"] for t in tasks],
        tasks=tasks,
        summary=dict(
            manifest=plan(),
            configuration=load(root / "configuration.json"),
            execution_summary=load(root / "summary.json"),
            metrics=load(RUN / "actual-metrics-03.json")
            if (RUN / "actual-metrics-03.json").exists()
            else "PENDING",
            human_labels=0,
            calibrated_judge_labels=0,
            agent_task_denominator=8,
            fault_denominator=len(tasks) - 8,
            scientific_status="PENDING; AI provisional only",
            source_control_attempts=[
                dict(
                    attempt=p.name,
                    failure=load(p / "failure.json") if (p / "failure.json").exists() else None,
                    planned_cases=["http-versions", "reverse-condition", "exact-source", "partial-answer"],
                    case_states=[
                        dict(
                            case=case,
                            expansion_state="FAILED"
                            if any(
                                load(x)["result"]["status"] != "OK"
                                for x in p.glob(f"expansion-{case}-*.json")
                            )
                            else "COMPLETED"
                            if len(list(p.glob(f"expansion-{case}-*.json"))) == expected
                            else "NOT_RUN",
                            expected_expansions=expected,
                            observed_expansions=len(list(p.glob(f"expansion-{case}-*.json"))),
                            semantics="MODEL_NOT_SENT; source retrieval control only",
                        )
                        for case, expected in (
                            ("http-versions", 2),
                            ("reverse-condition", 2),
                            ("exact-source", 1),
                            ("partial-answer", 1),
                        )
                    ],
                    completed_or_failed_tool_results=[
                        load(x)
                        for x in sorted(p.glob("expansion-*.json"))
                        if not x.name.startswith("expansion-denial")
                    ],
                    missing_assessment="No model consumed provider-free windows; full raw diagnostic receipts included",
                )
                for p in sorted(RUN.glob("source-controls-*"))
            ],
            historical_results="IMMUTABLE",
            third_party_notices="Authorized local RFC sources retain IETF notices; NIST/USGS federal sources attributed in immutable bindings. No publication.",
            scope="Full actual requests, outputs, contexts, tool receipts and missing assessments; synthetic controls separate",
        ),
    )
    outputs = build(data, receipts)
    if outputs != build(data, receipts):
        raise ValueError("a11_review_nondeterministic")
    for name, payload in outputs.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    result = verify(outputs)
    (out / "verification.json").write_bytes(canonical(result))
    extracted = out.parent / (out.name + "-independent-extraction")
    if extracted.exists():
        raise ValueError("a11_fresh_extraction_required")
    with zipfile.ZipFile(out / FILES[4]) as archive:
        archive.extractall(extracted)
    for name, payload in outputs.items():
        if name != FILES[4] and (extracted / name).read_bytes() != payload:
            raise ValueError("a11_extracted_identity_mismatch")
    print(json.dumps(dict(**result, independent_extraction_verified=True)), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    package(args.attempt, args.output)
