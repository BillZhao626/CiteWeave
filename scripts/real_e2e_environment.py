"""Fresh, labelled, loopback-only pilot services; historical resources stay stopped."""

import argparse
import hashlib
import json
import os
import secrets
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psutil
from sqlalchemy import URL, create_engine, text

from citeweave.settings import ROOT

RUN = Path(os.environ.get("CW_E2E_RUN_ROOT", str(ROOT / ".runtime/evaluation/real-e2e-20261016"))).resolve()
if not RUN.is_relative_to((ROOT / ".runtime/evaluation").resolve()):
    raise ValueError("owned_evaluation_root_required")
LABEL = "cw.real-e2e.owner"
IMAGES = {
    "pg": "postgres:18.1-alpine@sha256:aa6eb304ddb6dd26df23d05db4e5cb05af8951cda3e0dc57731b771e0ef4ab29",
    "qdrant": "qdrant/qdrant:v1.16.3@sha256:0425e3e03e7fd9b3dc95c4214546afe19de2eb2e28ca621441a56663ac6e1f46",
}


def load(p):
    return json.loads(p.read_bytes())


def write(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x", encoding="utf8") as f:
        json.dump(v, f, ensure_ascii=False, sort_keys=True, indent=2)


def docker(*args):
    r = subprocess.run(["docker", *args], capture_output=True, timeout=60)
    if r.returncode:
        raise ValueError("pilot_owned_docker_operation_failed")
    return r.stdout.decode("utf8").strip()


def inventory():
    return dict(
        containers=docker("ps", "-a", "--format", "{{.ID}}|{{.Names}}|{{.State}}"),
        volumes=docker("volume", "ls", "--format", "{{.Name}}"),
    )


def start():
    env = RUN / "environment-01"
    before = inventory()
    assert len(before["containers"].splitlines()) >= 35
    assert len(before["volumes"].splitlines()) >= 21
    assert all(x.endswith("|exited") for x in before["containers"].splitlines())
    write(env / "before.json", before)
    owner = uuid4().hex
    network = "cw-e2e-" + owner[:12]
    docker(
        "network",
        "create",
        "--opt",
        "com.docker.network.bridge.enable_icc=false",
        "--label",
        LABEL + "=" + owner,
        network,
    )
    write(env / "network.json", dict(name=network, owner=owner))
    password = secrets.token_urlsafe(36)
    secret = env / "postgres.env"
    secret.write_text("POSTGRES_PASSWORD=" + password + "\n", "utf8")
    resources = []
    for kind, image in IMAGES.items():
        volume = network + "-" + kind
        docker("volume", "create", "--label", LABEL + "=" + owner, volume)
        args = [
            "run",
            "-d",
            "--name",
            volume,
            "--label",
            LABEL + "=" + owner,
            "--network",
            network,
            "--memory",
            "768m" if kind == "pg" else "512m",
            "-p",
            "127.0.0.1::" + ("5432" if kind == "pg" else "6333"),
            "-v",
            volume + (":/var/lib/postgresql" if kind == "pg" else ":/qdrant/storage"),
        ]
        if kind == "pg":
            args.extend(["--env-file", str(secret)])
        identity = docker(*args, image)
        actual = json.loads(docker("inspect", identity))[0]
        port_key = "5432/tcp" if kind == "pg" else "6333/tcp"
        ports = actual["NetworkSettings"]["Ports"][port_key]
        assert len(ports) == 1 and ports[0]["HostIp"] == "127.0.0.1"
        resources.append(
            dict(
                id=identity,
                name=volume,
                volume=volume,
                owner=owner,
                label=LABEL,
                image=image,
                kind=kind,
                port=int(ports[0]["HostPort"]),
            )
        )
        write(env / (kind + "-owner.json"), resources[-1])
    write(env / "verified.json", dict(resources=resources))
    url = URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=password,
        host="127.0.0.1",
        port=resources[0]["port"],
        database="postgres",
    )
    write(env / "test-admin.json", dict(CW_TEST_POSTGRES_ADMIN_URL=url.render_as_string(hide_password=False)))
    qurl = "http://127.0.0.1:" + str(resources[1]["port"])
    write(env / "qdrant-owned.json", dict(url=qurl))
    for _ in range(60):
        try:
            engine = create_engine(url, connect_args={"connect_timeout": 2})
            with engine.connect() as db:
                assert db.scalar(text("SELECT current_database()")) == "postgres"
            engine.dispose()
            assert httpx.get(qurl + "/collections", timeout=2).json()["result"]["collections"] == []
            break
        except (Exception,):
            time.sleep(0.5)
    else:
        raise ValueError("pilot_services_not_ready")
    with (RUN / "model.stdout.log").open("xb") as out, (RUN / "model.stderr.log").open("xb") as err:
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
            result = httpx.get("http://127.0.0.1:18081/health", timeout=2).json()
            if result["status"] == "ready":
                write(RUN / "model-health.json", result)
                print(
                    "FRESH_PILOT_SERVICES_READY; HISTORICAL_STOPPED",
                    len(before["containers"].splitlines()),
                    flush=True,
                )
                return
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(0.5)
    raise ValueError("pilot_model_not_ready")


