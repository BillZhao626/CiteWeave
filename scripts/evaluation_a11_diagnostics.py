"""Freeze exact historical failures, input decomposition and original receipt hashes."""

import hashlib
import json
from copy import deepcopy

from evaluation_e4bc import load
from evaluation_e5b import Store

from citeweave.agent_contract import ToolResult
from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.evaluation.foundation.agent_observation import compact_observation, expand_observation
from citeweave.provider_accounting import serialize_request
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e5b/a11-20261011"
OLD = ROOT / ".runtime/evaluation/e5b/a1-20261011"
BASELINE = "f8c7bc3"


def freeze():
    store = Store(RUN)
    if (RUN / "historical-hashes.json").exists():
        raise ValueError("a11_freeze_already_exists")
    hashes = {}
    for directory in (OLD, ROOT / ".runtime/evaluation/e5b/a01-20261011"):
        for path in sorted(directory.rglob("*")):
            if (
                path.is_file()
                and path.suffix in {".json", ".md", ".txt", ".log", ".html"}
                and path.stat().st_size <= 5_000_000
            ):
                hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    store.write("historical-hashes", hashes)
    for path in sorted((ROOT / ".runtime/evaluation/e5b/a01-20261011/attempt-03").glob("agent-*.json")):
        verify_trace(load(path)["view"])
    for path in sorted((OLD / "attempt-01").glob("agent-*.json")):
        verify_trace(load(path)["view"])
    breakdowns = []
    for task, expected in (
        ("cross-domain", 59027),
        ("partial-answer", 61908),
        ("observation-injection", 55572),
    ):
        original = load(OLD / "attempt-01" / ("agent-" + task + ".json"))
        trace = original["view"]["trace"]
        body = deepcopy(next(e["body"] for e in trace if e["kind"] == "model_request"))
        decision = next(e["raw_message"] for e in trace if e["kind"] == "model_decision")
        body["messages"].append(
            dict(
                role="assistant",
                content=decision.get("content"),
                tool_calls=[{k: v for k, v in c.items() if k != "index"} for c in decision["tool_calls"]],
            )
        )
        evidence, envelopes = [], []
        for e in trace:
            if e["kind"] == "tool_result":
                body["messages"].append(
                    dict(role="tool", tool_call_id=e["result"]["call_id"], content=e["model_observation"])
                )
                evidence.extend(e["result"]["data"].get("evidence", []))
                envelopes.append(e)
        wire = serialize_request(body)
        if len(wire) + 2048 != expected:
            raise ValueError("a11_original_request_reconstruction_drift")
        compact = deepcopy(body)
        for m, e in zip(compact["messages"][-len(envelopes) :], envelopes, strict=True):
            m["content"] = compact_observation(ToolResult.model_validate(e["result"]))
            if expand_observation(m["content"]) != json.loads(e["model_observation"]):
                raise ValueError("a11_roundtrip_failed")
        unique = {e["evidence_id"]: e for e in evidence}
        stats = dict(
            task_id=task,
            kind="EXACT_DERIVED_NOT_SENT",
            original_receipt_sha256=hashlib.sha256(
                (OLD / "attempt-01" / ("agent-" + task + ".json")).read_bytes()
            ).hexdigest(),
            full_wire_bytes=len(wire),
            conservative_input_bytes=expected,
            compact_conservative_bytes=len(serialize_request(compact)) + 2048,
            ceiling=32000,
            message_components=[
                dict(
                    role=m["role"],
                    serialized_bytes=len(serialize_request(m)),
                    content_bytes=len((m.get("content") or "").encode("utf8")),
                )
                for m in body["messages"]
            ],
            tool_declarations_bytes=len(serialize_request(body["tools"])),
            request_outer_serialization_bytes=len(wire)
            - sum(len(serialize_request(m)) for m in body["messages"])
            - len(serialize_request(body["tools"])),
            evidence_members=len(evidence),
            unique_evidence_members=len(unique),
            total_quote_bytes=sum(len(e["quote"].encode()) for e in evidence),
            unique_quote_bytes=sum(len(e["quote"].encode()) for e in unique.values()),
            duplicate_quote_bytes=sum(len(e["quote"].encode()) for e in evidence)
            - sum(len(e["quote"].encode()) for e in unique.values()),
            repeated_shared_fields_bytes=sum(
                len(
                    serialize_request(
                        {k: e[k] for k in ("filename", "document_version_id", "source_sha256", "content_url")}
                    )
                )
                for e in evidence
            ),
            coordinates_identity_and_hash_bytes=sum(
                len(
                    serialize_request(
                        {
                            k: v
                            for k, v in e.items()
                            if k
                            not in {
                                "quote",
                                "filename",
                                "document_version_id",
                                "source_sha256",
                                "content_url",
                            }
                        }
                    )
                )
                for e in evidence
            ),
            raw_receipts_immutable=True,
            byte_roundtrip="BYTE_ROUNDTRIP_VALID",
            real_model_semantics="NOT_VERIFIED",
        )
        store.write(
            "historical-input-" + task,
            dict(**stats, exact_original_body=body, exact_compact_body=compact, original_receipt=original),
        )
        breakdowns.append(stats)
    store.write(
        "historical-diagnostics",
        dict(
            baseline=BASELINE,
            a1_paid_source="5cdd83e54f28c4d7457f23e072b68e0292c6e43d",
            a01_actual_trace_verified=True,
            a1_actual_trace_verified=True,
            frozen_files=len(hashes),
            breakdowns=breakdowns,
            provider_calls=0,
        ),
    )
    print(
        json.dumps(
            dict(
                frozen_files=len(hashes),
                rejected_inputs=[r["conservative_input_bytes"] for r in breakdowns],
                compact_inputs=[r["compact_conservative_bytes"] for r in breakdowns],
            )
        )
    )


if __name__ == "__main__":
    freeze()
