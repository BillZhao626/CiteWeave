"""Classify every collected integration node; run only explicitly isolated groups."""

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

from evaluation_e4bc import load
from evaluation_e4bc_pilot import load_admin_config, snapshot_collections
from evaluation_e5b import Store
from qdrant_client import QdrantClient
from rc_readiness import RUN
from sqlalchemy import select

from citeweave.db import migrate, transaction
from citeweave.domain import (
    DocumentRow,
    IndexRow,
    IngestionJobRow,
    KnowledgeBaseRow,
    OperationRow,
    VersionRow,
)
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.settings import ROOT, settings

sys.path.insert(0, str(ROOT))  # Same repository import root as `python -m pytest`.


def cleanup_product(owner, client, before, store):
    rows, absent = [], []
    current = snapshot_collections(client)
    with transaction() as db:
        require_owned_database(db.connection())
        for index in db.scalars(select(IndexRow)):
            # Product tests include synthetic ledger-only index names. There is
            # no external delete target when that name is absent from Qdrant.
            # Every actual external collection still needs the complete PG join.
            if index.name not in current:
                absent.append(dict(name=index.name, state=index.state, reason="NO_EXTERNAL_COLLECTION"))
                continue
            version = db.get(VersionRow, index.version_id)
            document = db.get(DocumentRow, version.document_id) if version else None
            kb = db.get(KnowledgeBaseRow, version.kb_id) if version else None
            if (
                document is None
                or document.kb_id != version.kb_id
                or kb is None
                or kb.workspace_id != index.workspace_id
            ):
                raise ValueError("rc_index_version_ownership_mismatch")
            suffix = f"v{index.version_id.hex}_f{index.fence}"
            allowed = {"cw1_" + suffix}
            if index.job_id:
                job = db.get(IngestionJobRow, index.job_id)
                if job.document_version_id != index.version_id or job.fence < index.fence:
                    raise ValueError("rc_index_job_ownership_mismatch")
                allowed.update(f"cw{n}_v{index.version_id.hex}_j{job.id.hex}_f{index.fence}" for n in (2, 3))
            for op in db.scalars(select(OperationRow).where(OperationRow.target == str(index.version_id))):
                if op.kind == "embedding_index":
                    allowed.add(f"cw3x_{index.version_id.hex}_{op.id.hex}_a{index.fence}")
            if index.name not in allowed or index.name in before:
                raise ValueError("rc_exact_index_ownership_unproven")
            rows.append(dict(name=index.name, version=str(index.version_id), fence=index.fence))
    exact = {r["name"] for r in rows}
    if set(current) - set(before) - exact:
        raise ValueError("rc_unregistered_external_collection_preserved")
    store.write(
        "cleanup-plan",
        dict(
            database=owner.name,
            oid=owner.oid,
            marker=owner.marker,
            rows=rows,
            absent_ledger_rows=absent,
            current=current,
        ),
    )
    for name in sorted(set(current) - set(before)):
        client.delete_collection(name)
    after = snapshot_collections(client)
    if after != before:
        raise ValueError("rc_original_collections_changed")
    store.write("collections-after", after)


PRODUCT = {
    "test_api.py",
    "test_m1_endtoend.py",
    "test_m2_lifecycle.py",
    "test_m2_operations.py",
    "test_m3_index_lifecycle.py",
    "test_eval_recovery.py",
    "test_product_inspection.py",
    "test_provider_phase_fencing.py",
    "test_query_admission.py",
    "test_structural_ingestion.py",
    "test_structural_query_integration.py",
}
EXTERNAL = {"test_evaluation_e1a_public.py", "test_evaluation_e1b_live.py", "test_evaluation_core_browser.py"}
LEGACY = {"test_jobs.py", "test_v02_dev_migration_0012.py"}


def inventory():
    rows = []
    for line in (RUN / "integration-collection.log").read_text("utf8").splitlines():
        if not re.match(r"^tests/[^:]+::", line):
            continue
        path = line.split("::", 1)[0]
        name = path.split("/")[-1]
        source = (ROOT / path).read_text("utf8")
        if name in LEGACY:
            category, group, reason = (
                3,
                None,
                "Historical M0 jobs or DEV0012 campaign; current ingestion/0015/Provider tests cover release surfaces; old fixtures lack current ownership guard",
            )
        elif name in EXTERNAL:
            category, group, reason = (
                2,
                None,
                "Needs licensed source download/large corpus or selected Workspace projection; separately evidenced regression, no automatic external execution",
            )
        elif name == "test_m1_database.py":
            category, group, reason = (
                1,
                "migration",
                "Legacy empty-DB fixture requires guarded migration adaptation; remaining nodes run in owned product DB",
            )
        elif name == "test_runtime_broker_contract.py":
            category, group, reason = (
                1,
                "broker",
                "Requires new owned Redis for identity; PG dispatch node runs in owned product DB",
            )
        elif name in PRODUCT:
            category, group, reason = (
                1,
                "product",
                "Runner owns UUID/OID/marker PG, empty owned Qdrant, private blob root; real E5/BGE; synthetic Provider",
            )
        elif "isolated_pg" in source or "owned_database" in source:
            category, group, reason = (
                1,
                "owned",
                "Module uses proven owned_database fixture; actual PostgreSQL, synthetic Provider; optional real local retrieval/browser",
            )
        else:
            category, group, reason = 2, None, "Manual ownership review required before execution"
        rows.append(
            dict(
                nodeid=line,
                file=path,
                category=category,
                group=group,
                reason=reason,
                dependency="PG; Qdrant/models/browser where module uses them",
                status="NOT_RUN",
            )
        )
    if len(rows) != 492 or len({r["nodeid"] for r in rows}) != 492:
        raise ValueError("rc_integration_denominator_drift")
    Store(RUN).write(
        "integration-inventory",
        dict(
            total=len(rows),
            rows=rows,
            categories={str(c): sum(r["category"] == c for r in rows) for c in (1, 2, 3, 4)},
        ),
    )
    print("RC_INTEGRATION_INVENTORY", len(rows), flush=True)


