"""One ephemeral, labelled Redis identity check and guarded empty-DB migration."""

import json
import os
import secrets
import subprocess
import time
from uuid import uuid4

import pytest
from evaluation_e4bc_pilot import load_admin_config
from evaluation_e5b import Store
from rc_readiness import RUN
from redis import Redis

from citeweave.settings import settings


def docker(*args):
    r = subprocess.run(["docker", *args], capture_output=True, timeout=45)
    if r.returncode:
        raise RuntimeError("owned_redis_docker_command_failed")
    return r.stdout.decode().strip()


def run():
    store = Store(RUN / "broker-audit")
    load_admin_config(RUN / "environment-01/test-admin.json")
    os.environ["CW_RUN_INTEGRATION"] = "1"
    identity, password = uuid4().hex, secrets.token_hex(24)
    name = "cw-rc-redis-" + identity[:12]
    image = "redis:8.2.9-alpine@sha256:e867773b6ef754e5cbee573e07c8ef9421b9a0a97bacfa10678667bfaae4aad4"
    cid = docker(
        "run",
        "--rm",
        "-d",
        "--name",
        name,
        "--label",
        "cw.rc.owner=" + identity,
        "-p",
        "127.0.0.1::6379",
        "--tmpfs",
        "/data:rw,noexec,nosuid,size=32m",
        image,
        "redis-server",
        "--save",
        "",
        "--appendonly",
        "no",
        "--requirepass",
        password,
    )
    try:
        info = json.loads(docker("inspect", cid))[0]
        assert info["Id"] == cid and info["Config"]["Labels"]["cw.rc.owner"] == identity
        port = int(info["NetworkSettings"]["Ports"]["6379/tcp"][0]["HostPort"])
        os.environ["CW_BROKER_URL"] = f"redis://:{password}@127.0.0.1:{port}/0"
        settings.cache_clear()
        client = Redis.from_url(settings().broker_url, socket_timeout=2)
        for _ in range(20):
            try:
                if client.ping():
                    break
            except OSError:
                pass
            time.sleep(0.1)
        store.write("owner", dict(id=cid, name=name, label=identity, image=image, loopback_port=port))
        code = pytest.main(
            [
                "-q",
                "tests/test_runtime_broker_contract.py::test_actual_redis_identity",
                "tests/test_m1_database.py::test_empty_database_migration",
                "--junitxml=" + str(store.root / "tests.xml"),
            ]
        )
        store.write("result", dict(exit_code=int(code), paid_calls=0, tests=2))
        if code:
            raise RuntimeError("owned_broker_or_migration_regression_failed")
    finally:
        info = json.loads(docker("inspect", cid))[0]
        assert info["Id"] == cid and info["Config"]["Labels"]["cw.rc.owner"] == identity
        docker("stop", cid)
        assert cid not in docker("ps", "-aq").splitlines()
        os.environ.pop("CW_BROKER_URL", None)
        settings.cache_clear()
        store.write("cleanup", dict(exact_id=cid, removed=True, global_cleanup=False))


if __name__ == "__main__":
    run()
