"""Fresh diagnostic scoring, bounded dimensions, no historical UNKNOWN replay."""

import asyncio

from evaluation_development_judge import judge_one
from evaluation_e4a import answer_form
from real_e2e_environment import load
from real_e2e_judge_geometry import geometry_projection
from real_e2e_scoring import review_plan
from real_e2e_wire import RecordingTransport
from real_retrieval_baseline import DATA

from citeweave.evaluation.foundation.contracts import Rubric, digest
from citeweave.evaluation.foundation.hybrid import ReviewPlan, blind_judge_request
from citeweave.evaluation.foundation.judge_partition import bind_batch_output, partition_plan
from citeweave.llm import DeepSeekProvider
from citeweave.settings import ROOT


def judge_campaign(data, rows, store, budget, account, guard):
    rubric = Rubric.model_validate(load(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/core-development/rubric.json"))
    prompt = (ROOT / "prompts/evaluation-judge-predicate-v4.txt").read_text("utf8")
    prompt += "\nScore ONLY the declared batch units. Return compact JSON; each reference <=120 characters. The full output remains visible for contradictions. Source reference is not actual model context. No prose outside JSON."
    cases = {c.task.id: c for c in data.cases}
    from citeweave.evaluation.foundation.dataset_preparation import load_preparation

    candidates = load_preparation(store.root.parent / "owner-decisions-v2/candidate-dataset.json")
    for case in candidates.cases:
        if case.task.id in cases and cases[case.task.id].task == case.task:
            cases[case.task.id] = case
    results, stop = [], None
    manifest = load(store.root / "manifest.json")
    primary_arm = manifest.get("primary_arm", "repair")
    for row in [r for r in rows if r["arm"] == primary_arm]:
        key = row["arm"] + "-" + row["case_id"]
        item = dict(
            case_id=row["case_id"], arm=row["arm"], status="NOT_RUN", batches=[], human="HUMAN_PENDING"
        )
        if not row.get("accepted"):
            item["reason"] = "actual_final_missing"
            results.append(item)
            continue
        plan = review_plan(data, cases[row["case_id"]], row, rubric, prompt)
        projected, removed = geometry_projection(list(plan.judge_input.authorized_excerpts))
        raw = plan.model_dump(mode="json")
        raw["judge_input"]["authorized_excerpts"] = projected
        raw["judge_input"]["evidence"].update(version="geometry-elided-1", sha256=digest(projected))
        plan = ReviewPlan.model_validate(raw)
        store.write("plan-" + key, plan)
        store.write("owner-form-" + key, answer_form(plan))
        store.write("projection-" + key, dict(removed=removed, original=row, expansion_equal=True))
        batches = partition_plan(plan)
        # Round-robin metrics across cases is scheduled below; every planned
        # unit is retained even when the finite request cap prevents dispatch.
        for n, batch in enumerate(batches):
            bid = key + "-batch-" + str(n)
            blind = blind_judge_request(batch, rubric, prompt_text=prompt)
            blind = bind_batch_output(batch, blind)
            blind["source_reference"] = {
                s: "\n".join(
                    b.id + ": " + b.text
                    for m in data.materials
                    if m.source.id == s
                    for b in m.blocks
                    if b.page in {e.page_number for e in plan.gold_packet.evidence if e.source_id == s}
                )
                for s in cases[row["case_id"]].task.source_ids
            }
            blind["reference_role"] = "PROVISIONAL Gold source pages; not actual generation evidence."
            store.write("plan-" + bid, batch)
            store.write("owner-form-" + bid, answer_form(batch))
            store.write("blind-" + bid, blind)
            item["batches"].append(dict(id=bid, status="NOT_RUN", units=batch.units))
        results.append(item)
    priority = (
        "h3-control-stream",
        "quic-rtt-sample",
        "mqtt-qos2-transaction-boundary",
        "mqtt-receive-quota",
        "cache-auth-stale",
        "h3-goaway-retry",
    )
    ordering = sorted(
        results, key=lambda r: next((i for i, p in enumerate(priority) if r["case_id"].endswith(p)), 99)
    )
    for n in range(max((len(r["batches"]) for r in results), default=0)):
        for item in ordering:
            if n >= len(item["batches"]):
                continue
            b = item["batches"][n]
            bid = b["id"]
            if stop or budget.summary()["judge_calls"] >= budget.grant.judge_calls:
                b["reason"] = stop or "remaining_owner_judge_request_cap"
                continue
            budget.active_case = item["arm"] + ":" + item["case_id"]
            try:
                result = asyncio.run(
                    judge_one(
                        ReviewPlan.model_validate(load(store.root / ("plan-" + bid + ".json"))),
                        load(store.root / ("blind-" + bid + ".json")),
                        budget,
                        account,
                        store,
                        bid,
                        prompt=prompt,
                        output_limit=4096,
                        input_limit=32000,
                        guard=guard,
                        provider_factory=lambda **kw: DeepSeekProvider(
                            transport=RecordingTransport(store), **kw
                        ),
                    )
                )
                b.update(result)
                b["status"] = result["result"]["status"]
            except Exception as exc:
                b.update(status="BLOCKED", error_class=type(exc).__name__)
            if any(s in {"RESERVED", "DISPATCHED", "UNKNOWN"} for s in budget.summary()["states"].values()):
                stop = "new_campaign_unresolved_transport_guard"
            print("BOUNDED_JUDGE", bid, b["status"], flush=True)
    for item in results:
        done = [b for b in item["batches"] if b["status"] == "SCORED"]
        item["status"] = (
            "SCORED" if done and len(done) == len(item["batches"]) else "PARTIAL" if done else "NOT_RUN"
        )
        store.write("judge-logical-" + item["arm"] + "-" + item["case_id"], item)
    store.write("judge-summary", results)
    # Read the actual durable run before the ingestion owner removes its DB.
    # This does not submit a task or contact a model/provider.
    from uuid import UUID

    from real_e2e_browser import verify

    from citeweave.agent_closure import RecoveryClosureTools
    from citeweave.agent_service import AgentService

    manifest = load(store.root / "manifest.json")
    binding = manifest["bindings"][0]
    runtime = AgentService(
        retriever=None,
        budget=budget,
        source_identity=dict(manifest=digest(manifest), head=manifest["head"]),
        max_tasks=8,
        tools_factory=RecoveryClosureTools,
        context_profile="a13-2048",
    )
    verify(UUID(binding["workspace_id"]), UUID(binding["kb_id"]), rows, store, runtime, arm=primary_arm)