def owned_model_targets(receipts, process=psutil.Process):
    """Validate all current identities before termination; never kill a reused PID."""
    targets, observations = {}, []
    for current, receipt in receipts:
        for row in receipt["processes"]:
            try:
                p = process(row["pid"])
                matches = (
                    abs(p.create_time() - row["create_time"]) < 0.001
                    and hashlib.sha256(" ".join(p.cmdline()).encode()).hexdigest() == row["command_sha256"]
                )
            except psutil.NoSuchProcess:
                observations.append(dict(pid=row["pid"], status="ABSENT", current=current))
                continue
            if not matches:
                if current:
                    raise ValueError("current_owned_model_identity_mismatch")
                observations.append(
                    dict(pid=row["pid"], status="RETIRED_PID_REUSED_UNTOUCHED", current=False)
                )
                continue
            targets[(row["pid"], row["create_time"])] = p
            observations.append(dict(pid=row["pid"], status="OWNED_IDENTITY_MATCH", current=current))
    return list(reversed(targets.values())), observations


def finish():
    env = RUN / "environment-01"
    receipts = [(True, load(RUN / "model-owner.json"))]
    if (RUN / "resource-resume-01.json").exists():
        resume = load(RUN / "resource-resume-01.json")
        if resume["active_environment"] != "environment-resume-01":
            raise ValueError("owned_environment_identity_conflict")
        receipts = [(False, receipts[0][1]), (True, load(RUN / "model-owner-resume-01.json"))]
    targets, model_observations = owned_model_targets(receipts)
    for p in targets:
        try:
            p.terminate()
            p.wait(20)
        except psutil.NoSuchProcess:
            pass  # The already validated owned process exited during shutdown.
    for row in reversed(load(env / "verified.json")["resources"]):
        actual = json.loads(docker("inspect", row["id"]))[0]
        assert actual["Config"]["Labels"][LABEL] == row["owner"] and actual["Config"]["Image"] == row["image"]
        docker("stop", row["id"])
    before, after = load(env / "before.json"), inventory()
    assert set(before["containers"].splitlines()) <= set(after["containers"].splitlines())
    assert set(before["volumes"].splitlines()) <= set(after["volumes"].splitlines())
    assert all(x.endswith("|exited") for x in after["containers"].splitlines())
    assert not [
        c for c in psutil.net_connections(kind="tcp") if c.status == "LISTEN" and c.laddr.port == 18081
    ]
    write(
        RUN / "resource-final.json",
        dict(
            historical_exact=True,
            new_owned_retained_stopped=True,
            after=after,
            model_listener_absent=True,
            model_owner_observations=model_observations,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["start", "finish"])
    start() if p.parse_args().action == "start" else finish()
