"""Small, identity-preserving directory map for new real E2E receipts.

Task and Provider identities remain full and unchanged. Historical executions
without this map retain their original arm/task directory layout.
"""

import json
import re
from pathlib import Path

from citeweave.evaluation.foundation.contracts import digest

REVISION = "portable-case-directories-v1"
MAP_FILE = "case-directories.json"


def _identity(arm, case_id):
    if not all(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", value)
        for value in (arm, case_id)
    ):
        raise ValueError("e2_case_directory_identity_invalid")
    return dict(arm=arm, case_id=case_id)


def _relative(arm, case_id):
    return "cases/c-" + digest(_identity(arm, case_id))[:20]


def case_directory_manifest(planned):
    identities = [_identity(arm, case_id) for arm, case_id in planned]
    if len({(item["arm"], item["case_id"]) for item in identities}) != len(identities):
        raise ValueError("e2_case_directory_duplicate_identity")
    entries = [
        dict(**item, directory=_relative(item["arm"], item["case_id"]))
        for item in sorted(identities, key=lambda item: (item["arm"], item["case_id"]))
    ]
    if len({item["directory"] for item in entries}) != len(entries):
        raise ValueError("e2_case_directory_hash_collision")
    return dict(revision=REVISION, entries=entries)


def resolve_case_directory(root, arm, case_id, *, row=None):
    """Read the registered short layout, or exactly the original legacy path."""
    _identity(arm, case_id)
    supplied_root = Path(root).absolute()
    if any(part.is_symlink() or part.is_junction() for part in (supplied_root, *supplied_root.parents)):
        raise ValueError("e2_case_directory_path_invalid")
    root = supplied_root.resolve()
    mapping = root / MAP_FILE
    if mapping.is_symlink():
        raise ValueError("e2_case_directory_map_invalid")
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes()) if manifest_path.exists() else {}
    if mapping.exists():
        value = json.loads(mapping.read_bytes())
        if not isinstance(value, dict) or set(value) != {"revision", "entries"}:
            raise ValueError("e2_case_directory_map_invalid")
        try:
            pairs = [(item["arm"], item["case_id"]) for item in value["entries"]]
            expected = case_directory_manifest(pairs)
        except (KeyError, TypeError, ValueError):
            raise ValueError("e2_case_directory_map_invalid") from None
        if value != expected:
            raise ValueError("e2_case_directory_map_identity_conflict")
        entries = {(item["arm"], item["case_id"]): item["directory"] for item in value["entries"]}
        if (arm, case_id) not in entries:
            raise ValueError("e2_case_directory_unregistered")
        relative = entries[(arm, case_id)]
        if manifest_path.exists():
            registered = manifest.get("receipt_layout")
            if registered != dict(revision=REVISION, file=MAP_FILE, sha256=digest(value)):
                raise ValueError("e2_case_directory_manifest_conflict")
    else:
        if "receipt_layout" in manifest:
            raise ValueError("e2_case_directory_map_missing")
        relative = arm + "/" + case_id
    if row is not None:
        if row.get("arm") != arm or row.get("case_id") != case_id:
            raise ValueError("e2_case_directory_row_identity_conflict")
        if row.get("artifact_directory", relative) != relative:
            raise ValueError("e2_case_directory_row_path_conflict")
    path = root / relative
    if not path.resolve().is_relative_to(root) or any(
        part.is_symlink() or part.is_junction() for part in (path, *path.parents)
    ):
        raise ValueError("e2_case_directory_path_invalid")
    return path
