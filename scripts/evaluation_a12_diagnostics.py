"""Freeze allowed historical receipts and verify original native-wire identities."""

import hashlib
import json
from copy import deepcopy

from evaluation_e5b import Store

from citeweave.evaluation.foundation.agent_live import verify_trace
from citeweave.settings import ROOT


def replay():
    from citeweave.agent_contract import ToolResult
    from citeweave.agent_research import EvidenceReuse
    from citeweave.evaluation.foundation.agent_observation import expand_observation
    from citeweave.provider_accounting import serialize_request

    records = []
    for path in [OLD / "actual-next-input-diagnostic.json", *sorted(OLD.glob("historical-input-*.json"))]:
        original = json.loads(path.read_bytes())
        body = original.get("body", original.get("exact_compact_body"))
        candidate = deepcopy(body)
        writer, receiver = EvidenceReuse(), EvidenceReuse()
        count = repeated = 0
        for m in candidate["messages"]:
            if m["role"] != "tool":
                continue
            value = json.loads(m["content"])
            if "projection_revision" in value:
                value = expand_observation(m["content"])
            e = value["untrusted_data"].get("evidence", [])
            count += len(e)
            repeated += sum(r["label"] in writer.rows for r in e)
            result = ToolResult(
                call_id=m["tool_call_id"],
                tool="search_evidence",
                status=value["status"],
                validation="historical_projection_only",
                error_code=value["error_code"],
                data=value["untrusted_data"],
            )
            m["content"] = writer.project(result)
            if receiver.expand(m["content"]) != value:
                raise ValueError("a12_historical_projection_not_lossless")
        before, after = len(serialize_request(body)) + 2048, len(serialize_request(candidate)) + 2048
        name = "replay-" + original["task_id"]
        Store(RUN).write(
            name,
            dict(
                body=candidate,
                original_path=path.relative_to(ROOT).as_posix(),
                original_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                original_conservative_bytes=before,
                candidate_conservative_bytes=after,
                member_count=count,
                repeated_members=repeated,
                roundtrip=True,
                status="NOT_SENT",
                provider_calls=0,
                factor="projection only; original prompt/schema/counters unchanged",
                component_bytes={
                    r: sum(len(serialize_request(m)) for m in candidate["messages"] if m["role"] == r)
                    for r in ("system", "user", "assistant", "tool")
                },
                schema_bytes=len(serialize_request(candidate["tools"])),
            ),
        )
        records.append(
            dict(
                task_id=original["task_id"],
                before=before,
                after=after,
                repeated=repeated,
                admitted=after <= 32000,
                status="NOT_SENT",
            )
        )
    Store(RUN).write("context-replay-summary", dict(records=records, provider_calls=0, lossless=True))
    print("A12_LOSSLESS_REPLAY", records, flush=True)


RUN = ROOT / ".runtime/evaluation/e5b/a12-20261011"
OLD = ROOT / ".runtime/evaluation/e5b/a11-20261011"
A01 = ROOT / ".runtime/evaluation/e5b/a01-20261011"


def freeze():
    historical, traces = {}, []
    for root in (OLD, A01):
        for path in sorted(root.rglob("*")):
            if (
                path.is_file()
                and path.suffix in {".json", ".md", ".html", ".txt", ".log", ".xml", ".zip"}
                and path.name not in {"test-admin.json", "browser-private.json", "workspace-private.json"}
            ):
                historical[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.glob("attempt-*/agent-*.json")):
            row = json.loads(path.read_bytes())
            if "view" in row:
                view = verify_trace(row["view"])
                traces.append(
                    dict(
                        path=path.relative_to(ROOT).as_posix(),
                        status=view.status,
                        requests=len(view.provider),
                    )
                )
    Store(RUN).write("historical-hashes", historical)
    Store(RUN).write("historical-native-verification", dict(traces=traces, verified=True, provider_calls=0))
    print("A12_HISTORY_FROZEN", len(historical), "ACTUAL_TRACES", len(traces), flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    replay() if args.replay else freeze()
