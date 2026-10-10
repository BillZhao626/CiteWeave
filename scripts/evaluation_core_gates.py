"""Finite provider-free gates, recorded independently from semantic certification."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.settings import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if output.exists() or not output.is_relative_to((ROOT / ".runtime/evaluation/e3").resolve()):
        raise ValueError("fresh_e3_gates_output_required")
    output.mkdir(parents=True)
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
    (output / "gates.json").write_bytes(
        canonical(dict(results=results, provider_calls=0, scientific_certification="NOT_MEASURED"))
    )
    raise SystemExit(0 if all(r["passed"] for r in results) else 1)


if __name__ == "__main__":
    main()