def prepare():
    load_admin_config(RUN / "environment-01/test-admin.json")
    os.environ.update(
        CW_RUN_INTEGRATION="1",
        DEEPSEEK_API_KEY="",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        PYTHONIOENCODING="utf8",
        CW_QDRANT_URL=load(RUN / "environment-01/qdrant-owned.json")["url"],
        CW_BLOB_ROOT=str(RUN / "integration-blobs"),
        CW_A1_FAULT_OUTPUT=str(RUN / "integration-fault-receipts"),
    )
    settings.cache_clear()


def run(group, name=None, failed_from="owned"):
    prepare()
    rows = load(RUN / "integration-inventory.json")["rows"]
    nodes = [r["nodeid"] for r in rows if r["group"] == group]
    if group == "repair":
        nodes = [
            c.attrib["classname"].replace(".", "/") + ".py::" + c.attrib["name"]
            for c in ET.parse(RUN / ("integration-" + failed_from + ".xml")).iter("testcase")
            if c.find("failure") is not None or c.find("error") is not None
        ]
    if group == "product":
        nodes += [
            r["nodeid"]
            for r in rows
            if r["file"].endswith("test_m1_database.py")
            and "test_empty_database_migration" not in r["nodeid"]
        ]
    if group == "product-check":
        nodes = [
            "tests/test_m3_index_lifecycle.py::test_experimental_index_failure_retry_is_fenced_and_does_not_replace_active",
            "tests/test_m1_endtoend.py::test_real_pipeline_stream_replay_scope_and_version_provenance[m3-context]",
        ]
        nodes += [
            r["nodeid"] for r in rows if "test_dispatch_outside_transaction_and_deadline" in r["nodeid"]
        ]
    name = name or group
    if not re.fullmatch(r"[a-z0-9-]{1,40}", name):
        raise ValueError("rc_bounded_output_name")
    output = RUN / ("integration-" + name + ".xml")
    os.environ["CW_BLOB_ROOT"] = str(RUN / ("integration-blobs-" + name))
    os.environ["CW_A1_FAULT_OUTPUT"] = str(RUN / ("integration-fault-receipts-" + name))
    settings.cache_clear()
    if output.exists():
        raise ValueError("rc_fresh_integration_result_required")
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-m",
        "integration",
        *sorted({n.split("::", 1)[0] for n in nodes}),
        "--junitxml=" + str(output),
    ]
    if group in {"owned", "repair"}:
        if group == "repair":
            command = [sys.executable, "-m", "pytest", "-q", *nodes, "--junitxml=" + str(output)]
        with (RUN / ("integration-" + name + ".log")).open("wb") as stream:
            result = subprocess.run(
                command, cwd=ROOT, env=os.environ, stdout=stream, stderr=subprocess.STDOUT, timeout=900
            )
        code = result.returncode
    else:
        # A session-level outer ownership context is used only for old product
        # modules that do not create their own database or change its identity.
        import pytest

        client = QdrantClient(url=settings().qdrant_url, timeout=30)
        before = snapshot_collections(client)
        if before:
            raise ValueError("rc_empty_owned_index_required")
        with owned_database() as owner:
            migrate()
            os.environ["CW_DATABASE_URL"] = owner.url.render_as_string(hide_password=False)
            Store(RUN).write(
                "integration-" + name + "-owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker)
            )
            try:
                code = pytest.main(["-q", *nodes, "--junitxml=" + str(output)])
            finally:
                with transaction() as db:
                    require_owned_database(db.connection())
                    jobs = [str(j) for j in db.scalars(select(IngestionJobRow.id))]
                Store(RUN / ("integration-" + name + "-cleanup")).write("registered-jobs", jobs)
                cleanup_product(owner, client, before, Store(RUN / ("integration-" + name + "-cleanup")))
                os.environ.pop("CW_DATABASE_URL", None)
        client.close()
    suites = list(ET.parse(output).getroot().iter("testsuite"))
    record = dict(
        passed=code == 0,
        exit_code=int(code),
        tests=sum(int(s.attrib["tests"]) for s in suites),
        failures=sum(int(s.attrib["failures"]) + int(s.attrib["errors"]) for s in suites),
        skips=sum(int(s.attrib["skipped"]) for s in suites),
        selected_nodeids=nodes,
        paid_provider_calls=0,
    )
    Store(RUN).write("integration-" + name, record)
    print("RC_INTEGRATION", group, json.dumps(record | {"selected_nodeids": len(nodes)}), flush=True)
    raise SystemExit(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["inventory", "owned", "product", "product-check", "repair"])
    parser.add_argument("--name")
    parser.add_argument("--failed-from", default="owned", choices=["owned", "owned-final"])
    args = parser.parse_args()
    inventory() if args.action == "inventory" else run(args.action, args.name, args.failed_from)
