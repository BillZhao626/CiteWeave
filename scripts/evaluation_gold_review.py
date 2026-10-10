"""Import explicit Human review files and export a new immutable Gold/receipt."""

import argparse
import json
from pathlib import Path

from citeweave.evaluation.foundation.gold_workflow import (
    HumanReviewer,
    ReviewDecision,
    ReviewPacket,
    approve_gold,
)
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.settings import ROOT


def load(path):
    path = path.resolve()
    if not path.is_relative_to((ROOT / ".runtime").resolve()) or path.is_symlink():
        raise ValueError("explicit_project_runtime_review_file_required")
    return json.loads(path.read_text(encoding="utf8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("packet", "decisions", "reviewers", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--adjudication", type=Path)
    p.add_argument("--independent-required", action="store_true")
    a = p.parse_args()
    output = a.output.resolve()
    if not output.is_relative_to((ROOT / ".runtime").resolve()) or output.exists():
        raise ValueError("new_project_runtime_output_required")
    packet = ReviewPacket.model_validate(load(a.packet))
    decisions = tuple(ReviewDecision.model_validate(d) for d in load(a.decisions))
    reviewers = tuple(HumanReviewer.model_validate(r) for r in load(a.reviewers))
    adjudication = ReviewDecision.model_validate(load(a.adjudication)) if a.adjudication else None
    gold, receipt = approve_gold(
        packet, decisions, reviewers, independent_required=a.independent_required, adjudication=adjudication
    )
    store = ArtifactStore(output)
    store.write("gold", gold.id, gold)
    store.write("approval", packet.id, receipt)
    print(
        "Bound Human review declarations exported; owner attestation authenticity remains a governance boundary."
    )


if __name__ == "__main__":
    main()
