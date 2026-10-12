"""Disposable UUID-labelled loopback services; never reuse a configured business DSN."""

import argparse
import hashlib
import os
import secrets
import subprocess
import time
from uuid import uuid4

import httpx
import psutil
from rc_finalization import Store, load
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from citeweave.settings import ROOT

IMAGES = {
    "postgres": "postgres:18.1-alpine@sha256:aa6eb304ddb6dd26df23d05db4e5cb05af8951cda3e0dc57731b771e0ef4ab29",
    "qdrant": "qdrant/qdrant:v1.16.3@sha256:0425e3e03e7fd9b3dc95c4214546afe19de2eb2e28ca621441a56663ac6e1f46",
    "redis": "redis:8.2.9-alpine@sha256:e867773b6ef754e5cbee573e07c8ef9421b9a0a97bacfa10678667bfaae4aad4",
}


def docker(*args):
    result = subprocess.run(["docker", *args], capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError("owned_service_docker_failed_body_withheld")
    return result.stdout.decode("utf8").strip()


def inventory():
    return dict(
        containers=sorted(docker("ps", "-a", "--format", "{{.ID}}|{{.Names}}|{{.State}}").splitlines()),
        volumes=sorted(docker("volume", "ls", "--format", "{{.Name}}").splitlines()),
    )


def check(row):
    info = load_inspect(row["id"])
    if (
        info["Id"] != row["id"]
        or info["Name"] != "/" + row["name"]
        or info["Config"]["Labels"].get(row["label"]) != row["owner"]
        or info["Config"]["Image"] != row["image"]
    ):
        raise ValueError("owned_service_identity_mismatch_preserved")
    return info


def load_inspect(identity):
    import json

    return json.loads(docker("inspect", identity))[0]


def start(root, model_python):
    store = Store(root)
    if (root / "before.json").exists():
        raise ValueError("fresh_service_root_required")
    if any(c.status == "LISTEN" and c.laddr.port == 18081 for c in psutil.net_connections(kind="tcp")):
        raise ValueError("existing_model_listener_preserved")
    store.write("before", inventory())
    identity, password, model_token = uuid4().hex, secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    env_file = root / "postgres-private.env"
    env_file.write_text("POSTGRES_PASSWORD=" + password + "\n", encoding="utf8")
    resources = []
    try:
        for kind, port, destination in (
            ("postgres", 5432, "/var/lib/postgresql"),
            ("qdrant", 6333, "/qdrant/storage"),
            ("redis", 6379, "/data"),
        ):
            name = "cw-ci-" + kind + "-" + identity[:12]
            args = [
                "run",
                "-d",
                "--name",
                name,
                "--label",
                "cw.ci.owner=" + identity,
                "-p",
                f"127.0.0.1::{port}",
                "--tmpfs",
                destination + ":rw,nosuid,size=1024m",
            ]
            if kind == "postgres":
                args += ["--env-file", str(env_file)]
            args += [IMAGES[kind]]
            if kind == "redis":
                args += ["redis-server", "--save", "", "--appendonly", "no", "--requirepass", password]
            cid = docker(*args)
            row = dict(kind=kind, id=cid, name=name, label="cw.ci.owner", owner=identity, image=IMAGES[kind])
            resources.append(row)
            binding = check(row)["NetworkSettings"]["Ports"][str(port) + "/tcp"]
            assert len(binding) == 1 and binding[0]["HostIp"] == "127.0.0.1"
            row["port"] = int(binding[0]["HostPort"])
            store.write("resource-" + kind, row)
        pg, qd, redis = resources
        admin = URL.create(
            "postgresql+psycopg",
            username="postgres",
            password=password,
            host="127.0.0.1",
            port=pg["port"],
            database="postgres",
        )
        for _ in range(40):
            try:
                target = create_engine(admin, connect_args={"connect_timeout": 2})
                with target.connect() as db:
                    assert db.scalar(text("SELECT current_database()")) == "postgres"
                target.dispose()
                if (
                    httpx.get(
                        f"http://127.0.0.1:{qd['port']}/collections", trust_env=False, timeout=2
                    ).json()["result"]["collections"]
                    == []
                ):
                    break
            except Exception:
                time.sleep(0.25)
        else:
            raise ValueError("owned_services_not_ready")
        # Historical immutable snapshot references this role; no old admin DSN is derived.
        docker(
            "exec", pg["id"], "psql", "-U", "postgres", "-c", "CREATE ROLE cw_e4bc_test_admin LOGIN CREATEDB"
        )
        config = dict(
            CW_TEST_POSTGRES_ADMIN_URL=admin.render_as_string(hide_password=False),
            CW_QDRANT_URL=f"http://127.0.0.1:{qd['port']}",
            CW_BROKER_URL=f"redis://:{password}@127.0.0.1:{redis['port']}/0",
            CW_MODEL_TOKEN=model_token,
            CW_MODEL_URL="http://127.0.0.1:18081",
            CW_ADMIN_TOKEN=secrets.token_urlsafe(32),
            CW_DATABASE_URL="",
            DEEPSEEK_API_KEY="",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            PYTHONIOENCODING="utf8",
            CW_RUN_INTEGRATION="1",
        )
        store.write("configuration-private", config)
        store.write("test-admin", dict(CW_TEST_POSTGRES_ADMIN_URL=config["CW_TEST_POSTGRES_ADMIN_URL"]))
        store.write("qdrant-owned", dict(url=config["CW_QDRANT_URL"]))
        store.write("verified", dict(resources=resources))
        with (root / "model.stdout.log").open("wb") as out, (root / "model.stderr.log").open("wb") as err:
            child = subprocess.Popen(
                [str(model_python), str(ROOT / "scripts/model_gateway.py")],
                cwd=ROOT,
                env={**os.environ, **config},
                stdout=out,
                stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        time.sleep(2)
        processes = [psutil.Process(child.pid), *psutil.Process(child.pid).children(recursive=True)]
        store.write(
            "model-owner",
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
                health = httpx.get(config["CW_MODEL_URL"] + "/health", trust_env=False, timeout=2).json()
                if health["status"] == "ready":
                    store.write("model-health", health)
                    print("OWNED_CI_SERVICES_READY", flush=True)
                    return
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(0.5)
        raise ValueError("owned_model_not_ready")
    except BaseException:
        store.write(
            "startup-failure",
            dict(error="STARTUP_FAILED_PARTIAL_RESOURCES_RETAINED_FOR_EXACT_FINISH", resources=resources),
        )
        raise
    finally:
        env_file.unlink(missing_ok=True)


def finish(root):
    store = Store(root)
    if (root / "model-owner.json").exists():
        owned = []
        for row in load(root / "model-owner.json")["processes"]:
            if psutil.pid_exists(row["pid"]):
                p = psutil.Process(row["pid"])
                assert abs(p.create_time() - row["create_time"]) < 0.001
                assert hashlib.sha256(" ".join(p.cmdline()).encode()).hexdigest() == row["command_sha256"]
                owned.append(p)
        for p in reversed(owned):
            p.terminate()
        _, alive = psutil.wait_procs(owned, timeout=15)
        assert not alive
    rows = [load(p) for p in root.glob("resource-*.json")]
    for row in reversed(rows):
        check(row)
        docker("rm", "-f", row["id"])
    after, before = inventory(), load(root / "before.json")
    assert after == before
    assert not any(c.status == "LISTEN" and c.laddr.port == 18081 for c in psutil.net_connections(kind="tcp"))
    store.write(
        "resource-final",
        dict(
            passed=True,
            exact_original_inventory=True,
            original_containers=len(after["containers"]),
            original_volumes=len(after["volumes"]),
            owned_container_residual=0,
            model_listener=0,
            temporary_service_data_destroyed=True,
        ),
    )
    print("OWNED_CI_RESOURCES_RESTORED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "finish"])
    parser.add_argument("--root", type=lambda x: ROOT / x, required=True)
    parser.add_argument("--model-python", type=lambda x: ROOT / x)
    args = parser.parse_args()
    if args.action == "start":
        assert args.model_python and args.model_python.is_file()
        start(args.root, args.model_python)
    else:
        finish(args.root)
