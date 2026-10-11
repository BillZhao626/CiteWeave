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
    source = output.parent / (output.name + "-source")

    def assessed_load(path):
        if path.name.startswith("ai-assessment-"):
            derivative = path.with_name(path.name.replace("ai-assessment-", "ai-assessment-v2-", 1))
            if derivative.exists():
                return load(derivative)
        return load(path)

    with patch.multiple(workspace, CASES=CASES, RUN=RUN, plan=plan, load=assessed_load):
        workspace.project(root, source)
    value = load(source / "workspace.json")
    value["id"] = "a11-context-evidence-workspace"
    for row in value["tasks"]:
        row["id"] = row["id"].replace("a1-", "a11-", 1)
        row["family"] = row["family"].replace("a1-", "a11-", 1)
    Store(output).write("workspace", value)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt", type=Path, required=True)
    p.add_argument("--output", type=Path, default=RUN / "projection-01")
    args = p.parse_args()
    project(args.attempt, args.output)
