"""Reuse only fully identified owned local services; never touch business resources."""

import argparse
import hashlib
import json
import subprocess
import time

import httpx
import psutil
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from citeweave.evaluation.foundation.database_safety import test_admin_url
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e5b/a13-20261012"
OLD = ROOT / ".runtime/evaluation/e5b/a12-20261011"


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True), "utf8")


def docker(*args):
    r = subprocess.run(["docker", *args], capture_output=True, timeout=60)
    if r.returncode:
        raise ValueError("a13_owned_docker_operation_failed")
    return r.stdout.decode("utf8").strip()


def inventory():
    return dict(
        containers=docker("ps", "-a", "--format", "{{.ID}}|{{.Names}}|{{.State}}"),
        volumes=docker("volume", "ls", "--format", "{{.Name}}"),
    )


def services():
    value = load(OLD / "environment-01/verified.json")
    for r in value["resources"]:
        actual = json.loads(docker("inspect", r["id"]))[0]
        if (
            actual["Id"] != r["id"]
            or actual["Name"] != "/" + r["name"]
            or actual["Config"]["Labels"].get(r["label"]) != r["owner"]
            or actual["Config"]["Image"] != r["image"]
        ):
            raise ValueError("a13_service_ownership_mismatch")
    return value


def start():
    env = RUN / "environment-01"
    if env.exists():
        raise ValueError("a13_fresh_environment_required")
    before, value = inventory(), services()
    if any(not line.endswith("|exited") for line in before["containers"].splitlines()):
        raise ValueError("a13_initial_resources_must_be_stopped")
    write(env / "before.json", before)
    for r in value["resources"]:
        docker("start", r["id"])
        actual = json.loads(docker("inspect", r["id"]))[0]
        private_port = "5432/tcp" if "postgres" in r["image"] else "6333/tcp"
        binding = actual["NetworkSettings"]["Ports"][private_port]
        if len(binding) != 1 or binding[0]["HostIp"] != "127.0.0.1":
            raise ValueError("a13_loopback_required")
        r["port"] = int(binding[0]["HostPort"])
    admin = load(OLD / "environment-01/test-admin.json")
    url = test_admin_url(admin["CW_TEST_POSTGRES_ADMIN_URL"])
    if url.host != "127.0.0.1":
        raise ValueError("a13_explicit_local_admin_required")
    admin["CW_TEST_POSTGRES_ADMIN_URL"] = url.set(port=value["resources"][0]["port"]).render_as_string(
        hide_password=False
    )
    write(env / "test-admin.json", admin)
    write(env / "qdrant-owned.json", dict(url="http://127.0.0.1:" + str(value["resources"][1]["port"])))
    write(env / "verified.json", value)
    for _ in range(40):
        try:
            engine = create_engine(
                make_url(admin["CW_TEST_POSTGRES_ADMIN_URL"]), connect_args={"connect_timeout": 2}
            )
            with engine.connect() as db:
                assert db.scalar(text("SELECT current_database()")) == "postgres"
                assert not any(
                    n.startswith("cw_conversation_test_")
                    for n in db.scalars(text("SELECT datname FROM pg_database"))
                )
            engine.dispose()
            response = httpx.get(load(env / "qdrant-owned.json")["url"] + "/collections", timeout=2)
            assert response.json()["result"]["collections"] == []
            break
        except Exception:
            time.sleep(0.5)
    else:
        raise ValueError("a13_owned_services_unavailable")
    with (RUN / "model.stdout.log").open("wb") as out, (RUN / "model.stderr.log").open("wb") as err:
        child = subprocess.Popen(
            [str(ROOT / ".runtime/ml/Scripts/python.exe"), str(ROOT / "scripts/model_gateway.py")],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    time.sleep(2)
    processes = [psutil.Process(child.pid), *psutil.Process(child.pid).children(recursive=True)]
    write(
        RUN / "model-owner.json",
        dict(
            processes=[
                dict(
                    pid=p.pid,
                    create_time=p.create_time(),
                    command_sha256=hashlib.sha256(" ".join(p.cmdline()).encode()).hexdigest(),
                )
                for p in processes
            ]
        ),
    )
    for _ in range(120):
        try:
            response = httpx.get("http://127.0.0.1:18081/health", timeout=2)
            if response.json()["status"] == "ready":
                write(RUN / "model-health.json", response.json())
                print("A13_OWNED_ENVIRONMENT_READY", flush=True)
                return
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(0.5)
    raise ValueError("a13_model_unavailable")


def finish(model_owner=None):
    value = services()
    env = RUN / "environment-01"
    engine = create_engine(
        test_admin_url(load(env / "test-admin.json")["CW_TEST_POSTGRES_ADMIN_URL"]),
        connect_args={"connect_timeout": 5},
    )
    try:
        with engine.connect() as db:
            assert db.scalar(text("SELECT current_database()")) == "postgres"
            assert not any(
                n.startswith("cw_conversation_test_")
                for n in db.scalars(text("SELECT datname FROM pg_database"))
            )
    finally:
        engine.dispose()
    response = httpx.get(load(env / "qdrant-owned.json")["url"] + "/collections", timeout=5)
    assert response.json()["result"]["collections"] == []
    owned = []
    for rec in load(model_owner or RUN / "model-owner.json")["processes"]:
        if not psutil.pid_exists(rec["pid"]):
            continue
        p = psutil.Process(rec["pid"])
        assert abs(p.create_time() - rec["create_time"]) < 0.001
        assert hashlib.sha256(" ".join(p.cmdline()).encode()).hexdigest() == rec["command_sha256"]
        owned.append(p)
    for p in reversed(owned):
        p.terminate()
    psutil.wait_procs(owned, timeout=15)
    assert all(not psutil.pid_exists(p.pid) for p in owned)
    for r in reversed(value["resources"]):
        docker("stop", r["id"])
    after, before = inventory(), load(env / "before.json")
    assert all(sorted(after[k].splitlines()) == sorted(before[k].splitlines()) for k in after)
    listeners = [
        c for c in psutil.net_connections(kind="tcp") if c.status == "LISTEN" and c.laddr.port == 18081
    ]
    assert not listeners
    write(
        RUN / "resource-final-verification.json",
        dict(
            passed=True,
            owned_uuid_databases=0,
            owned_collections=0,
            model_pids_absent=True,
            os_18081_listeners=0,
            exact_final_states=True,
            original_containers=len(after["containers"].splitlines()),
            original_volumes=len(after["volumes"].splitlines()),
            after=after,
            historical_database_recovery="PARTIALLY_VERIFIED",
        ),
    )
    print("A13_RESOURCES_RESTORED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "finish"])
    start() if parser.parse_args().action == "start" else finish()
