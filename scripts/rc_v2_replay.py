"""Replay exact retained inputs; derivative bodies are never model-consumption proof."""

import copy
import hashlib
import json
from types import SimpleNamespace

from evaluation_e4bc import load
from evaluation_e5b import Store
from rc_readiness import OLD, RUN

from citeweave.agent_closure import ClosureTools
from citeweave.agent_contract import AgentView, ToolResult
from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.provider_accounting import serialize_request


def run():
    store = Store(RUN / "v2-replay")
    rows = []
    for case in ("cross32", "http-versions", "reverse-condition"):
        path = OLD / "actual-union" / ("agent-" + case + ".json")
        view = AgentView.model_validate(load(path)["view"])
        verify_trace(view.model_dump(mode="json"))
        requests = [e for e in view.trace if e["kind"] == "model_request"]
        original = OLD / "next-not-sent-cross32.json" if case == "cross32" else path
        base = load(original)["body"] if case == "cross32" else requests[-1]["body"]
        inventory = json.loads(base["messages"][3]["content"].split("\n", 1)[1])
        tools = ClosureTools(inventory["scope"]["workspace_id"], view.request.scope, None)
        for event in view.trace:
            if event["kind"] == "tool_result":
                tools.inventory.observe(ToolResult.model_validate(event["result"]))
                tools.receipts.append(dict(proposal=event["proposal"], result=event["result"]))
                for evidence in event["result"]["data"].get("evidence", []):
                    tools.citations[evidence["evidence_id"]] = SimpleNamespace(label=evidence["label"])
        body = copy.deepcopy(base)
        body["messages"][3] = tools.inventory_message()
        events = []
        tools.prepare(
            body,
            view.request,
            2 if case == "cross32" else 3,
            events.append,
            "a13-3072" if case == "http-versions" else "a13-2048",
        )
        working = events[-1]
        projection = working["projection"]
        assert projection is not None
        acquired = {e["label"] for r in tools.receipts for e in r["result"]["data"].get("evidence", [])}
        visible = {e["label"] for e in projection["evidence"]}
        omitted = {e["label"] for e in projection["omitted_evidence"]}
        assert acquired == visible | omitted and not visible & omitted
        old = load(OLD / ("candidate-working-set-v2-" + case + ".json"))
        row = dict(
            task_id=case,
            status="NOT_SENT",
            provider_calls=0,
            source_receipt=str(original.relative_to(OLD)),
            source_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),
            original_body=base,
            body=body,
            wire_sha256=hashlib.sha256(serialize_request(body)).hexdigest(),
            working_set=working,
            acquired_labels=sorted(acquired),
            omitted_labels=sorted(omitted),
            headroom=working["hard_limit"] - working["actual_conservative_bytes"],
            historical_candidate_mode=old["working_set"]["mode"],
            historical_candidate_limitation="cross32 used last SENT body rather than exact next NOT_SENT body; visible_labels inventory alone did not prove those rows were serialized. Old artifact immutable."
            if case == "cross32"
            else "Final request identity available; derivative still never sent",
            real_consumption="NOT_VERIFIED_BY_REPLAY",
            necessary_clause_semantic_completeness="AI assessment required; membership is not semantic coverage",
        )
        store.write(case, row)
        rows.append({k: row[k] for k in ("task_id", "status", "headroom", "historical_candidate_mode")})
    store.write("summary", dict(rows=rows, physical_requests=0, historical_changes=0))
    print("EXACT_V2_REPLAY", len(rows), "NOT_SENT", flush=True)


if __name__ == "__main__":
    run()
