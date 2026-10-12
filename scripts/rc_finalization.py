"""New provider-free finalization receipts; frozen RC evidence is read-only."""

import hashlib
import json
import subprocess
from pathlib import Path

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.settings import ROOT

OLD = ROOT / ".runtime/evaluation/e5b/rc-20261012"
RUN = ROOT / ".runtime/evaluation/e5b/rc-final-20261012"


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        if not self.root.is_relative_to((ROOT / ".runtime").resolve()):
            raise ValueError("ignored_receipts_required")
        if any(p.is_symlink() or p.is_junction() for p in (self.root, *self.root.parents)):
            raise ValueError("receipt_links_forbidden")
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, name, value):
        with (self.root / (name + ".json")).open("xb") as stream:
            stream.write(canonical(value))


def load(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_identity():
    paths = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
        )
        .decode("utf8")
        .split("\0")
    )
    hashes = {
        name: sha(ROOT / name)
        for name in paths
        if name
        and not name.startswith("审计私有/")
        and (
            name.startswith(
                (
                    "src/",
                    "scripts/",
                    "tests/",
                    "migrations/",
                    "deploy/",
                    "contracts/",
                    "apps/web/",
                    ".github/",
                )
            )
            or name in {"pyproject.toml", "uv.lock", ".env.example"}
        )
    }
    return dict(
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        files=hashes,
        canonical_sha256=hashlib.sha256(canonical(hashes)).hexdigest(),
    )


def verify_history():
    before = load(RUN / "historical-hashes.json")
    changed = [name for name, expected in before.items() if sha(ROOT / name) != expected]
    if changed:
        raise ValueError("frozen_rc_receipt_changed")
    return dict(
        files=len(before),
        changed=changed,
        limits="Explicit original receipts/snapshots/package allowlist only",
    )
