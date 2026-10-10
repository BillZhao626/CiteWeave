"""Additive final view over immutable actual receipts; no HTTP/DB/provider."""

import argparse
import hashlib
import json
from pathlib import Path

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.development_projection import (
    DevelopmentAIView,
    DevelopmentDiagnosticView,
    DevelopmentJudgeView,
)
from citeweave.evaluation.foundation.hybrid import JudgeResult, ReviewPlan
from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e3/recovery-20261010"


def load(path):
    return json.loads(Path(path).read_bytes())


def ref(value):
    return ArtifactRef(id=value.id, version=value.version, sha256=digest(value))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--ai", type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir()
    snapshot = WorkspaceSnapshot.model_validate(load(args.snapshot))
    ai = load(args.ai)
    summary = load(RUN / "judge-01/summary.json")
    accounting = load(RUN / "combined-accounting.json")
    failures = load(RUN / "failure-diagnostics.json")
    judges = {}
    for item in summary["rows"]:
        tid, cid = item["task_id"], item["call_id"]
        result = JudgeResult.model_validate(item["result"])
        plan = ReviewPlan.model_validate(load(RUN / f"judge-01/review-plan-{tid}.json"))
        receipt = load(RUN / f"judge-01/provider-result-{cid}.json")
        journal = load(RUN / "combined-accounting.json")
        reservation = next(r for r in journal["reservations"] if r["call_id"] == cid)
        if ref(plan) != result.plan or receipt["plan"] != result.plan.model_dump(mode="json"):
            raise ValueError("development_actual_judge_plan_mismatch")
        usage = receipt["usage"] or {}
        judges[tid] = DevelopmentJudgeView(
            plan=ref(plan),
            result=result,
            transport=receipt["status"],
            call_id=cid,
            raw_output=receipt["text"],
            actual_models=tuple(receipt["observed_models"]),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            estimated_cny=(receipt["cost"] or {}).get("estimated_yuan"),
            reserved_cny=float(reservation["reserved_yuan"]),
            blank_human_form_json=(RUN / f"judge-01/blank-human-form-{tid}.json").read_text("utf8"),
            limitations=(
                "UNCALIBRATED; Human labels0; no measured agreement/accuracy/F1.",
                "Same provider/model family as generation; correlated errors and answer-selected sampling.",
                "AI-proposed units may contain compound assertions; not independent answer samples.",
            ),
        )
    regressions = (
        ArtifactRef(
            id="development-recovery-regression-plan",
            version="1",
            sha256=hashlib.sha256((RUN / "regression-plan.json").read_bytes()).hexdigest(),
        ),
    )
    tasks = []
    for task in snapshot.tasks:
        prefix = "continuation-" if task.id.startswith("continuation-") else "recovery-"
        if not task.id.startswith(prefix):
            tasks.append(task)
            continue
        tid = task.id.removeprefix(prefix)
        pilot = RUN / ("continuation-01" if prefix == "continuation-" else "pilot-06")
        projection = RUN / ("projection-continuation-01" if prefix == "continuation-" else "projection-03")
        row = load(pilot / f"execution-{tid}.json")
        failure = failures.get(tid) if prefix == "recovery-" else None
        result = (row.get("readback", {}).get("accepted") or {}).get("result") or {}
        config = load(pilot / "configuration.json")
        review = None
        blank = None
        if task.answer_review:
            plan = ReviewPlan.model_validate(load(projection / f"review-plan-final-{tid}.json"))
            if ref(plan) != task.answer_review.plan:
                raise ValueError("development_actual_answer_review_mismatch")
            review = DevelopmentAIView.model_validate(ai[task.id])
            if review.plan != ref(plan):
                raise ValueError("development_ai_plan_mismatch")
            if any(label.item_id not in plan.units.get(label.metric, ()) for label in review.labels):
                raise ValueError("development_ai_units_mismatch")
            blank = (projection / f"human-form-final-{tid}.json").read_text("utf8")
        diagnostic = DevelopmentDiagnosticView(
            source_commit=load(pilot / "certificate.json")["binding"]["release_commit"],
            configuration=ArtifactRef(id=config["id"], version=config["version"], sha256=digest(config)),
            result_kind=result.get("kind") or ("answer" if "answer" in result else None),
            scoped_abstention=result.get("kind") == "evidence_insufficient",
            context_budget=tuple(row.get("context_budget", ())),
            root_causes=(
                "RRF top20 hides a required continuation from BGE; pool60 alone leaves it below four seeds.",
                "FALLBACK_PAGE expansion was seed-only; opt-in bounded next-line candidate tested separately.",
                "Audit DTO citation geometry was charged as generation input although absent from provider wire.",
                *((failure or {}).get("root_causes", ())),
            ),
            repair_candidate="WIRE_BUDGET+POOL60+BOUNDED_LINE"
            if prefix == "continuation-"
            else "WIRE_BUDGET+POOL60",
            regressions=(
                *regressions,
                *((ArtifactRef.model_validate(failure["regression_ref"]),) if failure else ()),
            ),
            ai_review=review,
            judge=judges.get(tid) if prefix == "recovery-" else None,
            blank_human_form_json=blank,
            notes=(
                "Formal rule and semantic ScoreRevision remain independent; AI/Judge do not overwrite Human scores.",
                "Combined parent/child generation reservation envelope16CNY, Judge4CNY; shared total20CNY.",
                "Setup failures retained separately; each actual task appears in its full execution denominator.",
                "The finalizer's 9223372036854775807-byte assembly observation is durable reconstruction; actual Provider send ceiling remains65536.",
                "Actual execution error: " + (row.get("error_code") or row.get("reason") or "NONE"),
            ),
        )
        changes = {"evidence_level": "REAL_DEVELOPMENT", "development": diagnostic}
        if diagnostic.judge and task.answer_review:
            changes["answer_review"] = task.answer_review.model_copy(update={"judge_labels": "UNCALIBRATED"})
        tasks.append(task.model_copy(update=changes))
    campaigns = []
    for campaign in snapshot.campaigns:
        if campaign.id == "development-recovery-20261010":
            judge_estimate = sum(
                float((i.get("cost") or {}).get("estimated_yuan", 0)) for i in summary["rows"]
            )
            campaign = campaign.model_copy(
                update={
                    "judge_calls": summary["actual_calls"],
                    "provider_calls": campaign.provider_calls + summary["actual_calls"],
                    "reserved_cny": float(accounting["budgets"]["pilot-06"]["reserved_yuan"]),
                    "estimated_cny": (campaign.estimated_cny or 0) + judge_estimate,
                }
            )
        campaigns.append(campaign)
    final = snapshot.model_copy(
        update={
            "id": "development-recovery-final-workspace",
            "version": "2",
            "tasks": tuple(tasks),
            "campaigns": tuple(campaigns),
            "calibration": snapshot.calibration.model_copy(
                update={
                    "judge_calls": summary["actual_calls"],
                    "judge_results": tuple(
                        ref(JudgeResult.model_validate(i["result"])) for i in summary["rows"]
                    ),
                    "status": "NOT_MEASURED",
                    "precision": None,
                    "recall": None,
                    "f1": None,
                    "critical_miss_rate": None,
                    "human_agreement": None,
                }
            ),
        }
    )
    final = WorkspaceSnapshot.model_validate(final.model_dump(mode="json"))
    (args.output / "workspace.json").write_text(final.model_dump_json(), encoding="utf8")
    print(
        json.dumps(
            {
                "rows": len(final.tasks),
                "bytes": (args.output / "workspace.json").stat().st_size,
                "actual_judge_calls": summary["actual_calls"],
                "human_labels": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
