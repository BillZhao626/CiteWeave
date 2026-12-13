"""Provider-free inspection of authoritative prior receipts and input ordering.

No provider, grant, new database, output editing or answer-quality scoring.
Original Run records stay in place; reports reference and hash their bytes.
"""

import argparse
import json
from pathlib import Path

from benchmarks.memory_study import read, save, sha
from citeweave.decision_context import decision_first_messages
from citeweave.provider_accounting import ConservativeThinkingAccounting
from citeweave.settings import ROOT


def inspect(position, accounting):
    outcome = read(position / "outcome.json")
    run = outcome["run_id"]
    root = position.parents[2] / "runs" / run / "provider"
    calls = []
    for request in sorted(root.glob("*/request.json")):
        wire = read(request)
        if "output_schema" not in wire["messages"][1]["content"]:
            continue
        value = json.loads(wire["messages"][1]["content"])
        organized = dict(wire, messages=decision_first_messages(wire["messages"]))
        assert json.loads(organized["messages"][1]["content"]) == value
        baseline_count = accounting.measure(wire)
        candidate_count = accounting.measure(organized)
        calls.append(
            dict(
                original_request=str(request),
                request_sha256=sha(request.read_bytes()),
                original_output=str(request.with_name("output.txt")),
                output_sha256=sha(request.with_name("output.txt").read_bytes()),
                full_json_values_identical=True,
                original_system_preserved_as_suffix=organized["messages"][0]["content"].endswith(
                    wire["messages"][0]["content"]
                ),
                input_bytes_before=sum(len(m["content"].encode("utf8")) for m in wire["messages"]),
                input_bytes_after=sum(len(m["content"].encode("utf8")) for m in organized["messages"]),
                accounting_before=baseline_count,
                accounting_after=candidate_count,
                effective_state_offset_before=wire["messages"][1]["content"].index(
                    '"effective_state_status"'
                ),
                effective_state_offset_after=organized["messages"][1]["content"].index(
                    '"effective_state_status"'
                ),
                state_capabilities=value["effective_state_status"],
                raw_native_decision=read(request.with_name("output.txt")),
                candidate_native_decision=None,
                candidate_answer=None,
                candidate_status="NOT_EXECUTED_BUDGET_POLICY_CONFLICT",
            )
        )
    return dict(position=str(position), run_id=run, original_status=outcome["status"], calls=calls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    args = parser.parse_args()
    if ".runtime" not in args.out.resolve().parts:
        raise ValueError("ignored_runtime_output_required")
    if args.out.exists():
        raise ValueError("new_output_required_no_overwrite")
    accounting = ConservativeThinkingAccounting(args.tokenizer)
    previous = ROOT / ".runtime/product-candidate-final-20261212/validation/L01"
    result = dict(
        provider_requests=0,
        safe_cost_yuan="0",
        frozen_confirmation_sha256=sha((ROOT / "benchmarks/cw01_confirmation.json").read_bytes()),
        confirmation_parents=6,
        confirmation_executed=0,
        strict_candidate=0,
        strict_denominator=6,
        denominator_interpretation="NOT_EXECUTED_COUNTS_AS_MISSING_NOT_MEASURED_ACCURACY",
        budget_conflict=dict(
            policy="benchmarks/product_candidate.py:InteractiveCandidate._activate_authority",
            code="candidate_original_total_ceiling",
            sealed_old_calls=277,
            old_ceiling=300,
            new_independent_authorization_max=48,
            sum_if_improperly_combined=325,
            unused_old_23_not_reused=True,
            grant_issued=False,
        ),
        positions=[inspect(previous / f"turn-{t:02}", accounting) for t in (16, 17)],
        adoption="UNCONFIRMED_DEFAULT_OFF; CW01_PARTIAL",
    )
    save(args.out, result)
    print("CW01_PROVIDER_FREE_DIAGNOSIS", len(result["positions"]), "ZERO_SENDS")


if __name__ == "__main__":
    main()
