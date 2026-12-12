"""Local PG-authoritative reconciliation of one recorded pre-connect failure.

Never releases its reservation/count or changes a business Run/Provider phase.
Only the campaign UNKNOWN classification is corrected append-only.
"""

import argparse
import hashlib
import re
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from benchmarks.memory_study import read, save
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget
from citeweave.settings import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--call-id", required=True)
    args = parser.parse_args()
    root = args.campaign.resolve()
    if not root.is_relative_to(ROOT / ".runtime"):
        raise BudgetBlocked("owned_private_campaign_required")
    grant = RecoveryCampaignGrant.model_validate(read(root / "grant.json"))
    service, private = read(root / "service.json"), read(args.configuration)
    if service["database"] != grant.owned_database or not re.fullmatch(
        r"cw_conversation_test_[0-9a-f]{32}", grant.owned_database
    ):
        raise BudgetBlocked("owned_campaign_database_required")
    budget = SettledCampaignBudget(root, grant)
    engine = create_engine(make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=grant.owned_database))
    try:
        with budget._locked():
            rows = budget._rows()
            if budget._states(rows).get(args.call_id) != "UNKNOWN":
                raise BudgetBlocked("original_unknown_required")
            reserved = next(r for r in rows if r["kind"] == "RESERVED" and r["call_id"] == args.call_id)
            folder = root / "runs" / reserved["task_id"] / "provider" / args.call_id
            if (
                hashlib.sha256((folder / "request.json").read_bytes()).hexdigest()
                != reserved["request_sha256"]
                or read(folder / "events.json") != []
                or list(folder.glob("response-wire-*"))
            ):
                raise BudgetBlocked("not_connected_evidence_conflict")
            with engine.begin() as db:
                db.execute(text("SET TRANSACTION READ ONLY"))
                identity = db.execute(
                    text(
                        "SELECT current_database(),oid,shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
                    )
                ).one()
                if identity[0] != grant.owned_database or not identity[2].startswith(
                    "citeweave-evaluation-owner:"
                ):
                    raise BudgetBlocked("owned_database_marker_conflict")
                phases = list(
                    db.execute(
                        text(
                            "SELECT id,conversation_run_id,request_hash,state,error_code,usage,result_hash FROM cw4_provider_phases WHERE conversation_run_id=:run AND request_hash=:sha"
                        ),
                        dict(run=reserved["task_id"], sha=reserved["request_sha256"]),
                    ).mappings()
                )
                if (
                    len(phases) != 1
                    or phases[0]["state"] != "REJECTED"
                    or phases[0]["error_code"] != "llm_connection_failed"
                    or phases[0]["usage"] is not None
                    or phases[0]["result_hash"] is not None
                ):
                    raise BudgetBlocked("authoritative_not_connected_not_proven")
                proof = dict(
                    revision="owned-pg-not-connected-v1",
                    phase={k: str(v) if isinstance(v, UUID) else v for k, v in phases[0].items()},
                    database=identity[0],
                    oid=identity[1],
                    no_response_bytes=True,
                    no_received_events=True,
                    full_hold_and_count_retained=True,
                )
            row = budget._append(
                rows,
                "KNOWN_NOT_SENT",
                args.call_id,
                error_code="llm_connection_failed",
                authoritative_phase_proof=proof,
                original_unknown_preserved=True,
            )
            save(root / "not-connected-proof.json", row)
    finally:
        engine.dispose()
    print("PG_AUTHORITATIVE_NOT_CONNECTED_RECORDED_FULL_HOLD_AND_COUNT_RETAINED")


if __name__ == "__main__":
    main()
