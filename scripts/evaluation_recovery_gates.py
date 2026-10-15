"""Finite recovery gates; preserve the no-Holdout-opening boundary of this task."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.settings import ROOT


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    output = a.output.resolve()
    if (
        not output.is_relative_to((ROOT / ".runtime/evaluation/recovery-20261015").resolve())
        or output.exists()
    ):
        raise ValueError("fresh_recovery_gates_required")
    output.mkdir(parents=True)
    reserved = [
        "tests/test_evaluation_foundation_compatibility.py::test_public_holdout_is_exposed_regression_not_new_confirmation",
        "tests/test_evaluation_foundation_compatibility.py::test_allowlisted_legacy_adapters_preserve_original_bytes",
    ]
    env = {
        **os.environ,
        "DEEPSEEK_API_KEY": "",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PYTHONIOENCODING": "utf8",
    }
    checks = [
        (
            "backend_lint",
            [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts", "migrations"],
            ROOT,
        ),
        (
            "backend_format",
            [sys.executable, "-m", "ruff", "format", "--check", "src", "tests", "scripts", "migrations"],
            ROOT,
        ),
        ("backend_type", [sys.executable, "-m", "mypy"], ROOT),
        ("generated_contracts", [sys.executable, "scripts/check_contracts.py"], ROOT),
        (
            "backend_offline",
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-m",
                "not integration",
                f"--junitxml={output / 'backend.xml'}",
                *[f"--deselect={name}" for name in reserved],
            ],
            ROOT,
        ),
        ("frontend_lint", ["node", "node_modules/eslint/bin/eslint.js", "."], ROOT / "apps/web"),
        ("frontend_type", ["node", "node_modules/typescript/bin/tsc", "--noEmit"], ROOT / "apps/web"),
        ("frontend_tests", ["node", "node_modules/vitest/vitest.mjs", "run"], ROOT / "apps/web"),
        ("frontend_build", ["node", "node_modules/vite/bin/vite.js", "build"], ROOT / "apps/web"),
    ]
    results = []
    for name, command, cwd in checks:
        with (output / (name + ".log")).open("wb") as stream:
            try:
                result = subprocess.run(
                    command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300
                )
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = -1
        results.append(dict(gate=name, exit_code=code, passed=code == 0))
        print(name, "PASS" if code == 0 else "FAIL", flush=True)
    receipt = dict(
        results=results,
        provider_calls=0,
        protected_content_tests_deselected=reserved,
        reason="These two existing tests read historical Holdout labels; omitted from this preparation task's test run without editing them.",
        owned_database_tests="NOT_RUN_FILE_CONTRACT_ONLY_NO_DURABLE_SCHEMA_CHANGE",
        semantic_quality="NOT_VERIFIED",
    )
    (output / "gates.json").write_bytes(canonical(receipt))
    raise SystemExit(0 if all(r["passed"] for r in results) else 1)


if __name__ == "__main__":
    main()
