"""A critical selection can never silently turn missing tests into PASS."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from critical_selection import selected_nodes  # noqa: E402 - local CLI plugin under test


def test_fixed_inventory_and_critical_groups():
    manifest = json.loads((ROOT / "contracts/release-critical.json").read_bytes())
    groups = [selected_nodes(manifest, g) for g in ("owned", "product", "support")]
    assert list(map(len, groups)) == [342, 47, 3]
    assert len(set.union(*groups)) == 392
    assert manifest["historical_statuses"] == {"PASS": 395, "NOT_RUN": 97}


def test_missing_inventory_or_duplicate_node_rejected():
    manifest = json.loads((ROOT / "contracts/release-critical.json").read_bytes())
    manifest["rows"][0] = manifest["rows"][1]
    with pytest.raises(ValueError, match="denominator"):
        selected_nodes(manifest, "owned")


def test_service_ownership_mismatch_never_cleanup(monkeypatch):
    import ci_owned_services as services

    row = dict(id="exact", name="owned", label="cw.ci.owner", owner="uuid", image="pinned")
    monkeypatch.setattr(
        services,
        "load_inspect",
        lambda identity: dict(
            Id=identity, Name="/owned", Config=dict(Labels={"cw.ci.owner": "other"}, Image="pinned")
        ),
    )
    with pytest.raises(ValueError, match="identity_mismatch_preserved"):
        services.check(row)


def test_exact_selection_preserves_collection_order(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from critical_selection import pytest_collection_modifyitems

    manifest = json.loads((ROOT / "contracts/release-critical.json").read_bytes())
    nodes = list(selected_nodes(manifest, "support"))
    items = [SimpleNamespace(nodeid=n) for n in reversed(nodes)] + [SimpleNamespace(nodeid="not-critical")]
    original = items[:3]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf8")
    monkeypatch.setenv("CW_CRITICAL_MANIFEST", str(path))
    monkeypatch.setenv("CW_CRITICAL_GROUP", "support")
    pytest_collection_modifyitems(
        SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda **kwargs: None)), items
    )
    assert items == original


def test_unmaterialized_ledger_index_is_not_external_delete_target(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    import rc_integration as runner

    @contextmanager
    def transaction():
        yield SimpleNamespace(
            connection=lambda: None,
            scalars=lambda statement: [SimpleNamespace(name="synthetic-ledger-only", state="PUBLISHED")],
        )

    monkeypatch.setattr(runner, "transaction", transaction)
    monkeypatch.setattr(runner, "require_owned_database", lambda connection: None)
    monkeypatch.setattr(runner, "snapshot_collections", lambda client: {})
    written = {}
    runner.cleanup_product(
        SimpleNamespace(name="owned", oid=1, marker="proof"),
        None,
        {},
        SimpleNamespace(write=lambda name, value: written.update({name: value})),
    )
    assert written["cleanup-plan"]["rows"] == []
    assert written["cleanup-plan"]["absent_ledger_rows"][0]["reason"] == "NO_EXTERNAL_COLLECTION"
