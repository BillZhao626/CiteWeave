"""Same-receipt portable RC review; exact actual data and planned missing slots."""

import json
import posixpath
import re
import sys
import zipfile

from evaluation_a01_review import METHODS
from evaluation_e4bc import load
from rc_readiness import CASES, OLD, RUN, plan

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.portable_review import FILES, build, sha, verify


def package(output):
    if output.exists():
        raise ValueError("rc_fresh_review_required")
    receipts, tasks = {}, []

    def take(path, name=None):
        name = name or "receipts/" + path.relative_to(RUN).as_posix()
        receipts[name] = path.read_bytes()
        return name

    def bind(name, source, target):
        return dict(receipt=name, sha256=sha(receipts[name]), receipt_pointer=source, task_pointer=target)

    for identity, category, goal, sources, aspects in CASES:
        amendment = RUN / ("amendment-" + identity + ".json")
        if amendment.exists():
            a = load(amendment)
            goal, sources, aspects = a["goal"], a["sources"], a["necessary_aspects"]
            category = a.get("category", category)
        path = RUN / ("actual-" + identity) / ("agent-" + identity + ".json")
        if not path.exists():
            path = RUN / "unrun" / (identity + ".json")
        raw = load(path)
        name = take(path)
        view = raw.get("view")
        if view:
            verify_trace(view)
        trace = view["trace"] if view else []
        last = next(
            (
                i
                for i in range(len(trace) - 1, -1, -1)
                if trace[i]["kind"] == "model_decision" and not trace[i]["raw_message"].get("tool_calls")
            ),
            None,
        )
        answer = trace[last]["raw_message"].get("content") if last is not None else None
        visible = view.get("final_answer") if view else None
        contexts = [e["body"]["messages"] for e in trace if e["kind"] == "model_request"]
        projected = "receipts/contexts-" + identity + ".json"
        receipts[projected] = canonical(
            dict(messages=contexts, source_receipt=name, source_sha256=sha(receipts[name]))
        )
        binds = [bind(projected, "/messages", "/actual_generation_context")]
        if view:
            binds.append(bind(name, "/view/trace", "/agent_trace"))
        if answer is not None:
            binds.append(bind(name, f"/view/trace/{last}/raw_message/content", "/raw_answer"))
        if visible is not None:
            binds.append(bind(name, "/view/final_answer", "/visible_answer"))
        evaluation = {m: "PENDING" for m in METHODS}
        evaluation["Deterministic"] = {}
        for prefix in ("proof-", "evaluation-"):
            other = path.parent / (prefix + identity + ".json")
            if other.exists():
                take(other)
                evaluation["Deterministic"][prefix] = load(other)
        assessment = RUN / ("gate-" + identity + ".json")
        evaluation["AI Provisional"] = dict(
            method="AI_NONBLIND_DEVELOPMENT",
            necessary_aspects=aspects,
            actual_citations=view.get("citations", []) if view else [],
            assessment=load(assessment) if assessment.exists() else "MISSING",
        )
        if assessment.exists():
            aname = take(assessment)
            binds.append(bind(aname, "", "/evaluation/AI Provisional/assessment"))
        tasks.append(
            dict(
                key="rc/" + identity,
                identity=dict(
                    task_id=identity,
                    experiment_id=plan()["id"],
                    execution_id=view["id"] if view else None,
                    source_commit=raw.get("source_commit"),
                    status=raw["status"],
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    goal=goal,
                    sources=sources,
                    actual_request=view["request"] if view else None,
                    reason=raw.get("reason"),
                    error=(view or {}).get("error_code"),
                ),
                raw_answer=answer,
                visible_answer=visible,
                actual_generation_context=contexts,
                agent_trace=trace,
                evaluation=evaluation,
                before_after=dict(
                    history="IMMUTABLE; separate source/amendment identities", failed_draft_never_final=True
                ),
                bindings=binds,
                identity_binding=dict(
                    receipt=name,
                    task_id=identity,
                    receipt_task_pointer="/task_id",
                    receipt_execution_pointer="/view/id" if view else None,
                ),
            )
        )
    # Explicit export allowlist; credential/config private files, dumps, model logs
    # and arbitrary runtime directories are never recursively exported.
    for pattern in (
        "*.json",
        "*.log",
        "*.xml",
        "actual-*/*.json",
        "actual-*/*.png",
        "v2-replay/*.json",
        "broker-audit/*.json",
        "broker-audit/*.xml",
        "upgrade-rollback/*.json",
        "integration-*-cleanup/*.json",
        "integration-product-rescue*/*.json",
        "integration-fault-receipts-*/*.json",
        "projection-*/*.json",
        "blank-forms/*.json",
        "tool-diagnostic/*.json",
        "tool-stage-diagnostic/*.json",
        "tool-binding-profile/*.json",
        "product-journey*/*.json",
        "product-journey*/*.png",
        "product-journey*/cleanup/*.json",
        "smoke-01/*.json",
        "smoke-01/*.log",
    ):
        for path in sorted(RUN.glob(pattern)):
            if path.is_file() and not any(
                x in path.name for x in ("private", "test-admin", "model.stdout", "model.stderr")
            ):
                take(path)
    for path in (RUN / "environment-01/before.json", RUN / "environment-01/verified.json"):
        take(path)
    for case in ("cross32", "http-versions", "reverse-condition"):
        take(
            OLD / "actual-union" / ("agent-" + case + ".json"),
            "receipts/historical-a13/agent-" + case + ".json",
        )
    take(OLD / "next-not-sent-cross32.json", "receipts/historical-a13/next-not-sent-cross32.json")
    for name in (
        "V03_RC_EXECUTION_PLAN.md",
        "V03_RC_READINESS_REPORT.md",
        "V03_RC_INTEGRATION_AUDIT.md",
        "V03_RC_CAPABILITY_MATRIX.md",
        "V03_RC_RELEASE_AUDIT.md",
        "V04_ENGINEERING_ROADMAP.md",
        "V03_RC_STATE.json",
        "DATA_NOTICES.md",
    ):
        take(RUN.parents[3] / "docs" / name, "receipts/docs/" + name)
    take(
        RUN.parents[3] / "docs/adr/0050-bounded-release-candidate-and-agentops-roadmap.md",
        "receipts/docs/adr/0050-bounded-release-candidate-and-agentops-roadmap.md",
    )
    take(RUN.parents[3] / "THIRD_PARTY_NOTICES.md", "receipts/THIRD_PARTY_NOTICES.md")
    for name, payload in receipts.items():
        if name.startswith("receipts/docs/") and name.endswith(".md"):
            for link in re.findall(r"\]\(([^)]+)\)", payload.decode("utf8")):
                if "://" not in link and not link.startswith("#"):
                    assert (
                        posixpath.normpath(posixpath.join(posixpath.dirname(name), link.split("#")[0]))
                        in receipts
                    ), (name, link)
    gates = RUN.parents[1] / "e3/rc-final-gates"
    for path in sorted(gates.glob("*")):
        if path.is_file():
            take(path, "receipts/final-gates/" + path.name)
    summary = dict(
        manifest=plan(),
        task_denominator=6,
        actual_metrics=load(RUN / "actual-metrics.json"),
        critical_integrations={
            k: load(RUN / "integration-audit-final.json")[k]
            for k in ("total", "statuses", "critical_total", "critical_pass")
        },
        diagnostics=dict(
            original_paid_root_cause="UNDETERMINED",
            local_stage="5OK/1TIMEOUT; atom binding/Pack deadline",
            sql_cpu="1OK/1TIMEOUT; cProfile overhead",
            parameters_changed=False,
            real_provider_calls=13,
            human=0,
            judge=0,
        ),
        rc_decision=load(RUN / "release-decision.json"),
        human_labels=0,
        judge_calls=0,
        scientific_status="PENDING; no calibration/F1",
        history="Exact frozen receipts retained; no old UNKNOWN reissued",
        notices="Original handbook owned by project. RFC/IETF, NIST and USGS local authorized sources attributed in actual bindings; this ignored package is not publication.",
        other_diagnostics="Full integration failures, cleanup recovery, replay limitations, requests/contexts and blank forms are included; planned NOT_RUN never PASS",
    )
    data = dict(
        revision="portable-owner-review-v1",
        planned_task_keys=[t["key"] for t in tasks],
        tasks=tasks,
        summary=summary,
    )
    outputs = build(data, receipts)
    assert outputs == build(data, receipts)
    for name, payload in outputs.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    result = verify(outputs)
    (output / "verification.json").write_bytes(canonical(result))
    extracted = output.parent / (output.name + "-independent-extraction")
    assert not extracted.exists()
    with zipfile.ZipFile(output / FILES[4]) as archive:
        archive.extractall(extracted)
    assert all((extracted / n).read_bytes() == b for n, b in outputs.items() if n != FILES[4])
    print(json.dumps(dict(**result, independent_extraction_verified=True)), flush=True)


if __name__ == "__main__":
    package(RUN / sys.argv[1])
