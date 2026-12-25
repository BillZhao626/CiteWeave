"""Run public, provider-free checks from any clean checkout."""

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# These design documents describe a future milestone, not current release identity.
# Keep the public version guard strict everywhere else, including alpha identities.
FUTURE_EVALUATION_DOCS = frozenset(
    {
        "docs/V03_EVALUATION_SPEC.md",
        "docs/V03_EVALUATION_ASSETS.md",
        "docs/V03_BENCHMARK_GOVERNANCE.md",
        "docs/V03_METRICS_AND_ATTRIBUTION.md",
        "docs/V03_EXPERIMENT_CERTIFICATION.md",
        "docs/V03_RC_EXECUTION_PLAN.md",
        "docs/V03_RC_READINESS_REPORT.md",
        "docs/V03_RC_CAPABILITY_MATRIX.md",
        "docs/V03_RC_INTEGRATION_AUDIT.md",
        "docs/V03_RC_RELEASE_AUDIT.md",
        "docs/V03_BOUNDED_RC_CONTRACT.md",
        "docs/V03_RC_FINALIZATION.md",
        "docs/V03_RC_RELEASE_NOTES.md",
        "docs/V04_M0_M1_HANDOFF.md",
        # Owner's fixed milestone scope explicitly denies a product release.
        "docs/OWNER_E2E_DECISIONS_20261017.md",
        "docs/adr/0051-local-prerelease-critical-ci-and-performance-baseline.md",
        # Historical E3 records explicitly deny a product release. Their target
        # milestone mentions are not active package/API/UI version identities.
        "docs/EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md",
        "docs/EVALUATION_CORE_V1_FREEZE.md",
        "docs/EVALUATION_CORE_V1_OWNER_FREEZE_DECISION.md",
        "docs/V04_ENGINEERING_ROADMAP.md",
        "docs/adr/0050-bounded-release-candidate-and-agentops-roadmap.md",
    }
)

# Exact historical milestone titles only. Other version claims in these files
# still pass through the active-identity guard; history is never rewritten.
MILESTONE_VERSION = "v" + "0.3.0"
HISTORICAL_MILESTONE_LINES = {
    "docs/FINAL_OWNER_GOLD_DECISION.md": (
        f"“CiteWeave {MILESTONE_VERSION} — Final Gold Decision & Representative Technical Corpus Alignment”.",
    ),
    "docs/V030_QUALITY_RECOVERY_DECISION.md": (f"# {MILESTONE_VERSION} quality recovery decision",),
    "docs/V030_RELEASE_QUALITY_DECISION.md": (f"# {MILESTONE_VERSION} release quality decision",),
    "scripts/real_e2e_reports.py": (f'        "{MILESTONE_VERSION} release quality decision",',),
    "docs/V030_ANSWER_QUALITY_BASELINE_REPORT.md": (
        f"# {MILESTONE_VERSION} 实际答案级 Development Quality Baseline",
    ),
    "docs/V030_CLAIM_BINDING_COMPARISON_REPORT.md": (
        f"# {MILESTONE_VERSION} claim-binding control: rejected for promotion",
    ),
    "docs/V030_CLARIFICATION_RECOVERY_REPORT.md": (
        f"# {MILESTONE_VERSION} clarification recovery challenger",
    ),
    "docs/V030_COMPLETE_ATOM_JSON_CONTROL_REPORT.md": (f"# {MILESTONE_VERSION} 完整原文 JSON 绑定对照",),
    "docs/V030_FROZEN_VALIDATION_PAIR_REPORT.md": (
        f"# {MILESTONE_VERSION} frozen Development validation pair",
    ),
    "docs/V030_RFC_AND_3GPP_TRANSFER_REPORT.md": (
        f"2026-10-20. Existing {MILESTONE_VERSION} Goal, cumulative grant, RFC33, Gold, Owner decisions,",
    ),
    "docs/V030_SEMANTIC_ROUTE_AND_PROMPT_RECOVERY_REPORT.md": (
        f"# {MILESTONE_VERSION} 路线语义与完整回答修复",
    ),
    "docs/V030_STORAGE_AND_LEAN_REVIEW_REPORT.md": (
        f"# {MILESTONE_VERSION} storage recovery and lean answer review",
        f"threshold was changed. The current candidate is not eligible for {MILESTONE_VERSION} publication.",
    ),
    "docs/V030_UNIT_ADMISSION_REJECTION_REPORT.md": (
        f"# {MILESTONE_VERSION} whole-unit admission: rejected",
    ),
}


