"""Same-receipt complete A1.2 review using the established portable Core."""

import argparse
import json
import zipfile
from pathlib import Path

from evaluation_a01_review import METHODS
from evaluation_a11 import CASES as HISTORY_CASES
from evaluation_a12 import CASES, plan
from evaluation_a12_diagnostics import OLD, RUN
from evaluation_e4bc import load

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.portable_review import FILES, build, sha, verify
from citeweave.settings import ROOT


def package(out):
    if out.exists() or not out.absolute().is_relative_to(RUN.absolute()):
        raise ValueError("a12_fresh_ignored_review_required")
    receipts, tasks = {}, []

    def take(path):
        name = "receipts/" + path.relative_to(ROOT).as_posix()
        receipts[name] = path.read_bytes()
        return name

    def bind(name, source, target):
        return dict(receipt=name, sha256=sha(receipts[name]), receipt_pointer=source, task_pointer=target)

    # Explicit allowed kinds and directories; admin/auth/config URLs never enter the export.
    for p in sorted(RUN.glob("*.json")):
        if p.name not in {"test-admin.json", "browser-private.json", "workspace-private.json"}:
            take(p)
    for p in sorted(RUN.glob("*.log")):
        if not p.name.startswith(("model.", "review-build-")):
            take(p)
    for p in sorted(RUN.glob("owned-postgres*.xml")):
        take(p)
    for directory in [
        RUN / "attempt-01",
        *sorted(RUN.glob("source-controls-*")),
        *sorted(RUN.glob("source-inspect-*")),
    ]:
        if not directory.is_dir():
            continue
        for p in sorted(directory.glob("*.json")):
            if p.name not in {"test-admin.json", "browser-private.json", "workspace-private.json"}:
                take(p)
    for name in ("before.json", "verified.json"):
        take(RUN / "environment-01" / name)
    for p in sorted((ROOT / ".runtime/evaluation/e3/a12-final-01").iterdir()):
        if p.is_file() and p.suffix in {".json", ".log", ".xml"}:
            take(p)
    for name in ("source-inspect-01-script.py", "workspace_browser-01-failed-input.py"):
        if (RUN / name).exists():
            take(RUN / name)

    def agent(path, identity, goal, aspects, namespace, experiment):
        row = load(path)
        view = verify_trace(row["view"])
        name = take(path)
        trace = row["view"]["trace"]
        final_index = next(
            (
                i
                for i in range(len(trace) - 1, -1, -1)
                if trace[i]["kind"] == "model_response"
                and not trace[i]["response"]["choices"][0]["message"].get("tool_calls")
            ),
            None,
        )
        raw = (
            trace[final_index]["response"]["choices"][0]["message"].get("content")
            if final_index is not None
            else None
        )
        contexts = [e["body"]["messages"] for e in trace if e["kind"] == "model_request"]
        bindings = [bind(name, "/view/trace", "/agent_trace")]
        if raw is not None:
            bindings.append(
                bind(name, f"/view/trace/{final_index}/response/choices/0/message/content", "/raw_answer")
            )
        if view.final_answer is not None:
            bindings.append(bind(name, "/view/final_answer", "/visible_answer"))
        context_name = "receipts/contexts/" + namespace + "-" + identity + ".json"
        receipts[context_name] = canonical(
            dict(messages=contexts, source_receipt=name, source_sha256=sha(receipts[name]))
        )
        bindings.append(bind(context_name, "/messages", "/actual_generation_context"))
        evaluation = {method: "PENDING" for method in METHODS}
        evaluation["Deterministic"] = dict(
            trace_verified=True,
            lifecycle=view.status,
            semantic_success="NOT_INFERRED",
            source=row["source_commit"],
            history_immutable=namespace == "history-a11",
        )
        evaluation["AI Provisional"] = dict(
            necessary_aspects=aspects,
            formal_A4="MISSING",
            human=0,
            judge=0,
            actual_citations=row["view"]["citations"],
        )
        for prefix in ("proof-", "evaluation-", "ai-assessment-", "blank-owner-form-"):
            p = path.parent / (prefix + identity + ".json")
            if p.exists():
                ref = take(p)
                evaluation["AI Provisional"][prefix.rstrip("-")] = load(p)
                bindings.append(bind(ref, "", "/evaluation/AI Provisional/" + prefix.rstrip("-")))
        tasks.append(
            dict(
                key=namespace + "/" + identity,
                identity=dict(
                    task_id=identity,
                    experiment_id=experiment,
                    execution_id=str(view.id),
                    source_commit=row["source_commit"],
                    status=view.status,
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    goal=goal,
                    actual_request=row["view"]["request"],
                    fault=row.get("fault"),
                    history=namespace == "history-a11",
                    error=view.error_code,
                ),
                raw_answer=raw,
                visible_answer=view.final_answer,
                actual_generation_context=contexts,
                agent_trace=trace,
                evaluation=evaluation,
                before_after=dict(
                    history="IMMUTABLE",
                    output_budget=row.get("profile"),
                    raw_candidate_is_not_final=view.final_answer is None,
                ),
                bindings=bindings,
                identity_binding=dict(
                    receipt=name,
                    task_id=identity,
                    receipt_task_pointer="/task_id",
                    receipt_execution_pointer="/view/id",
                ),
            )
        )

    for identity, category, goal, sources, aspects in CASES:
        agent(
            RUN / "attempt-01" / ("agent-" + identity + ".json"),
            identity,
            goal,
            aspects,
            "actual-a12",
            plan()["id"],
        )
    for identity, category, goal, sources, aspects in HISTORY_CASES:
        agent(
            OLD / "attempt-01" / ("agent-" + identity + ".json"),
            identity,
            goal,
            aspects,
            "history-a11",
            "a11-context-evidence-recovery-20261011",
        )

    def diagnostic(path, key, goal, status):
        value = load(path)
        name = take(path)
        evaluation = {method: "PENDING" for method in METHODS}
        evaluation["Deterministic"] = dict(
            provider_calls=0,
            receipt_kind="PROVIDER_FREE_DIAGNOSTIC",
            full_receipt=value,
            not_actual_model_context=True,
        )
        tasks.append(
            dict(
                key=key,
                identity=dict(
                    task_id=key,
                    experiment_id=plan()["id"],
                    execution_id=None,
                    source_commit="SEE_BOUND_ACTUAL_OR_REPAIR_IDENTITY",
                    status=status,
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(goal=goal, provider_free=True),
                raw_answer=None,
                visible_answer=None,
                actual_generation_context=[],
                agent_trace=[],
                evaluation=evaluation,
                before_after=dict(real_semantics="NOT_VERIFIED; diagnostic data is not unseen actual output"),
                bindings=[bind(name, "", "/evaluation/Deterministic/full_receipt")],
            )
        )

    for p in sorted((RUN / "attempt-01").glob("not-sent-next-*.json")):
        diagnostic(
            p,
            "not-sent-original/" + load(p)["task_id"],
            "Exact original next request rejected before dispatch",
            "NOT_SENT",
        )
    for p in sorted(RUN.glob("v2-replay-04-*.json")):
        diagnostic(
            p,
            "provider-free-v2/" + load(p)["task_id"],
            "Lossless repaired input admission replay; no real model consumption",
            "NOT_SENT",
        )
    for directory in sorted(RUN.glob("source-controls-*")):
        for p in sorted(directory.glob("*-window-*.json")):
            diagnostic(
                p,
                "source-control/" + directory.name + "/" + p.stem,
                "Actual bounded physical source acquisition; Provider-free",
                load(p)["status"],
            )
        if (directory / "failure.json").exists():
            diagnostic(
                directory / "failure.json",
                "source-control/" + directory.name + "/failed-missing-position",
                "Failed second exact anchor setup; candidate result absent, no invented output",
                "FAILED",
            )
    for directory in sorted(RUN.glob("*-fault-receipts")):
        for p in sorted(directory.glob("*.json")):
            value = load(p)
            diagnostic(
                p,
                "synthetic-fault/" + directory.name + "/" + p.stem,
                "Synthetic native fault execution; not real model output",
                value["view"]["status"],
            )

    data = dict(
        revision="portable-owner-review-v1",
        planned_task_keys=[t["key"] for t in tasks],
        tasks=tasks,
        summary=dict(
            manifest=plan(),
            actual=load(RUN / "actual-metrics-02.json"),
            real_new_task_denominator=8,
            historical_actual_tasks=8,
            provider_free_positions=len(tasks) - 16,
            human_labels=0,
            judge_calls=0,
            science="PENDING; formal A4 MISSING",
            failed_setups=load(RUN / "delivery-attempts.json"),
            source_mapping_and_stages=load(RUN / "retrieval-stage-diagnostics.json"),
            repair=load(RUN / "v2-not-sent-04.json"),
            delivery_identity=load(RUN / "delivery-source-identity-02.json"),
            paired_initial_input=load(RUN / "paired-input-verification.json"),
            final_resource_verification=load(RUN / "resource-final-verification.json"),
            final_engineering_gates=load(ROOT / ".runtime/evaluation/e3/a12-final-01/gates.json"),
            third_party_notices="Licensed local RFC sources retain IETF notices; federal NIST/USGS sources attributed in immutable bindings. Local review only; no publication.",
            scope="Full actual raw outputs, visible outputs, messages, traces, missing assessments and history. NOT_SENT and synthetic materials explicitly separate.",
        ),
    )
    outputs = build(data, receipts)
    if outputs != build(data, receipts):
        raise ValueError("a12_review_nondeterministic")
    for name, payload in outputs.items():
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)
    result = verify(outputs)
    (out / "verification.json").write_bytes(canonical(result))
    extracted = out.parent / (out.name + "-independent-extraction")
    if extracted.exists():
        raise ValueError("a12_fresh_extraction_required")
    with zipfile.ZipFile(out / FILES[4]) as archive:
        archive.extractall(extracted)
    for name, payload in outputs.items():
        if name != FILES[4] and (extracted / name).read_bytes() != payload:
            raise ValueError("a12_extracted_identity_mismatch")
    print(json.dumps(dict(**result, independent_extraction_verified=True)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    package(parser.parse_args().output)
