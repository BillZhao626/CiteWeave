"""Frozen API-only product validation. Default is a zero-request preparation check."""

import argparse
import time
from pathlib import Path

import httpx

from benchmarks import memory_study as base
from benchmarks.product_candidate import OwnerAuthorization
from citeweave.settings import ROOT

CASES = ROOT / "benchmarks/product_candidate_validation.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--task", choices=["PC01", "F02", "L01", "R08", "R05", "F05"], required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--screening-decision", type=Path)
    args = parser.parse_args()
    if not args.root.resolve().is_relative_to(ROOT / ".runtime"):
        raise ValueError("ignored_product_root_required")
    spec, service = base.read(CASES), base.read(args.root / "service.json")
    cases = {c["id"]: c for c in spec["screening"]}
    cases["L01"], cases["R08"] = spec["long_conversation"], spec["heldout"]
    if args.task in {"R05", "F05"}:
        supplement = base.read(ROOT / "benchmarks/product_crossdomain_cases.json")
        cases.update({c["id"]: c for c in supplement["cases"]})
    case = cases[args.task]
    turns = case.get("turns") or [case]
    print("FROZEN_PRODUCT_TASK", args.task, "TURNS", len(turns), "EXECUTE", args.execute, flush=True)
    if not args.execute:
        return
    owner = OwnerAuthorization.model_validate(base.read(args.root / "owner-authorization.json"))
    if (
        owner.manifest_sha256 != service["manifest_sha256"]
        or owner.journal_directory.resolve() != args.root.resolve()
    ):
        raise ValueError("product_validation_authority_identity")
    if args.task in {"L01", "R08", "R05", "F05"}:
        decision = base.read(args.screening_decision) if args.screening_decision else {}
        if decision.get("proceed") is not True or decision.get("frozen_spec_sha256") != base.sha(
            CASES.read_bytes()
        ):
            raise ValueError("actual_screening_decision_required_before_confirmation")
    directory = args.root / "validation" / args.task
    directory.mkdir(parents=True, exist_ok=False)  # Never restart an uncertain task.
    base.save(directory / "frozen-case.json", case)
    if args.task in {"R05", "F05"}:
        base.save(
            directory / "supplemental-freeze.json",
            dict(
                sha256=base.sha((ROOT / "benchmarks/product_crossdomain_cases.json").read_bytes()),
                scope="WITHIN_EXISTING_FINAL_BUDGET_NO_TUNING_ON_OUTPUTS",
            ),
        )
    base.save(
        directory / "frozen-spec-identity.json",
        {"sha256": base.sha(CASES.read_bytes()), "profile": service["profile"]},
    )
    bindings = base.read(args.root / "document-bindings.json")
    families = case.get("scope_families") or [case["family"]]
    kb_ids = {bindings[f]["scope"]["kb_id"] for f in families}
    if len(kb_ids) != 1:
        raise ValueError("product_validation_scope_conflict")
    scope = dict(
        kb_id=next(iter(kb_ids)),
        version_ids=sorted({v for f in families for v in bindings[f]["scope"]["version_ids"]}),
    )
    private = base.read(args.configuration)
    headers = {"Authorization": "Bearer " + private["CW_ADMIN_TOKEN"]}
    with httpx.Client(base_url=service["url"], headers=headers, timeout=280, trust_env=False) as client:
        response = client.post(
            "/v1/conversations", headers={"Idempotency-Key": "product-validation-" + args.task}
        )
        response.raise_for_status()
        conversation = response.json()
        if conversation.get("head") is not None:
            raise ValueError("product_validation_must_start_empty")
        cid, head = conversation["id"], None
        base.save(directory / "new-empty-conversation.json", conversation)
        for index, turn in enumerate(turns, 1):
            path = directory / f"turn-{index:02}"
            path.mkdir()
            body = dict(question=turn["question"], scope=scope, expected_head=head)
            key = f"product-{args.task}-{index:02}"
            url = f"/v1/conversations/{cid}"
            base.save(path / "request.json", dict(url=url + "/turns", idempotency_key=key, body=body))
            started = time.perf_counter()
            try:
                reply = client.post(url + "/turns", json=body, headers={"Idempotency-Key": key})
            except httpx.HTTPError as exc:
                base.save(
                    path / "outcome.json",
                    dict(status="HTTP_OBSERVATION_UNCERTAIN_NO_RESEND", error_type=type(exc).__name__),
                )
                return
            submitted = reply.json()
            base.save(
                path / "submission.json",
                dict(
                    status=reply.status_code,
                    body=submitted,
                    elapsed_ms=round((time.perf_counter() - started) * 1000, 3),
                ),
            )
            run_id = submitted.get("id")
            if not run_id:
                base.save(
                    path / "outcome.json", dict(status="NO_RUN_ID_NO_RESEND", http_status=reply.status_code)
                )
                return
            for suffix in ("", "/result", "/trace", "/context"):
                readback = client.get(f"{url}/runs/{run_id}{suffix}")
                base.save(
                    path / ((suffix[1:] or "run") + ".json"),
                    dict(status=readback.status_code, body=readback.json()),
                )
            for name, endpoint in (
                ("conversation", url),
                ("native-candidate", f"/v1/native-candidates/conversation/{run_id}"),
            ):
                readback = client.get(endpoint)
                base.save(path / (name + ".json"), dict(status=readback.status_code, body=readback.json()))
            for name in ("published-state.json", "phase-ledger.json"):
                receipt = args.root / "runs" / run_id / name
                if receipt.exists():
                    (path / name).write_bytes(receipt.read_bytes())
            durable = base.read(path / "run.json")["body"]
            accepted = durable.get("accepted")
            base.save(
                path / "outcome.json",
                dict(
                    conversation_id=cid,
                    run_id=run_id,
                    status=durable.get("status"),
                    publication=accepted is not None,
                ),
            )
            print(args.task, index, durable.get("status"), flush=True)
            if durable.get("status") != "ACCEPTED" or accepted is None:
                return
            head = accepted["acceptance_id"]


if __name__ == "__main__":
    main()
