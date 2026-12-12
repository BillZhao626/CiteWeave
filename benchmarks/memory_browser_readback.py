"""Read a real terminal browser continuation; never submit or execute a turn."""

import argparse
from pathlib import Path
from uuid import UUID

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from benchmarks.memory_study import read, save
from benchmarks.system_quality import head_at
from citeweave.settings import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--run", type=UUID, required=True)
    parser.add_argument("--browser-http-status", type=int, required=True)
    args = parser.parse_args()
    root = args.campaign.resolve()
    if not root.is_relative_to(ROOT / ".runtime") or args.round < 2:
        raise ValueError("owned_browser_continuation_required")
    spec = read(root / "frozen-manifest.json")["memory_replacement"]
    case = next(c for c in spec["cases"] if c["id"] == args.case)
    question = case["turns"][args.round - 1]
    path = root / "lifecycle" / args.case / "M" / f"turn-{args.round:02}"
    previous = path.parent / f"turn-{args.round - 1:02}"
    previous_outcome = read(previous / "outcome.json")
    prior_head = head_at(previous)
    expected = UUID(str(prior_head)) if prior_head else None
    if previous_outcome["status"] != "ACCEPTED" or expected is None or path.exists():
        raise ValueError("own_prior_actual_acceptance_required_no_resend")
    config, service = read(args.configuration), read(root / "service.json")
    engine = create_engine(make_url(config["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=service["database"]))
    with engine.begin() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        observed = db.execute(
            text(
                "SELECT current_database(),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
            )
        ).one()
        if observed[0] != service["database"] or not observed[1].startswith("citeweave-evaluation-owner:"):
            raise ValueError("owned_database_marker_conflict")
        run = db.execute(text("SELECT * FROM cw5_runs WHERE id=:id"), dict(id=args.run)).mappings().one()
        turn = (
            db.execute(
                text("SELECT request,expected_head FROM cw5_turns WHERE id=:id"), dict(id=run["turn_id"])
            )
            .mappings()
            .one()
        )
        if (
            str(run["conversation_id"]) != previous_outcome["conversation_id"]
            or run["status"] == "ADMITTED"
            or run["completed_at"] is None
            or turn["request"]["question"] != question
            or turn["expected_head"] != expected
        ):
            raise ValueError("terminal_actual_browser_turn_identity_required")
        phases = [
            dict(p)
            for p in db.execute(
                text(
                    "SELECT id,phase,state,request_hash,result_hash,input_tokens,output_tokens,usage,reserved_yuan,error_code,created_at FROM cw4_provider_phases WHERE conversation_run_id=:run ORDER BY created_at,id"
                ),
                dict(run=args.run),
            ).mappings()
        ]
        acceptance = (
            db.execute(text("SELECT id,state FROM cw5_acceptances WHERE run_id=:run"), dict(run=args.run))
            .mappings()
            .one_or_none()
        )
        state = (
            None
            if acceptance is None
            else dict(
                acceptance_id=str(acceptance["id"]),
                run_id=str(args.run),
                conversation_id=str(run["conversation_id"]),
                state=acceptance["state"],
            )
        )
        outcome = dict(
            case_id=args.case,
            round=args.round,
            arm="M",
            conversation_id=str(run["conversation_id"]),
            run_id=str(args.run),
            status=run["status"],
            http_status=args.browser_http_status,
            elapsed_ms=round((run["completed_at"] - run["created_at"]).total_seconds() * 1000, 3),
            origin="FULLY_LIVE_BROWSER_CONTINUATION_OF_OWN_REAL_ACCEPTANCES",
            no_provider_send_by_collector=True,
        )
        request = dict(
            origin="DURABLE_BROWSER_REQUEST_READBACK_NOT_RAW_HTTP",
            url=f"/v1/conversations/{run['conversation_id']}/turns",
            idempotency_key=run["key"],
            body=turn["request"],
        )
    engine.dispose()
    records = {"outcome": outcome, "request": request, "phase-ledger": phases, "published-state": state}
    with httpx.Client(
        base_url=service["url"], headers={"Authorization": "Bearer " + config["CW_ADMIN_TOKEN"]}, timeout=20
    ) as client:
        base = f"/v1/conversations/{outcome['conversation_id']}"
        for name, endpoint in [
            ("run", f"{base}/runs/{args.run}"),
            ("result", f"{base}/runs/{args.run}/result"),
            ("trace", f"{base}/runs/{args.run}/trace"),
            ("context", f"{base}/runs/{args.run}/context"),
            ("conversation", base),
            ("native-candidate", f"/v1/native-candidates/conversation/{args.run}"),
        ]:
            response = client.get(endpoint)
            records[name] = dict(status=response.status_code, body=response.json())
    path.mkdir(parents=True, exist_ok=False)
    for name, value in records.items():
        save(path / (name + ".json"), value)
    print(outcome)


if __name__ == "__main__":
    main()
