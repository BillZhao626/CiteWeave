"""Bind all 492 initially collected nodes to their actual final test receipts."""

import xml.etree.ElementTree as ET
from collections import Counter

from evaluation_e4bc import load
from evaluation_e5b import Store
from rc_readiness import RUN


def run():
    source = load(RUN / "integration-inventory.json")
    rows = {row["nodeid"]: dict(row) for row in source["rows"]}
    receipts = [
        "integration-owned-final.xml",
        "integration-fault-output-repair.xml",
        "integration-product-final.xml",
        "broker-audit/tests.xml",
        "integration-extra.xml",
        "integration-workspace-03.xml",
    ]
    for name in receipts:
        path = RUN / name
        assert path.exists(), name
        for case in ET.parse(path).iter("testcase"):
            node = case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
            assert node in rows, node
            status = "PASS"
            if case.find("failure") is not None or case.find("error") is not None:
                status = "FAIL"
            if case.find("skipped") is not None:
                status = "SKIPPED"
            rows[node].update(status=status, receipt=name, duration_seconds=float(case.attrib["time"]))
    for row in rows.values():
        if row["file"] == "tests/test_operational_trace_migration.py":
            row.update(
                category=1,
                group="owned-migration",
                reason="Converted to UUID/OID/marker guarded owned PG; populated0013 facts/triggers verified",
            )
        if row["category"] == 1:
            assert row["status"] == "PASS", row["nodeid"]
        if row["status"] == "NOT_RUN":
            row["reason"] += "; Not counted as passing or equivalent coverage"
    data = dict(
        total=len(rows),
        rows=list(rows.values()),
        categories=dict(Counter(str(row["category"]) for row in rows.values())),
        statuses=dict(Counter(row["status"] for row in rows.values())),
        critical_total=sum(row["category"] == 1 for row in rows.values()),
        critical_pass=sum(row["category"] == 1 and row["status"] == "PASS" for row in rows.values()),
        provider_paid_calls=0,
        receipts=receipts,
        limits="Distinct pytest integration nodes, not summed retries. Workspace's single Python node includes one actual snapshot workflow and three mode-specific Playwright skips; these skips are not passes. E1B live4PDF855children not repeated.",
    )
    Store(RUN).write("integration-audit-final", data)
    print(data["total"], data["statuses"], data["critical_pass"], flush=True)


if __name__ == "__main__":
    run()
