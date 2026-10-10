"""Owner-authorized dedicated local PostgreSQL; no business DSN or Compose edits."""

import argparse
import json
import secrets
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.settings import ROOT


def docker(*args, input=None):
    result = subprocess.run(["docker", *args], input=input, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError("dedicated_test_docker_operation_failed")
    return result.stdout.strip()


def setup(output):
    output = output.absolute()
    if (
        output.exists()
        or any(p.is_symlink() or p.is_junction() for p in (output, *output.parents))
        or not output.resolve().is_relative_to((ROOT / ".runtime/evaluation/e3").resolve())
    ):
        raise ValueError("fresh_ignored_environment_output_required")
    output.mkdir(parents=True)
    identity = uuid4().hex
    container, volume = "cw-e4bc-pg-" + identity[:12], "cw-e4bc-pgdata-" + identity[:12]
    image = docker("inspect", "citeweave-m0-postgres-1", "--format", "{{.Config.Image}}")
    if not image.startswith("postgres:18.1-alpine@sha256:"):
        raise ValueError("project_postgres_image_identity_unexpected")
    before = dict(
        containers=docker("ps", "-a", "--format", "{{.ID}}|{{.Names}}|{{.State}}"),
        volumes=docker("volume", "ls", "--format", "{{.Name}}"),
    )
    (output / "before.json").write_bytes(canonical(before))
    env_file = output / "postgres.env"
    env_file.write_text("POSTGRES_PASSWORD=" + secrets.token_urlsafe(48) + "\n", encoding="utf8")
    volume_name = docker("volume", "create", "--label", "cw.e4bc.owner=" + identity, volume)
    cid = docker(
        "run",
        "-d",
        "--name",
        container,
        "--label",
        "cw.e4bc.owner=" + identity,
        "--env-file",
        str(env_file),
        "-p",
        "127.0.0.1::5432",
        "--mount",
        f"type=volume,src={volume_name},dst=/var/lib/postgresql",
        image,
    )
    public = dict(
        owner=identity,
        container=container,
        container_id=cid,
        volume=volume,
        image=image,
        unrelated_resources_modified=False,
        cleanup="Dedicated container/volume retained and stopped after task; UUID databases removed by E3 owner context",
    )
    (output / "created.json").write_bytes(canonical(public))
    for attempt in range(30):
        ready = subprocess.run(
            ["docker", "exec", container, "pg_isready", "-U", "postgres"], capture_output=True, timeout=5
        )
        if ready.returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError("dedicated_postgres_readiness_failed")
    port = int(
        json.loads(docker("inspect", container, "--format", "{{json .NetworkSettings.Ports}}"))["5432/tcp"][
            0
        ]["HostPort"]
    )
    password = secrets.token_urlsafe(48)
    role = "cw_e4bc_test_admin"
    sql = f"CREATE ROLE {role} LOGIN CREATEDB NOSUPERUSER NOCREATEROLE NOREPLICATION PASSWORD '{password}';\n"
    docker(
        "exec",
        "-i",
        container,
        "psql",
        "-U",
        "postgres",
        "-d",
        "postgres",
        "-v",
        "ON_ERROR_STOP=1",
        input=sql,
    )
    url = URL.create(
        "postgresql+psycopg",
        username=role,
        password=password,
        host="127.0.0.1",
        port=port,
        database="postgres",
    )
    (output / "test-admin.json").write_bytes(
        canonical(dict(CW_TEST_POSTGRES_ADMIN_URL=url.render_as_string(hide_password=False)))
    )
    admin = create_engine(url)
    try:
        with admin.connect() as connection:
            privilege = connection.execute(
                text(
                    "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication FROM pg_roles WHERE rolname=current_user"
                )
            ).one()
        if tuple(privilege) != (False, True, False, False):
            raise RuntimeError("dedicated_test_role_privileges_invalid")
        with owned_database(url.render_as_string(hide_password=False)) as owner:
            from citeweave.db import engine, migrate

            with engine().connect() as connection:
                require_owned_database(connection)
            migrate()
            with engine().connect() as connection:
                require_owned_database(connection)
                head = connection.scalar(text("SELECT version_num FROM alembic_version"))
            owned = dict(name=owner.name, oid=owner.oid, marker=owner.marker, alembic=head)
        with admin.connect() as connection:
            remains = connection.scalar(
                text("SELECT count(*) FROM pg_database WHERE datname=:name"), dict(name=owned["name"])
            )
        if remains:
            raise RuntimeError("dedicated_owned_probe_cleanup_failed")
        (output / "verification.json").write_bytes(
            canonical(
                dict(
                    **public,
                    port=port,
                    role_privileges=list(privilege),
                    owned_probe=owned,
                    uuid_database_removed=True,
                )
            )
        )
    finally:
        admin.dispose()
    print(
        json.dumps(
            dict(
                container=container, port=port, role="CREATEDB_ONLY", migration=head, owned_probe_removed=True
            )
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    setup(args.output)


if __name__ == "__main__":
    main()
