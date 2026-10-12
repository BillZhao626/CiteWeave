"""Known configured secret scan and immutable receipt verification, explicit scope."""

import json
import re
from urllib.parse import quote

from rc_finalization import RUN, Store, load, source_identity, verify_history
from sqlalchemy.engine import make_url

from citeweave.settings import ROOT


def run(name):
    values = set()
    for line in (ROOT / ".env").read_text(encoding="utf8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            if re.search(r"TOKEN|PASSWORD|API_KEY|DATABASE_URL", key) and len(value.strip()) >= 12:
                values.add(value.strip().strip("\"'"))
    for path in RUN.rglob("configuration-private.json"):
        for key, value in load(path).items():
            if (
                value
                and len(value) >= 12
                and (re.search(r"TOKEN|PASSWORD", key) or ("URL" in key and "@" in value))
            ):
                values.add(value)
                if key == "CW_TEST_POSTGRES_ADMIN_URL":
                    values.add(make_url(value).password)
    variants = {
        v
        for value in values
        if value and len(value) >= 12
        for v in (value, quote(value, safe=""), json.dumps(value, ensure_ascii=False)[1:-1])
    }
    paths = [
        ROOT / n
        for n in source_identity()["files"]
        if (ROOT / n).suffix in {".py", ".json", ".md", ".toml", ".tsx", ".ts", ".yml", ".yaml"}
    ]
    paths += [
        p
        for p in RUN.rglob("*")
        if p.is_file()
        and p.suffix in {".md", ".json", ".html", ".xml", ".log"}
        and not any(n in p.name for n in ("private", "admin", "model.stdout", "model.stderr"))
    ]
    hits, skipped = [], 0
    for path in set(paths):
        try:
            payload = path.read_text(encoding="utf8")
        except UnicodeDecodeError:
            skipped += 1
            continue
        if any(v in payload for v in variants):
            hits.append(path.relative_to(ROOT).as_posix())
    Store(RUN).write(
        name,
        dict(
            passed=not hits,
            files=len(set(paths)),
            non_utf8_skipped=skipped,
            hits=hits,
            history=verify_history(),
            limits="Known current project and generated CI text credentials with JSON/percent forms only; private config/model logs/binaries/unknown secrets excluded",
        ),
    )
    assert not hits, "final_known_secret_scan_blocked"
    print("FINAL_KNOWN_SECRET_HISTORY_SCAN PASS", len(set(paths)), flush=True)


if __name__ == "__main__":
    import sys

    run(sys.argv[1])
