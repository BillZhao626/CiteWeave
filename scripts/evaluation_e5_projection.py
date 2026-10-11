import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "scripts"))
import evaluation_development_projection as dp

from citeweave.evaluation.foundation.contracts import Rubric as CoreRubric
from citeweave.evaluation.foundation.expert_projection import CampaignView

run = Path(".runtime/evaluation/e5/dev-20261011").resolve()


def shared_rubric(**kwargs):
    return CoreRubric(**{**kwargs, "id": "evaluation-e5-development-rubric", "version": "1-e5-development"})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--attempt", default="attempt-01")
    p.add_argument("--group", choices=["before", "after"], required=True)
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    dp.PILOT = run / args.attempt / args.group
    dp.BASE_SNAPSHOT = args.snapshot
    dp.PREFIX = "e5-" + args.group + "-"
    dp.ATOMIC = None
    dp.Rubric = shared_rubric
    dp.CampaignView = lambda **kwargs: CampaignView(
        **{
            **kwargs,
            "ceiling_cny": 5,
            "budget_scope": "E5 shared RAG3 + exploratory Judge2 = combined5CNY; group envelopes are not additive.",
        }
    )
    dp.existing.SCORER = "e5-development-diagnostic-v1"
    actual_load = dp.load

    def load_group(path):
        data = actual_load(path)
        if Path(path) == dp.PILOT / "pilot-summary.json":
            calls = {
                c["call_id"]
                for f in dp.PILOT.glob("execution-*.json")
                for c in actual_load(f).get("provider", [])
            }
            rows = [
                json.loads(line)
                for line in (run / args.attempt / "budget/campaign-journal.jsonl")
                .read_text(encoding="utf8")
                .splitlines()
            ]
            reserved = sum(
                (
                    Decimal(r["reserved_yuan"])
                    for r in rows
                    if r["kind"] == "RESERVED" and r["call_id"] in calls
                ),
                Decimal(0),
            )
            data = {**data, "budget": {**data["budget"], "reserved_yuan": str(reserved)}}
        return data

    dp.load = load_group
    dp.project(args.output)
    print(json.dumps({"group": args.group, "projection": str(args.output)}))


if __name__ == "__main__":
    main()
