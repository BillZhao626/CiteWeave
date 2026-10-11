"""Full same-receipt Owner package, all planned RAG/Agent/Judge states, no labels invented."""

import argparse
import json
from pathlib import Path

from evaluation_e4bc import load
from evaluation_e5b import ORDER, Store, manifest
from evaluation_e5b_live import AGENT_CASES, JUDGE_CASES, plans

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.portable_review import build, sha, verify
from citeweave.provider_accounting import request_hash

METHODS = (
    "Deterministic",
    "AI Provisional",
    "Owner Development Review",
    "Human Reviewed",
    "Uncalibrated Judge",
    "Calibrated Judge",
)


def package(root, out, agent_root=None, judge_root=None):
    agent_root = agent_root or root
    judge_root = judge_root or agent_root
    if out.exists():
        raise ValueError("e5b_fresh_review_required")
    receipts, tasks = {}, []

    def take(path):
        if path.is_relative_to(root):
            name = "receipts/" + path.relative_to(root).as_posix()
        elif path.is_relative_to(agent_root):
            name = "receipts/a0-continuation/" + path.relative_to(agent_root).as_posix()
        else:
            name = "receipts/judge-completion/" + path.relative_to(judge_root).as_posix()
        receipts[name] = path.read_bytes()
        return name

    def binding(name, source, target):
        return dict(receipt=name, sha256=sha(receipts[name]), receipt_pointer=source, task_pointer=target)

    frozen = load(root / "manifest.json")
    if frozen != json.loads(json.dumps(manifest())):
        raise ValueError("e5b_review_manifest_drift")
    all_sources = frozen["dataset"]["sources"]
    for filename in (
        "manifest.json",
        "configuration.json",
        "certificate.json",
        "restore-verified.json",
        "budget-final.json",
    ):
        if (root / filename).exists():
            take(root / filename)
    # Projection writes JSON only: no incomplete subordinate HTML workbenches.
    if not all(
        (agent_root / ("packet-" + arm + "-" + tid + ".json")).exists()
        for arm in frozen["arms"]
        for tid in ORDER
    ):
        plans(root, Store(root / "review-projection-repair"))
        projection_root = root / "review-projection-repair"
    else:
        projection_root = agent_root
    by_pair = {}
    ai_path = agent_root / "ai-provisional-rag-review.json"
    ai = load(ai_path) if ai_path.exists() else None
    ai_name = take(ai_path) if ai else None
    for arm in frozen["arms"]:
        for tid in ORDER:
            path = root / arm / ("execution-" + tid + ".json")
            row, name = load(path), take(path)
            key = "rag/" + arm + "/" + tid
            original = next(t for t in frozen["dataset"]["tasks"] if t["id"] == tid)
            providers, binds, contexts, interpretation = row.get("provider", []), [], [], []
            raw, raw_index = None, None
            for i, phase in enumerate(providers):
                request_path = root / arm / ("request-" + phase["call_id"] + ".json")
                wire, request_name = load(request_path), take(request_path)
                if request_hash(wire) != phase["request_sha256"]:
                    raise ValueError("e5b_review_actual_request_hash")
                if phase["purpose"] == "generation":
                    contexts = wire["messages"]
                    binds.append(binding(request_name, "/messages", "/actual_generation_context"))
                    raw, raw_index = phase["text"], i
                    if (
                        row.get("component_traces")
                        and digest(contexts) != row["component_traces"][0]["generation_messages_sha256"]
                    ):
                        raise ValueError("e5b_review_actual_generation_binding")
                else:
                    interpretation.append(
                        dict(actual_request=wire, raw_response=phase["text"], transport=phase["status"])
                    )
            accepted = row.get("readback", {}).get("accepted")
            result = accepted["result"] if accepted else {}
            visible = result.get("text")
            if raw is not None:
                binds.append(binding(name, f"/provider/{raw_index}/text", "/raw_answer"))
            if visible is not None:
                binds.append(binding(name, "/readback/accepted/result/text", "/visible_answer"))
            packet_path = projection_root / ("packet-" + arm + "-" + tid + ".json")
            packet = load(packet_path)
            take(packet_path)
            plan_path = projection_root / ("plan-" + arm + "-" + tid + ".json")
            plan = load(plan_path) if plan_path.exists() else None
            if plan:
                take(plan_path)
                for excerpt in plan["judge_input"]["authorized_excerpts"]:
                    # Exact source/version/span/quote verified by actual_review_plan from actual wire.
                    if not any(
                        excerpt["quote"] in message["content"]
                        or excerpt["quote"]
                        in json.dumps(json.loads(message["content"].split("\n", 1)[-1]), ensure_ascii=False)
                        for message in contexts
                        if message["role"] == "user"
                    ):
                        # JSON escaping can encode newlines; structured membership is checked below.
                        prompt = json.loads(contexts[1]["content"].split("\n", 1)[1])
                        if not any(e["text"] == excerpt["quote"] for e in prompt["evidence"]):
                            raise ValueError("e5b_review_unseen_context")
            evaluation = {method: "PENDING" for method in METHODS}
            evaluation["Deterministic"] = dict(
                execution_status=row["status"],
                physical_citation_validity="ACCEPTED_ONLY" if row.get("accepted") else "NOT_ACCEPTED",
                context_request_hashes_verified=True,
                necessary_aspects=packet["aspects"],
                support_groups=packet["groups"],
                source_reference=packet["proposed_gold"],
                component_traces=row.get("component_traces", []),
                rule_scores=load(projection_root / ("rule-scores-" + arm + "-" + tid + ".json"))
                if (projection_root / ("rule-scores-" + arm + "-" + tid + ".json")).exists()
                else "MISSING",
            )
            evaluation["AI Provisional"] = dict(
                atomic_claims=plan["judge_input"]["planned_claims"] if plan else {},
                segmentation="BOUND_SENTENCE_PROPOSALS_ATOMICITY_NOT_VERIFIED",
                necessary_aspects=packet["aspects"],
                actual_context_excerpts=plan["judge_input"]["authorized_excerpts"] if plan else [],
                factual_correctness="PENDING",
                answer_completeness="PENDING",
                actual_context_support="PENDING",
                citation_support="PENDING",
                source_attribution="PENDING",
                history_correctness="PENDING",
                critical_errors="PENDING",
            )
            task = dict(
                key=key,
                identity=dict(
                    task_id=tid,
                    experiment_id=frozen["id"],
                    arm=arm,
                    source_commit=load(root / "certificate.json")["binding"]["release_commit"],
                    execution_id=row.get("run_id"),
                    status=row["status"],
                    task=original,
                    dataset_sha256=row.get("dataset_sha256"),
                    source=all_sources,
                    gold=packet["proposed_gold"],
                    rubric=frozen["preregistration_gold"],
                    configuration=load(root / arm / "configuration.json"),
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    question=original["question"],
                    interpretation_and_actual_history_requests=interpretation,
                    expected_head=row.get("expected_head"),
                    durable_readback=row.get("readback"),
                    failure_reason=row.get("reason") or row.get("error_code"),
                ),
                raw_answer=raw,
                visible_answer=visible,
                actual_generation_context=contexts,
                evaluation=evaluation,
                agent_trace=[],
                before_after={},
                bindings=binds,
            )
            task["identity_binding"] = dict(
                receipt=name,
                task_id=tid,
                arm=arm,
                receipt_task_pointer="/task_id",
                receipt_execution_pointer="/run_id" if row.get("run_id") else None,
            )
            if ai:
                index = next(i for i, v in enumerate(ai["rows"]) if v["key"] == key)
                assessed = ai["rows"][index]
                if assessed["execution_sha256"] != digest(row) or assessed["output_sha256"] != digest(
                    visible
                ):
                    raise ValueError("e5b_ai_review_execution_conflict")
                for claim in assessed["atomic_claims"]:
                    if (
                        claim["answer_sha256"] != digest(visible)
                        or visible[claim["answer_start_offset"] : claim["answer_end_offset"]]
                        != claim["raw_answer_quote"]
                    ):
                        raise ValueError("e5b_ai_claim_answer_offset_conflict")
                evaluation["AI Provisional"] = assessed
                binds.append(binding(ai_name, f"/rows/{index}", "/evaluation/AI Provisional"))
            tasks.append(task)
            by_pair[arm, tid] = task
    for tid in ORDER:
        before, after = by_pair["baseline", tid], by_pair["candidate", tid]
        histories = [
            json.loads(
                t["actual_input"]["interpretation_and_actual_history_requests"][0]["actual_request"][
                    "messages"
                ][1]["content"]
            )["candidate_history"]
            for t in (before, after)
        ]
        history_facts = [
            [
                dict(original_question=s["original_question"], signals=s["signals"], scope=s["scope"])
                for g in h["groups"]
                for s in g["sources"]
            ]
            for h in histories
        ]
        evidence = [
            json.loads(t["actual_generation_context"][1]["content"].split("\n", 1)[1])["evidence"]
            if t["actual_generation_context"]
            else None
            for t in (before, after)
        ]
        comparison = dict(
            baseline_raw_answer=before["raw_answer"],
            candidate_raw_answer=after["raw_answer"],
            baseline_context=before["actual_generation_context"],
            candidate_context=after["actual_generation_context"],
            baseline_status=before["identity"]["status"],
            candidate_status=after["identity"]["status"],
            source_task_gold_rubric_same=True,
            physical_policy_only_config_variable=True,
            history_input_bytes_equal=histories[0] == histories[1],
            history_structured_facts_equal=history_facts[0] == history_facts[1],
            actual_generation_evidence_text_equal=evidence[0] == evidence[1] if all(evidence) else None,
            closed_loop=tid == ORDER[1],
            complete_answer_pair=before["visible_answer"] is not None and after["visible_answer"] is not None,
            quality_difference="PENDING actual Owner/Human review; no controlled semantic winner",
            latency_cost_receipts=[before["identity"]["receipt"], after["identity"]["receipt"]],
            uncertainty="One stochastic sample per arm, shared exposed Development Gold, provider alias unpinnable; closed-loop predecessor may differ",
        )
        before["before_after"] = after["before_after"] = comparison
    for identity, goal in AGENT_CASES:
        path = agent_root / ("agent-" + identity + ".json")
        row, name = load(path), take(path)
        view = row.get("view")
        if view:
            verify_trace(view)
        trace = view["trace"] if view else []
        raw = next(
            (
                e["raw_message"]["content"]
                for e in reversed(trace)
                if e["kind"] == "model_decision" and not e["raw_message"].get("tool_calls")
            ),
            None,
        )
        raw_index = next(
            (
                i
                for i in range(len(trace) - 1, -1, -1)
                if trace[i]["kind"] == "model_decision" and not trace[i]["raw_message"].get("tool_calls")
            ),
            None,
        )
        visible = view.get("final_answer") if view else None
        contexts = [e["body"]["messages"] for e in trace if e["kind"] == "model_request"]
        # Contexts are an exact deterministic projection of bound actual request events.
        context_name = "receipts/agent-context-" + identity + ".json"
        receipts[context_name] = canonical(
            dict(messages=contexts, source_receipt=name, source_receipt_sha256=sha(receipts[name]))
        )
        binds = [binding(context_name, "/messages", "/actual_generation_context")] if contexts else []
        if trace:
            binds.append(binding(name, "/view/trace", "/agent_trace"))
        if raw is not None:
            binds.append(binding(name, f"/view/trace/{raw_index}/raw_message/content", "/raw_answer"))
        if visible is not None:
            binds.append(binding(name, "/view/final_answer", "/visible_answer"))
        evaluation = {method: "PENDING" for method in METHODS}
        score_path = agent_root / ("agent-evaluation-" + identity + ".json")
        if score_path.exists():
            evaluation["Deterministic"] = load(score_path)
            take(score_path)
        evaluation["AI Provisional"] = dict(
            task_outcome="NOT_MEASURED",
            evidence_support="PENDING",
            fault=row.get("fault"),
            native_function_call_proposals=sum(
                len(e["raw_message"].get("tool_calls") or []) for e in trace if e["kind"] == "model_decision"
            ),
            actual_tool_executions=sum(e["kind"] == "tool_result" for e in trace),
            actual_tool_successes=sum(
                e["kind"] == "tool_result" and e["result"]["status"] == "OK" for e in trace
            ),
            complete_lifecycle_is_not_semantic_success=True,
        )
        tasks.append(
            dict(
                key="agent/" + identity,
                identity=dict(
                    task_id=identity,
                    experiment_id=frozen["id"],
                    execution_id=view["id"] if view else None,
                    source_commit=row.get("source_commit"),
                    status=row["status"],
                    source=all_sources,
                    configuration=dict(
                        source_certificate=load(agent_root / "certificate.json"),
                        actual_model_requests=[e["body"] for e in trace if e["kind"] == "model_request"],
                    ),
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    goal=goal,
                    actual_request=view["request"] if view else None,
                    error=row.get("error_class") or (view or {}).get("error_code"),
                ),
                raw_answer=raw,
                visible_answer=visible,
                actual_generation_context=contexts,
                evaluation=evaluation,
                agent_trace=trace,
                before_after={},
                bindings=binds,
                identity_binding=dict(
                    receipt=name,
                    task_id=identity,
                    arm=None,
                    receipt_task_pointer="/task_id",
                    receipt_execution_pointer="/view/id" if view else None,
                ),
            )
        )
    for arm, tid in JUDGE_CASES:
        current_judge_root = (
            judge_root if (judge_root / ("judge-" + arm + "-" + tid + ".json")).exists() else agent_root
        )
        path = current_judge_root / ("judge-" + arm + "-" + tid + ".json")
        row, name = load(path), take(path)
        evaluation = {method: "PENDING" for method in METHODS}
        evaluation["Uncalibrated Judge"] = row
        raw, contexts, binds = None, [], []
        if row.get("call_id"):
            p = current_judge_root / ("provider-result-" + row["call_id"] + ".json")
            receipt, provider_name = load(p), take(p)
            raw = receipt["text"]
            wire_path = current_judge_root / ("request-" + row["call_id"] + ".json")
            wire, wire_name = load(wire_path), take(wire_path)
            if request_hash(wire) != receipt["request_sha256"]:
                raise ValueError("e5b_judge_request_identity")
            plan_path = current_judge_root / ("judge-plan-" + arm + "-" + tid + ".json")
            actual_plan, plan_name = load(plan_path), take(plan_path)
            if (
                receipt["call_id"] != row["call_id"]
                or receipt["task_id"] != arm + "-" + tid
                or receipt["plan"]["sha256"] != digest(actual_plan)
                or actual_plan["judge_input"]["task"]["id"] != tid
            ):
                raise ValueError("e5b_judge_plan_execution_conflict")
            contexts = wire["messages"]
            binds.extend(
                [
                    binding(provider_name, "/text", "/raw_answer"),
                    binding(wire_name, "/messages", "/actual_generation_context"),
                    binding(plan_name, "", "/actual_input/plan"),
                ]
            )
            if not row.get("control"):
                by_pair[arm, tid]["evaluation"]["Uncalibrated Judge"] = row
        tasks.append(
            dict(
                key="judge/" + arm + "/" + tid,
                identity=dict(
                    task_id=row["task_id"],
                    original_task_id=tid,
                    arm=arm,
                    execution_id=row.get("call_id"),
                    status=row.get("result", {}).get("status", row.get("status")),
                    transport_status=row.get("transport"),
                    source_commit=load(current_judge_root / "certificate.json")["binding"]["release_commit"]
                    if row.get("call_id")
                    else None,
                    experiment_id=frozen["id"],
                    calibration="UNCALIBRATED",
                    receipt=name,
                    receipt_sha256=sha(receipts[name]),
                ),
                actual_input=dict(
                    plan=load(current_judge_root / ("judge-plan-" + arm + "-" + tid + ".json"))
                    if row.get("call_id")
                    else None,
                    reason=row.get("reason"),
                ),
                raw_answer=raw,
                visible_answer=None,
                actual_generation_context=contexts,
                evaluation=evaluation,
                agent_trace=[],
                before_after={},
                bindings=binds,
                identity_binding=dict(
                    receipt=name,
                    task_id=row["task_id"],
                    arm=None,
                    receipt_task_pointer="/task_id",
                    receipt_execution_pointer="/call_id" if row.get("call_id") else None,
                ),
            )
        )
    summary = dict(
        experiment=frozen["id"],
        full_planned_denominator=dict(rag=8, agent=6, judge=4),
        budget=load(judge_root / "summary.json")
        if (judge_root / "summary.json").exists()
        else "See budget-final receipt",
        human_labels=0,
        owner_development_review="PENDING",
        judge="UNCALIBRATED",
        accuracy="NOT_MEASURED",
        f1="NOT_MEASURED",
        immutable_source=load(root / "certificate.json"),
        data_custody="Original local ignored receipts preserved; no publication",
        source_licenses=all_sources,
        actual_context="Only exact actual request messages; Gold excerpts are separately labeled",
        scientific_claim="No certified benchmark or causal quality winner",
        cost_summary=load(judge_root / "cost-summary.json")
        if (judge_root / "cost-summary.json").exists()
        else "See exact per-call usage and reservations",
    )
    data = dict(
        revision="portable-owner-review-v1",
        summary=summary,
        planned_task_keys=[t["key"] for t in tasks],
        tasks=tasks,
    )
    if agent_root != root:
        for filename in (
            "continuation-plan.json",
            "certificate.json",
            "grant.json",
            "budget-final.json",
            "summary.json",
        ):
            take(agent_root / filename)
        for filename in (
            "failure.json",
            "agent-single.json",
            "agent-multi.json",
            "agent-direct.json",
            "agent-no-evidence.json",
            "agent-unauthorized.json",
            "agent-tool-failure.json",
        ):
            if (root / filename).exists():
                take(root / filename)
        data["summary"]["ordinary_setup_failure"] = (
            "Initial missing local model adapter, no Agent admission or dispatch. Original NOT_RUN receipts retained; only never-admitted tasks continued under parent-deducted budget. RAG source and all eight turns unchanged."
        )
    if judge_root != agent_root:
        for filename in (
            "completion-plan.json",
            "certificate.json",
            "grant.json",
            "budget-final.json",
            "summary.json",
            "judge-heldout-control.json",
        ):
            if (judge_root / filename).exists():
                take(judge_root / filename)
    for derivative_root in (agent_root, judge_root):
        for path in derivative_root.glob("*provider-free*.json"):
            take(path)
        for filename in (
            "cost-summary.json",
            "browser-readonly-result.json",
            "actual-rag-metrics.json",
            "failure.json",
            "browser-process.json",
        ):
            if (derivative_root / filename).exists():
                take(derivative_root / filename)
    outputs = build(data, receipts)
    if outputs != build(data, receipts):
        raise ValueError("e5b_review_nondeterministic")
    out.mkdir(parents=True)
    for name, payload in outputs.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    (out / "verification.json").write_bytes(canonical(verify(outputs)))
    print(json.dumps(verify(outputs)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--agent-attempt", type=Path)
    parser.add_argument("--judge-attempt", type=Path)
    args = parser.parse_args()
    package(args.attempt, args.output, args.agent_attempt, args.judge_attempt)