def check_release_metadata():
    from citeweave.release import DISPLAY_VERSION, PYTHON_VERSION

    versions = {
        "pyproject.toml": tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
            "version"
        ],
        "apps/web/package.json": json.loads((ROOT / "apps/web/package.json").read_text(encoding="utf-8"))[
            "version"
        ],
    }
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    packages = [p for p in lock["package"] if p["name"] == "citeweave-rag"]
    if len(packages) != 1:
        raise SystemExit("Expected one source package in uv.lock")
    versions["uv.lock"] = packages[0]["version"]
    for name in ("contracts/openapi.json", "apps/web/openapi.json"):
        versions[name] = json.loads((ROOT / name).read_text(encoding="utf-8"))["info"]["version"]
    for name, version in versions.items():
        expected = PYTHON_VERSION if name in {"pyproject.toml", "uv.lock"} else DISPLAY_VERSION
        if version != expected:
            raise SystemExit(f"Release version mismatch: {name}")
    obsolete = re.compile(r"\b(?:v?0[.]3[.]0(?:a\d+|-alpha(?:[.]\d+)?)|v0[.]3[.]0)\b")
    if (ROOT / ".git").exists():
        # Ignored operator history is outside the current public source candidate.
        tracked = (
            subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
            .stdout.decode("utf-8")
            .split("\0")
        )
        paths = [
            ROOT / name
            for name in tracked
            if name in {"README.md", "HANDOFF.md", "AGENTS.md"}
            or (name.startswith("docs/") and name.endswith(".md"))
            or (name.startswith(("src/", "scripts/")) and name.endswith(".py"))
        ]
    else:
        # Portable source exports have no Git metadata and contain allowlisted source only.
        paths = [ROOT / "README.md", ROOT / "HANDOFF.md", ROOT / "AGENTS.md"]
        paths += list((ROOT / "docs").rglob("*.md"))
        paths += list((ROOT / "src").rglob("*.py"))
        paths += list((ROOT / "scripts").glob("*.py"))
    for path in paths:
        content = path.read_text(encoding="utf-8")
        content = content.replace(DISPLAY_VERSION, "local-bounded-candidate")
        historical = HISTORICAL_MILESTONE_LINES.get(path.relative_to(ROOT).as_posix(), ())
        content = "\n".join(
            "historical-milestone-title" if line in historical else line for line in content.splitlines()
        )
        if path.relative_to(ROOT).as_posix() in FUTURE_EVALUATION_DOCS:
            content = re.sub(r"\bv?0[.]3[.]0\b(?!a\d|-alpha)", "future-evaluation-design", content)
        if obsolete.search(content):
            raise SystemExit(f"Obsolete release identity: {path.relative_to(ROOT)}")
    print("Local bounded RC metadata is consistent; last published release remains 0.2.0", flush=True)


def main():
    check_release_metadata()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CW_")}
    env.update(
        DEEPSEEK_API_KEY="",
        CW_ADMIN_TOKEN="",
        CW_DB_PASSWORD="",
        CW_DATABASE_URL="",
        CW_MODEL_TOKEN="",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        PYTHONIOENCODING="utf-8",
    )
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js is required; see docs/QUICKSTART.md")
    documents = [
        "README.md",
        "THIRD_PARTY_NOTICES.md",
        "docs/README.md",
        "docs/ARCHITECTURE.md",
        "docs/QUICKSTART.md",
        "docs/LOCAL_READER.md",
        "CHANGELOG.md",
        "docs/CORPUS.md",
        "docs/V02_RELEASE_READINESS.md",
    ]
    for name in documents:
        path = ROOT / name
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if "://" not in target and not target.startswith("#"):
                if not (path.parent / target.split("#")[0]).is_file():
                    raise SystemExit(f"Missing documentation target in {name}: {target}")
    for name in ("LICENSE", ".env.example", "uv.lock", "apps/web/pnpm-lock.yaml"):
        if not (ROOT / name).is_file():
            raise SystemExit(f"Missing release file: {name}")
    scopes = ["src", "tests", "scripts", "migrations"]
    checks = [
        ("backend lint", [sys.executable, "-m", "ruff", "check", *scopes], ROOT),
        ("backend format", [sys.executable, "-m", "ruff", "format", "--check", *scopes], ROOT),
        ("offline tests", [sys.executable, "-m", "pytest", "-q", "-ra", "-m", "not integration"], ROOT),
        ("PDF.js assets and notices", [sys.executable, "scripts/prepare_web.py"], ROOT),
        ("generated API contracts", [sys.executable, "scripts/check_contracts.py"], ROOT),
        ("frontend typecheck", [node, "node_modules/typescript/bin/tsc", "--noEmit"], ROOT / "apps/web"),
        ("frontend lint", [node, "node_modules/eslint/bin/eslint.js", "."], ROOT / "apps/web"),
        ("frontend tests", [node, "node_modules/vitest/vitest.mjs", "run"], ROOT / "apps/web"),
        ("frontend build", [node, "node_modules/vite/bin/vite.js", "build"], ROOT / "apps/web"),
    ]
    for label, command, cwd in checks:
        print(f"Checking {label}", flush=True)
        # The complete local suite measured 392s on Windows. Keep the same
        # assertions and a finite ten-minute runner bound; product limits do not change.
        subprocess.run(
            command, cwd=cwd, env=env, check=True, timeout=600 if label == "offline tests" else 300
        )
    print("Public offline checks passed. Real services/models/provider calls were not tested.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--metadata-only"]:
        check_release_metadata()
    elif sys.argv[1:]:
        raise SystemExit("Usage: check_release.py [--metadata-only]")
    else:
        main()
