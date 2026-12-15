"""Restore ONE existing owned source snapshot for diagnostics; never export it.

Creates a temporary named database. --drop-restored only drops this tool's exact
receipt-bound database after checking its ownership marker. No provider exists.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r1-root", type=Path, required=True)
    parser.add_argument("--service-ports", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--drop-restored", type=Path)
    args = parser.parse_args()
    private = read(args.r1_root / "configuration-private.json")
    ports = read(args.service_ports)["postgres"]
    resource = read(args.r1_root / "resource-postgres.json")
    if ports["container_id"] != resource["id"]:
        raise ValueError("owned_container_identity")
    actual = json.loads(
        subprocess.check_output(["docker", "inspect", "--format", "{{json .}}", resource["id"]])
    )
    if actual["Id"] != resource["id"] or actual["Config"]["Image"] != resource["image"]:
        raise ValueError("owned_container_image")
    published = actual["NetworkSettings"]["Ports"]["5432/tcp"]
    if published != [{"HostIp": "127.0.0.1", "HostPort": str(ports["port"])}]:
        raise ValueError("owned_current_port")
    url = make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(port=ports["port"])
    if url.host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("local_admin_only")
    engine = create_engine(url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    try:
        if args.drop_restored:
            receipt = read(args.drop_restored)
            name = receipt["database"]
            if (
                not re.fullmatch(r"cw_research_test_[0-9a-f]{32}", name)
                or receipt["container_id"] != resource["id"]
            ):
                raise ValueError("tool_owned_database_name")
            with engine.connect() as db:
                marker = db.scalar(
                    text("SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:n"),
                    dict(n=name),
                )
                if marker != receipt["owner_marker"]:
                    raise ValueError("tool_owned_database_marker")
                db.execute(text('DROP DATABASE "' + name + '"'))
            print("DROPPED_EXACT_TEMPORARY_RESEARCH_DATABASE")
            return
        if (
            not args.out
            or not args.checkpoint
            or ".runtime" not in args.out.resolve().parts
            or args.out.exists()
        ):
            raise ValueError("fresh_private_output_and_existing_checkpoint_required")
        dump = args.checkpoint / "database.private.dump"
        checksum = hashlib.sha256(dump.read_bytes()).hexdigest()
        if checksum != read(args.checkpoint / "resume.private.json")["dump_sha256"]:
            raise ValueError("existing_snapshot_hash_mismatch")
        name = "cw_research_test_" + uuid4().hex
        marker = "citeweave-evaluation-owner:research-prep:" + uuid4().hex
        args.out.mkdir(parents=True)
        receipt = dict(
            database=name,
            owner_marker=marker,
            container_id=resource["id"],
            snapshot=str(dump.resolve()),
            snapshot_sha256=checksum,
            kind="TEMPORARY_EXISTING_SOURCE_SNAPSHOT_RESTORE_NO_EXPORT",
            provider_requests=0,
        )
        # Write ownership proof before restore, so a failed restore stays recoverable.
        (args.out / "restore.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        with engine.connect() as db:
            db.execute(text('CREATE DATABASE "' + name + '"'))
            db.execute(text('COMMENT ON DATABASE "' + name + '" IS ' + "'" + marker + "'"))
        with dump.open("rb") as stream, (args.out / "restore.private.log").open("wb") as log:
            subprocess.run(
                [
                    "docker",
                    "exec",
                    "-i",
                    resource["id"],
                    "pg_restore",
                    "-U",
                    url.username,
                    "-d",
                    name,
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                ],
                stdin=stream,
                stdout=log,
                stderr=log,
                timeout=60,
                check=True,
            )
        print(json.dumps(dict(restored=True, snapshot_sha256=checksum, provider_requests=0, new_exports=0)))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
