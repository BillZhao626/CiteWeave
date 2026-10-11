"""Finite delivery diagnostics over immutable actual receipts; zero Provider dispatch."""

import hashlib
import re

from evaluation_a12_diagnostics import RUN
from evaluation_e4bc import load
from evaluation_e5b import Store

from citeweave.settings import ROOT


def main():
    root = RUN / "attempt-01"
    view = load(root / "agent-http-versions.json")["view"]
    window = next(
        e["result"]["data"]
        for e in view["trace"]
        if e["kind"] == "tool_result" and e["result"]["tool"] == "read_evidence_span"
    )
    children = window["context_window"]["child_ids"]
    evidence = window["evidence"]
    physical = load(RUN / "source-inspect-02/physical-source-diagnostic.json")["records"][0]
    if len(children) != len(evidence) or any(len(c["atoms"]) != 1 for c in physical["physical_children"]):
        raise ValueError("a12_stage_membership_unproven")
    mapping = dict(zip(children, [e["evidence_id"] for e in evidence], strict=True))
    targets = {
        e["evidence_id"]: e
        for e in evidence
        if re.search(
            r"methods MUST|\- PUT|\- DELETE|\- POST|same as in the Request-URI|SHOULD invalidate", e["quote"]
        )
    }
    rows = []
    for p in sorted(root.glob("retrieval-http-versions-*.json")):
        d = load(p)
        candidates = [c for component in d["components"] for c in component["candidates"]]
        pool = {eid for c in candidates for eid in c["evidence_ids"]}
        bge = {eid for c in candidates if c.get("bge") for eid in c["evidence_ids"]}
        pack = {s["evidence_id"] for component in d["components"] for s in component["pack"]["spans"]}
        branch = {
            name: {
                mapping[h["id"]]
                for o in d["branch_observations"]
                if o["branch"] == name
                for h in o["hits"]
                if h["id"] in mapping
            }
            for name in ("dense", "bm25")
        }
        rows.append(
            dict(
                path=p.relative_to(ROOT).as_posix(),
                query=d["query"],
                scope=d["scope"],
                actual_candidates=len(candidates),
                targets=[
                    dict(
                        evidence=e,
                        quote=targets[e]["quote"],
                        dense=e in branch["dense"],
                        bm25=e in branch["bm25"],
                        rrf_pool=e in pool,
                        bge_candidate=e in bge,
                        evidence_pack=e in pack,
                    )
                    for e in targets
                ],
                structure="FALLBACK_PAGE/partition; seed-only expansion; not authored section",
                limits="RFC2616 actual one-atom children proved on exact physical restore. No full pre-pool membership or historical stage inferred outside recorded hits.",
            )
        )
    Store(RUN).write(
        "retrieval-stage-diagnostics",
        dict(
            provider_calls=0,
            actual_queries=rows,
            actual_forward_window=window,
            conclusion="Source identity correct; necessary RFC2616 body acquired autonomously via forward30, but next33437 input not sent. Raw actual branch/BGE/Pack records remain included; no retrieval-ranking/default change.",
            cross_document="43/40 and43/48 initial evidence members. Correct actual aliases, large distinct text/identity sets; dedup cannot remove unique facts. Additional planning amplifies input.",
            normative="Real reads acquire SHOULD/SHOULD NOT/MUST NOT full conditions and later requests consume them; final protocol fails.",
            quote="RFC3339 all numeric conditions and page conversion present; false missing-opening assertion and exact-visible-quote violations remain.",
        ),
    )
    Store(RUN).write(
        "delivery-attempts",
        dict(
            provider_free=True,
            failures=[
                dict(
                    attempt="source-inspect-01",
                    classification="KeyError:id",
                    input_script="source-inspect-01-script.py",
                    stage="immutable block key was block_id; fixed in02",
                    full_original_console="NOT_SAVED; do not infer complete original stderr",
                    owned_cleanup="finally context; final resource verification required",
                ),
                dict(
                    attempt="source-controls-01",
                    classification="ValueError; label association conflict in diagnostic seeding",
                    stage="three window results saved; second exact anchor seeding failed before candidate tool result; repaired with candidate.remember in02",
                    paid_calls=0,
                ),
                dict(
                    attempt="workspace-browser-01",
                    classification="UTF8 CJS read attempted with GBK; Node file missing",
                    stage="setup and browser failed; process stdout/stderr retained; owned DB removed",
                    repair="explicit UTF8 copy; workspace-browser02 PASS",
                ),
            ],
            original_paid_tasks="8 FAILED; never overwritten or redispatched",
            output_lengths="18 transports completed; no length finish; complex pair lacks final due input gate; no increased-output quality benefit established",
            v2_iterations="Derived hash and short-prompt replays01/02 still exceed cross-2048 ceiling;03/04 retained final inputs below ceiling, near-limit final guard enabled. All NOT_SENT.",
            formal_human=0,
            judge=0,
        ),
    )
    historical = load(RUN / "historical-hashes.json")
    assert all(
        hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha for name, sha in historical.items()
    )
    frozen = load(RUN / "actual-frozen-hashes.json")
    assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == sha for name, sha in frozen.items())
    Store(RUN).write(
        "historical-final-verification",
        dict(
            passed=True,
            historical_files=len(historical),
            actual_files=len(frozen),
            limits="Explicit allowlisted receipt subset; excludes private configuration/binary secrets. No full historical DB recovery claim.",
            provider_calls=0,
        ),
    )
    print("A12_DELIVERY_DIAGNOSTICS_AND_HASHES_PASS", flush=True)


if __name__ == "__main__":
    main()
