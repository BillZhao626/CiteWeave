"""Finite allowlisted history and known-configured-secret audit; no secret output."""

import hashlib
import json
import re
import subprocess
import sys
from urllib.parse import quote

from evaluation_e4bc import load
from evaluation_e5b import Store
from rc_readiness import OLD, RUN
from sqlalchemy.engine import make_url

from citeweave.settings import ROOT, settings


def run():
    store = Store(RUN / "postpackage-integrity") if "--postpackage" in sys.argv else Store(RUN)
    before = load(RUN / "historical-hashes.json")
    changed = [
        name
        for name, expected in before.items()
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected
    ]
    assert not changed
    actuals = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (OLD / "actual-union").glob("agent-*.json")
    }
    assert len(actuals) == 8
    store.write(
        "history-final-verification",
        dict(
            allowlist_files=len(before),
            changed=changed,
            original_actual_hashes=actuals,
            limits="Exact allowlisted files, not all historical data or database contents",
        ),
    )
    values = set()
    for line in (ROOT / ".env").read_text(encoding="utf8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            name, value = line.split("=", 1)
            if re.search(r"TOKEN|PASSWORD|API_KEY|DATABASE_URL", name) and len(value.strip()) >= 12:
                values.add(value.strip().strip("\"'"))
    admin = load(RUN / "environment-01/test-admin.json")["CW_TEST_POSTGRES_ADMIN_URL"]
    values.update((admin, make_url(admin).password))
    values.add(settings().gateway_token())
    variants = {
        variant
        for value in values
        if value and len(value) >= 12
        for variant in (value, quote(value, safe=""), json.dumps(value, ensure_ascii=False)[1:-1])
    }
    tracked = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
        )
        .decode("utf8")
        .split("\0")
    )
    allowed = [
        ROOT / name
        for name in tracked
        if name
        and not name.startswith("审计私有/")
        and (ROOT / name).suffix.lower()
        in {".md", ".json", ".yaml", ".yml", ".py", ".ts", ".tsx", ".cjs", ".toml"}
    ]
    allowed += [
        p
        for p in RUN.rglob("*")
        if p.is_file()
        and p.suffix in {".json", ".log", ".xml", ".md", ".html"}
        and not any(s in p.name for s in ("private", "test-admin", "model.stdout", "model.stderr"))
    ]
    allowed += list((ROOT / ".runtime/evaluation/e3/rc-final-gates").glob("*.log"))
    hits, scanned, skipped = [], 0, 0
    for path in sorted(set(allowed)):
        try:
            payload = path.read_text(encoding="utf8")
        except UnicodeDecodeError:
            skipped += 1
            continue
        scanned += 1
        if any(value in payload for value in variants):
            hits.append(path.relative_to(ROOT).as_posix())
    store.write(
        "known-secret-scan-final",
        dict(
            passed=not hits,
            scanned_utf8_files=scanned,
            non_utf8_skipped=skipped,
            hit_paths=hits,
            limits="Known configured text values and JSON/percent forms only; excludes private config/model logs, binary/dumps, unknown secrets and inaccessible history",
        ),
    )
    assert not hits, "rc_known_secret_export_blocked"
    store.write(
        "paid-closure-diagnostic-update",
        dict(
            original_marker="paid-closed.json",
            new_provider_requests=0,
            local_stage_probes="5OK/1TIMEOUT",
            local_profile_probes="1OK/1TIMEOUT",
            original_paid_root_cause="UNDETERMINED; no failure-stage observations",
            known_local_failure="binding/Pack deadline; geometry validation CPU hotspot",
            parameter_changes=0,
            paid_restart=False,
            b3="NOT_RUN",
            reason="No demonstrated causal repair for necessary real controlled verification",
        ),
    )
    print("RC_HISTORY_AND_KNOWN_SECRET_AUDIT", len(before), scanned, flush=True)


if __name__ == "__main__":
    run()
