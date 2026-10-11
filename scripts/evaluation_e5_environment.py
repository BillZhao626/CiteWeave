"""Prove and start only the two previously owned, loopback test containers."""

import argparse
import json
import subprocess
from pathlib import Path

from sqlalchemy import create_engine, text

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.database_safety import test_admin_url
from citeweave.settings import ROOT


def docker(*args):
    r = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf8", timeout=60)
    if r.returncode:
        raise RuntimeError("e5_owned_docker_operation_failed")
    return r.stdout.strip()


def start(output):
    output.mkdir(parents=True, exist_ok=False)
    old = ROOT / ".runtime/evaluation/e3/recovery-20261010"
    pg = json.loads((ROOT / ".runtime/evaluation/e3/e4bc-20261010/environment-01/created.json").read_bytes())
    q = json.loads((old / "qdrant-owned.json").read_bytes())
    before = dict(
        containers=docker("ps", "-a", "--format", "{{.ID}}|{{.Names}}|{{.State}}"),
        volumes=docker("volume", "ls", "--format", "{{.Name}}"),
    )
    (output / "before.json").write_bytes(canonical(before))
    records = []
    for cid, name, owner, label, port, image in (
        (pg["container_id"], pg["container"], pg["owner"], "cw.e4bc.owner", "5432/tcp", pg["image"]),
        (q["id"], q["container"], q["owner"], "cw.recovery.owner", "6333/tcp", q["image"]),
    ):
        item = json.loads(docker("inspect", cid))[0]
        if (
            item["Id"] != cid
            or item["Name"] != "/" + name
            or item["Config"]["Labels"].get(label) != owner
            or item["Config"]["Image"] != image
        ):
            raise ValueError("e5_container_ownership_drift")
        bindings = item["HostConfig"]["PortBindings"][port]
        if len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1":
            raise ValueError("e5_loopback_required")
        docker("start", cid)
        item = json.loads(docker("inspect", cid))[0]
        exposed = item["NetworkSettings"]["Ports"][port]
        if len(exposed) != 1 or exposed[0]["HostIp"] != "127.0.0.1":
            raise ValueError("e5_active_loopback_required")
        records.append(
            dict(id=cid, name=name, owner=owner, label=label, image=image, port=int(exposed[0]["HostPort"]))
        )
    config = json.loads((old / "test-admin.json").read_bytes())
    url = test_admin_url(config["CW_TEST_POSTGRES_ADMIN_URL"]).set(port=records[0]["port"])
    admin = create_engine(url, connect_args={"connect_timeout": 5})
    try:
        with admin.connect() as db:
            if db.scalar(text("SELECT current_database()")) != "postgres":
                raise ValueError("e5_explicit_admin_database_required")
            names = list(db.scalars(text("SELECT datname FROM pg_database ORDER BY datname")))
            if any(n.startswith("cw_conversation_test_") for n in names):
                raise ValueError("e5_existing_uuid_database_preserve_and_review")
            roles = tuple(
                db.execute(
                    text(
                        "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication FROM pg_roles WHERE rolname=current_user"
                    )
                ).one()
            )
            if roles != (False, True, False, False):
                raise ValueError("e5_admin_privilege_drift")
    finally:
        admin.dispose()
    (output / "test-admin.json").write_bytes(
        canonical(dict(CW_TEST_POSTGRES_ADMIN_URL=url.render_as_string(hide_password=False)))
    )
    q["url"] = "http://127.0.0.1:" + str(records[1]["port"])
    (output / "qdrant-owned.json").write_bytes(canonical(q))
    (output / "verified.json").write_bytes(
        canonical(
            dict(
                resources=records,
                existing_uuid_databases=0,
                role_privileges=roles,
                business_resources_started=False,
            )
        )
    )
    print(json.dumps(dict(status="OWNED_VERIFIED", resources=[r["name"] for r in records])))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    start(p.parse_args().output)
