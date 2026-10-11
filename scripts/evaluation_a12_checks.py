"""Finite owned PostgreSQL tests, with generated local admin config kept out of output."""

import argparse
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

from evaluation_a12_diagnostics import RUN
from evaluation_e4bc_pilot import load_admin_config
from evaluation_e5b import Store

from citeweave.settings import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="owned-postgres")
    args = parser.parse_args()
    if args.name not in {"owned-postgres", "owned-postgres-02", "owned-postgres-final", "owned-postgres-v2"}:
        raise ValueError("a12_bounded_check_identity_required")
    load_admin_config(RUN / "environment-01/test-admin.json")
    output = RUN / (args.name + ".log")
    if output.exists():
        raise ValueError("a12_fresh_owned_checks_required")
    env = {
        **os.environ,
        "CW_RUN_INTEGRATION": "1",
        "DEEPSEEK_API_KEY": "",
        "CW_A1_FAULT_OUTPUT": str(RUN / (args.name + "-fault-receipts")),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PYTHONIOENCODING": "utf8",
    }
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "tests/test_agent_postgres.py",
        "tests/test_a1_faults_postgres.py",
        "tests/test_a12_postgres.py",
        "tests/test_a11_postgres.py",
        "tests/test_conversation_provider_migration.py",
        f"--junitxml={RUN / (args.name + '.xml')}",
    ]
    with output.open("wb") as stream:
        result = subprocess.run(
            command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300
        )
    xml = ET.parse(RUN / (args.name + ".xml")).getroot()
    suites = list(xml.iter("testsuite"))
    Store(RUN).write(
        args.name,
        dict(
            passed=result.returncode == 0,
            exit_code=result.returncode,
            tests=sum(int(s.attrib["tests"]) for s in suites),
            failures=sum(int(s.attrib["failures"]) + int(s.attrib["errors"]) for s in suites),
            skips=sum(int(s.attrib["skipped"]) for s in suites),
            provider_paid_calls=0,
        ),
    )
    print("A12_OWNED_PG", "PASS" if result.returncode == 0 else "FAIL; retained log", flush=True)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
