"""Repeatable 392-node release-critical entry; safe local CI equivalent."""

import argparse
import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from critical_selection import selected_nodes
from qdrant_client import QdrantClient
from rc_finalization import Store, load, sha, source_identity

from citeweave.settings import ROOT, settings

MANIFEST = ROOT / "contracts/release-critical.json"


def group(root, name):
    from ci_owned_services import check

    config = load(root / "services/configuration-private.json")
    for row in load(root / "services/verified.json")["resources"]:
        check(row)
    os.environ.update(config)
    os.environ.update(
        CW_CRITICAL_MANIFEST=str(MANIFEST),
        CW_CRITICAL_GROUP=name,
        CW_BLOB_ROOT=str(root / (name + "-blobs")),
        CW_A1_FAULT_OUTPUT=str(root / (name + "-faults")),
    )
    settings.cache_clear()
    import pytest

    nodes = selected_nodes(load(MANIFEST), name)
    store = Store(root / name)
    args = [
        "-q",
        "-m",
        "integration",
        "-p",
        "critical_selection",
        *sorted({n.split("::", 1)[0] for n in nodes}),
        "--junitxml=" + str(store.root / "tests.xml"),
    ]
    if name == "product":
        from rc_integration import cleanup_product

        from citeweave.db import migrate
        from citeweave.evaluation.foundation.database_safety import owned_database

        client = QdrantClient(url=settings().qdrant_url, timeout=30)
        assert not client.get_collections().collections
        with owned_database() as owner:
            migrate()
            os.environ["CW_DATABASE_URL"] = owner.url.render_as_string(hide_password=False)
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            try:
                code = pytest.main(args)
            finally:
                cleanup_product(owner, client, {}, store)
                os.environ.pop("CW_DATABASE_URL", None)
        client.close()
    else:
        code = pytest.main(args)
    suites = list(ET.parse(store.root / "tests.xml").iter("testsuite"))
    actual = {
        c.attrib["classname"].replace(".", "/") + ".py::" + c.attrib["name"]
        for c in ET.parse(store.root / "tests.xml").iter("testcase")
    }
    skips = sum(int(s.attrib["skipped"]) for s in suites)
    assert actual == nodes and not skips, "critical_missing_extra_or_skipped"
    store.write(
        "result",
        dict(
            exit_code=int(code),
            expected=len(nodes),
            actual=len(actual),
            skipped=skips,
            source_manifest_sha256=sha(MANIFEST),
            paid_requests=0,
            loopback_only=True,
        ),
    )
    return int(code)


def execute(root, model_python, groups=("owned", "product", "support")):
    from ci_owned_services import finish, start

    if root.exists():
        raise ValueError("fresh_ci_receipt_root_required")
    store = Store(root)
    store.write("source", source_identity())
    store.write(
        "identity",
        dict(
            head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
            dirty_source=True,
            manifest_sha256=sha(MANIFEST),
            platform=platform.platform(),
            python=sys.version,
            remote_ci="REMOTE_NOT_VERIFIED",
            provider_calls=0,
        ),
    )
    results = []
    try:
        start(root / "services", model_python)
        for name in groups:
            with (root / (name + ".log")).open("wb") as out:
                result = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts/ci_critical.py"),
                        "--output",
                        str(root),
                        "--group",
                        name,
                    ],
                    cwd=ROOT,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    timeout=1200,
                    env={**os.environ, "DEEPSEEK_API_KEY": "", "PYTHONIOENCODING": "utf8"},
                )
            results.append(dict(group=name, exit_code=result.returncode))
        store.write(
            "results",
            dict(
                groups=results,
                critical_total=sum(len(selected_nodes(load(MANIFEST), g)) for g in groups),
                full_critical_total=392,
                original_inventory_total=492,
                historical_not_run=97,
                historical_noncritical_pass=3,
                passed=all(r["exit_code"] == 0 for r in results),
                provider_calls=0,
            ),
        )
    finally:
        if (root / "services/before.json").exists():
            finish(root / "services")
    assert all(r["exit_code"] == 0 for r in results) and len(results) == len(groups)
    print("LOCAL_CRITICAL_CI PASS", groups, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model-python", type=Path)
    parser.add_argument("--group", choices=["owned", "product", "support"])
    parser.add_argument(
        "--groups",
        nargs="+",
        choices=["owned", "product", "support"],
        default=["owned", "product", "support"],
    )
    args = parser.parse_args()
    root = args.output.resolve()
    assert root.is_relative_to((ROOT / ".runtime").resolve())
    if args.group:
        raise SystemExit(group(root, args.group))
    assert args.model_python and args.model_python.is_file()
    assert len(set(args.groups)) == len(args.groups)
    execute(root, args.model_python.resolve(), tuple(args.groups))
