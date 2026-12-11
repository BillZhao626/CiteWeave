"""Seal an owned campaign before a dev-server restart; never redispatch a turn."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from benchmarks.memory_study import read, save
from benchmarks.system_quality_metrics import budget_summary
from citeweave.settings import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--previous", type=Path, nargs="*", default=[])
    parser.add_argument("--blob-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.campaign.resolve()
    blob = args.blob_root.resolve()
    if not root.is_relative_to(ROOT / ".runtime") or not blob.is_relative_to(ROOT / ".runtime"):
        raise ValueError("owned_ignored_paths_required")
    private, service = read(args.configuration), read(root / "service.json")
    name = service["database"]
    if not re.fullmatch(r"cw_conversation_test_[0-9a-f]{32}", name):
        raise ValueError("owned_database_identity_required")
    engine = create_engine(make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=name))
    with engine.connect() as db:
        observed = db.execute(
            text(
                "SELECT current_database(),shobj_description(oid,'pg_database') "
                "FROM pg_database WHERE datname=current_database()"
            )
        ).one()
        if observed[0] != name or not observed[1].startswith("citeweave-evaluation-owner:"):
            raise ValueError("owned_database_marker_conflict")
        if db.scalar(text("SELECT count(*) FROM cw5_runs WHERE status='ADMITTED'")):
            raise ValueError("active_product_run_preserved_wait_for_terminal")
        workspaces = list(db.scalars(text("SELECT DISTINCT workspace_id FROM cw5_conversations")))
        if len(workspaces) != 1:
            raise ValueError("single_owned_workspace_required")
        rows = [
            dict(row)
            for row in db.execute(
                text("SELECT id,run_id,conversation_id,state,result FROM cw5_acceptances ORDER BY id")
            ).mappings()
        ]
    engine.dispose()
    by_run = {str(row["run_id"]): row for row in rows}
    for outcome in root.rglob("outcome.json"):
        row = by_run.get(read(outcome).get("run_id"))
        save(
            outcome.parent / "published-state.json",
            None
            if row is None
            else dict(
                acceptance_id=str(row["id"]),
                run_id=str(row["run_id"]),
                conversation_id=str(row["conversation_id"]),
                state=row["state"],
            ),
        )
    sys.path.insert(0, str(ROOT / "scripts"))
    from ci_owned_services import check

    resource = read(args.configuration.parent / "resource-postgres.json")
    check(resource)
    dump = root / "database.private.dump"
    with dump.open("xb") as target:
        result = subprocess.run(
            [
                "docker",
                "exec",
                resource["id"],
                "pg_dump",
                "-U",
                "postgres",
                "--format=custom",
                "--dbname",
                name,
            ],
            stdout=target,
            stderr=subprocess.PIPE,
            timeout=90,
        )
    if result.returncode:
        raise ValueError("owned_dump_failed_body_withheld")
    checksum = hashlib.sha256(dump.read_bytes()).hexdigest()
    state_hash = hashlib.sha256(
        json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode("utf8")
    ).hexdigest()
    save(
        root / "resume.private.json",
        dict(
            workspace_id=str(workspaces[0]),
            blob_root=str(blob),
            dump_sha256=checksum,
            acceptance_sha256=state_hash,
        ),
    )
    summary = budget_summary([*args.previous, root])
    if any(state in {"RESERVED", "DISPATCHED"} for state in summary["states"]):
        raise ValueError("unresolved_active_dispatch_preserved")
    from decimal import Decimal

    save(
        root / "closed-phase.json",
        dict(
            **summary,
            remaining_calls=300 - summary["requests"],
            remaining_yuan=str(Decimal(10) - Decimal(summary["reserved_yuan"])),
            dump_sha256=checksum,
            accepted_rows=len(rows),
        ),
    )
    (root / "stop-requested").write_text(
        "Sealed actual state for verified restore; no retry.", encoding="utf8"
    )
    print(json.dumps({**summary, "accepted_rows": len(rows), "dump_identity_recorded": True}))


if __name__ == "__main__":
    main()
