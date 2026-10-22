"""Portable path layout tests use synthetic identities, never paid requests."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from citeweave.evaluation.foundation import e2_runtime as runtime
from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.receipt_layout import (
    MAP_FILE,
    REVISION,
    case_directory_manifest,
    resolve_case_directory,
)


def mapped(tmp_path, pairs):
    mapping = case_directory_manifest(pairs)
    (tmp_path / MAP_FILE).write_bytes(canonical(mapping))
    (tmp_path / "manifest.json").write_bytes(
        canonical(dict(receipt_layout=dict(revision=REVISION, file=MAP_FILE, sha256=digest(mapping))))
    )
    return mapping


def test_directory_map_is_stable_short_and_keeps_full_identities(tmp_path):
    pairs = [("long-development-arm", "synthetic-h3-settings-unknown-reserved"), ("second", "same-case")]
    first = mapped(tmp_path, pairs)
    assert first == case_directory_manifest(reversed(pairs))
    entry = next(item for item in first["entries"] if item["arm"] == pairs[0][0])
    path = resolve_case_directory(tmp_path, *pairs[0])
    assert path == tmp_path / entry["directory"]
    assert len(path.name) == 22
    assert entry["case_id"] == pairs[0][1]
    assert resolve_case_directory(tmp_path, *pairs[1]) != path


def test_legacy_read_path_and_receipt_bytes_are_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    root = tmp_path / ".runtime/evaluation/e2/short"
    old = resolve_case_directory(root, "old-arm", "old-case")
    assert old == root / "old-arm" / "old-case"
    store = runtime.ReceiptStore(old)
    original = dict(task_id="old-case", full_source="原文", status="ACCEPTED")
    store.preflight_task("old-case")
    target = store.write("execution-old-case", original)
    assert target.read_bytes() == canonical(original)
    assert sorted(p.name for p in old.iterdir()) == ["execution-old-case.json"]
    with pytest.raises(FileExistsError):
        store.write("execution-old-case", dict(status="changed"))
    assert target.read_bytes() == canonical(original)


@pytest.mark.parametrize(
    "mutation,code",
    [
        (lambda m: m["entries"][0].update(directory="../outside"), "identity_conflict"),
        (lambda m: m["entries"][0].update(directory="cases/c-" + "a" * 20), "identity_conflict"),
        (lambda m: m["entries"].append(m["entries"][0]), "map_invalid"),
        (lambda m: m.update(unexpected=True), "map_invalid"),
        (lambda m: m.update(revision="other"), "identity_conflict"),
    ],
)
def test_tampered_mapping_fails_closed(tmp_path, mutation, code):
    mapping = mapped(tmp_path, [("arm", "case")])
    mutation(mapping)
    (tmp_path / MAP_FILE).write_bytes(canonical(mapping))
    with pytest.raises(ValueError, match=code):
        resolve_case_directory(tmp_path, "arm", "case")


def test_map_manifest_and_row_identity_are_both_bound(tmp_path):
    mapped(tmp_path, [("arm", "case")])
    relative = resolve_case_directory(tmp_path, "arm", "case").relative_to(tmp_path).as_posix()
    row = dict(arm="arm", case_id="case", artifact_directory=relative)
    assert resolve_case_directory(tmp_path, "arm", "case", row=row) == tmp_path / relative
    with pytest.raises(ValueError, match="row_identity_conflict"):
        resolve_case_directory(tmp_path, "arm", "case", row={**row, "case_id": "other"})
    with pytest.raises(ValueError, match="row_path_conflict"):
        resolve_case_directory(tmp_path, "arm", "case", row={**row, "artifact_directory": "other"})
    with pytest.raises(ValueError, match="unregistered"):
        resolve_case_directory(tmp_path, "arm", "unregistered")
    (tmp_path / "manifest.json").write_bytes(canonical(dict(receipt_layout={})))
    with pytest.raises(ValueError, match="manifest_conflict"):
        resolve_case_directory(tmp_path, "arm", "case")


def test_row_cannot_invent_short_layout_without_registered_map(tmp_path):
    with pytest.raises(ValueError, match="row_path_conflict"):
        resolve_case_directory(
            tmp_path,
            "arm",
            "case",
            row=dict(arm="arm", case_id="case", artifact_directory="cases/c-invented"),
        )


def test_missing_map_cannot_silently_hide_registered_raw_receipts(tmp_path):
    mapped(tmp_path, [("arm", "case")])
    (tmp_path / MAP_FILE).unlink()
    with pytest.raises(ValueError, match="map_missing"):
        resolve_case_directory(tmp_path, "arm", "case")


@pytest.mark.parametrize("arm,case", [("../arm", "case"), ("arm", "case/name"), ("arm", "")])
def test_invalid_identity_cannot_be_mapped(tmp_path, arm, case):
    with pytest.raises(ValueError, match="identity_invalid"):
        resolve_case_directory(tmp_path, arm, case)


def test_symlink_destination_is_rejected(tmp_path):
    mapped(tmp_path, [("arm", "case")])
    path = resolve_case_directory(tmp_path, "arm", "case")
    path.parent.mkdir()
    outside = tmp_path / "other"
    outside.mkdir()
    try:
        path.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not permit creating this synthetic symlink")
    with pytest.raises(ValueError, match="path_invalid"):
        resolve_case_directory(tmp_path, "arm", "case")


def test_long_path_rejected_before_any_database_or_admission(tmp_path, monkeypatch):
    # No directory creation is needed to prove the portable limit failure.
    store = object.__new__(runtime.ReceiptStore)
    store.root = tmp_path / ("a" * 80) / ("b" * 80)
    monkeypatch.setattr(runtime, "transaction", lambda: pytest.fail("must preflight before database"))
    monkeypatch.setattr(runtime.core, "admit", lambda *a: pytest.fail("must preflight before admit"))
    with pytest.raises(ValueError, match="portable_path_limit"):
        runtime.execute_task(
            SimpleNamespace(id="synthetic-settings-unknown-reserved__T1"),
            {},
            (),
            conversation_id=None,
            expected_head=None,
            store=store,
            budget=None,
            accounting=None,
            limits=None,
            campaign_id="synthetic",
            dataset_sha256="a" * 64,
            configuration=None,
            pilot=False,
            guard=lambda: None,
        )


def test_unwritable_receipts_fail_before_admission(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    store = runtime.ReceiptStore(tmp_path / ".runtime/evaluation/e2/short")
    original_open = Path.open

    def denied(path, *args, **kwargs):
        if path.name.startswith("receipt-preflight-"):
            raise PermissionError("synthetic write denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied)
    monkeypatch.setattr(runtime, "transaction", lambda: pytest.fail("must preflight before database"))
    monkeypatch.setattr(runtime.core, "admit", lambda *a: pytest.fail("must preflight before admit"))
    with pytest.raises(PermissionError, match="synthetic write denied"):
        runtime.execute_task(
            SimpleNamespace(id="synthetic-case"),
            {},
            (),
            conversation_id=None,
            expected_head=None,
            store=store,
            budget=None,
            accounting=None,
            limits=None,
            campaign_id="synthetic",
            dataset_sha256="a" * 64,
            configuration=None,
            pilot=False,
            guard=lambda: None,
        )
    assert list(store.root.iterdir()) == []


def test_short_layout_removes_original_long_arm_and_case_components(tmp_path):
    # Same shape as the actual failure: generation root, repeated full arm,
    # full case, then the unchanged long task receipt filename.
    arm = "develop-35-whole-rule-compact-full33"
    case = "cw-primary-h3-settings-unknown-reserved"
    mapped(tmp_path, [(arm, case)])
    legacy = tmp_path / arm / case
    compact = resolve_case_directory(tmp_path, arm, case)
    filename = f"candidates-{case}__T1.json"
    assert len(str(legacy / filename)) - len(str(compact / filename)) >= 40
    assert json.loads((tmp_path / MAP_FILE).read_bytes())["entries"][0]["case_id"] == case
