"""Reuse A1 workspace projection with distinct A1.1 identities and original Core."""

import argparse
from pathlib import Path
from unittest.mock import patch

import evaluation_a1_workspace as workspace
from evaluation_a11 import CASES, plan
from evaluation_a11_diagnostics import RUN
from evaluation_e4bc import load
from evaluation_e5b import Store


def project(root, output):
    with patch.multiple(workspace, CASES=CASES, RUN=RUN, plan=plan):
        workspace.project(root, output)
    value = load(output / "workspace.json")
    value["id"] = "a11-context-evidence-workspace"
    Store(output).write("workspace", value)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--output", type=Path, default=RUN / "projection-01")
    args = p.parse_args()
    project(args.attempt, args.output)
