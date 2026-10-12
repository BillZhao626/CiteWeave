"""Exact versioned integration selection and hard local-network boundary for CI."""

import ipaddress
import json
import os
import socket
from pathlib import Path

import pytest


def selected_nodes(manifest, group):
    rows = manifest["rows"]
    if len(rows) != 492 or len({r["nodeid"] for r in rows}) != 492:
        raise ValueError("critical_manifest_denominator_invalid")
    if sum(r["release_critical"] for r in rows) != 392:
        raise ValueError("critical_manifest_selection_invalid")
    return {r["nodeid"] for r in rows if r["release_critical"] and r["group"] == group}


def pytest_collection_modifyitems(config, items):
    manifest = json.loads(Path(os.environ["CW_CRITICAL_MANIFEST"]).read_bytes())
    expected = selected_nodes(manifest, os.environ["CW_CRITICAL_GROUP"])
    by = {item.nodeid.replace("\\", "/"): item for item in items}
    if not expected or expected - by.keys():
        raise pytest.UsageError("critical_nodes_missing_or_empty")
    deselected = [item for name, item in by.items() if name not in expected]
    config.hook.pytest_deselected(items=deselected)
    # Module-scoped migration fixtures require their original first-test empty
    # table assertion. Select without inventing a new execution order.
    items[:] = [item for name, item in by.items() if name in expected]


@pytest.fixture(autouse=True)
def local_network_only(monkeypatch):
    original = socket.socket.connect

    def guarded(connection, address):
        if isinstance(address, tuple):
            host = address[0]
            if host != "localhost":
                try:
                    allowed = ipaddress.ip_address(host).is_loopback
                except ValueError:
                    allowed = False
                if not allowed:
                    raise RuntimeError("ci_non_loopback_network_forbidden")
        return original(connection, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
