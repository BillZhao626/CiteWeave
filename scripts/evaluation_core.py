"""Operational Evaluation Core CLI. Every mutation uses a fresh ignored output."""

import argparse
import json
from pathlib import Path

from citeweave.evaluation.foundation.comparison_v1 import ExperimentView, compare_experiments
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.hybrid import (
    JudgeIdentity,
    JudgeProviderAdapter,
    JudgeResult,
    ReviewImport,
    ReviewPlan,
    human_agreement,
    import_human,
    paired_calibration,
    semantic_vector,
)
from citeweave.evaluation.foundation.platform_run import run_platform
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.settings import ROOT, settings


def load(path, contract):
    return contract.model_validate_json(Path(path).read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "run",
            "compare",
            "human-import",
            "judge-import",
            "calibrate",
            "human-agreement",
            "bind-reviewed-plan",
            "workspace-refresh",
            "calibration-batch",
            "judge-request",
            "gold-workspace-refresh",
            "policy-diagnostic",
            "scope-report",
        ),
    )
    parser.add_argument("--output", required=True)
    parser.add_argument("--archive", default=".runtime/evaluation/e2/session-20261010")
    parser.add_argument("--baseline")
    parser.add_argument("--candidate")
    parser.add_argument("--plan")
    parser.add_argument("--review")
    parser.add_argument("--second-review")
    parser.add_argument("--adjudication")
    parser.add_argument("--judge-identity")
    parser.add_argument("--judge-output")
    parser.add_argument("--judge-result")
    parser.add_argument("--accounting")
    parser.add_argument("--packet")
    parser.add_argument("--approval")
    parser.add_argument("--family")
    parser.add_argument("--cluster")
    parser.add_argument("--workspace")
    parser.add_argument("--input")
    parser.add_argument("--previous-score")
    parser.add_argument("--batch")
    parser.add_argument("--rubric")
    parser.add_argument("--prompt-text")
    parser.add_argument("--preparation")
    parser.add_argument("--policy")
    parser.add_argument("--agent-scenario")
    parser.add_argument("--agent-trace")
    parser.add_argument("--scope-manifest")
    parser.add_argument("--experiment")
    parser.add_argument("--receipts")
    parser.add_argument("--scores")
    args = parser.parse_args()
    required = {
        "compare": ("baseline", "candidate"),
        "human-import": ("plan", "review"),
        "judge-import": ("plan", "judge_identity", "judge_output"),
        "calibrate": ("plan", "review", "judge_result", "family", "cluster"),
        "human-agreement": ("plan", "review", "second_review"),
        "bind-reviewed-plan": ("plan", "packet", "approval"),
        "workspace-refresh": ("plan", "review", "workspace", "input", "previous_score"),
        "calibration-batch": ("batch",),
        "judge-request": ("plan", "rubric"),
        "gold-workspace-refresh": ("workspace", "packet", "approval"),
        "policy-diagnostic": ("plan", "review", "preparation", "policy"),
        "scope-report": ("preparation", "scope_manifest", "experiment", "receipts", "scores"),
    }
    if missing := [name for name in required.get(args.command, ()) if not getattr(args, name)]:
        parser.error("missing required arguments: " + ", ".join("--" + n.replace("_", "-") for n in missing))
    output = Path(args.output).resolve()
    allowed_output = output.is_relative_to((ROOT / ".runtime/evaluation/e3").resolve()) or (
        args.command == "scope-report"
        and output.is_relative_to((ROOT / ".runtime/evaluation/recovery-20261015").resolve())
    )
    if output.exists() or not allowed_output:
        raise SystemExit("fresh_ignored_e3_output_required")
    if args.command == "run":
        result = run_platform(Path(args.archive), output, settings().workspace_id)
    else:
        store = ArtifactStore(output)
        if args.command == "scope-report":
            from citeweave.evaluation.foundation.contracts import ExecutionReceipt, Experiment
            from citeweave.evaluation.foundation.corpus_alignment import scoped_reports
            from citeweave.evaluation.foundation.dataset_preparation import load_preparation
            from citeweave.evaluation.foundation.reporting import ScoredExecution

            data = load_preparation(args.preparation, purpose="review")
            result = scoped_reports(
                data,
                json.loads(Path(args.scope_manifest).read_bytes()),
                load(args.experiment, Experiment),
                tuple(
                    ExecutionReceipt.model_validate(r) for r in json.loads(Path(args.receipts).read_bytes())
                ),
                tuple(ScoredExecution.model_validate(r) for r in json.loads(Path(args.scores).read_bytes())),
            )
        elif args.command == "calibration-batch":
            from citeweave.evaluation.foundation.hybrid import CalibrationBatch, calibration_batch

            result = calibration_batch(load(args.batch, CalibrationBatch))
        elif args.command == "gold-workspace-refresh":
            from citeweave.evaluation.foundation.gold_workflow import ReviewPacket
            from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot
            from citeweave.evaluation.foundation.workspace_review import refresh_gold

            result = refresh_gold(
                load(args.workspace, WorkspaceSnapshot),
                load(args.packet, ReviewPacket),
                json.loads(Path(args.approval).read_bytes()),
                output,
            ).model_dump(mode="json")
        elif args.command == "compare":
            result = compare_experiments(
                load(args.baseline, ExperimentView), load(args.candidate, ExperimentView)
            )
        else:
            plan = load(args.plan, ReviewPlan)
            if args.command == "policy-diagnostic":
                from citeweave.evaluation.foundation.agent_evaluator import AgentScenario, AgentTrace
                from citeweave.evaluation.foundation.dataset_preparation import load_preparation
                from citeweave.evaluation.foundation.gold_policy import (
                    GoldPolicy,
                    agent_policy_scores,
                    policy_diagnostic,
                )
                from citeweave.evaluation.foundation.hybrid import StructuredGrade

                data = load_preparation(args.preparation, purpose="review")
                case = next(c for c in data.cases if c.task.id == plan.judge_input.task.id)
                policies = json.loads(Path(args.policy).read_bytes())
                policies = policies if isinstance(policies, list) else [policies]
                policy = GoldPolicy.model_validate(
                    next(p for p in policies if p["case"]["id"] == case.task.id)
                )
                if bool(args.agent_scenario) != bool(args.agent_trace):
                    raise ValueError("policy_agent_scenario_and_trace_required_together")
                trace_scores = ()
                if args.agent_trace:
                    scenario = load(args.agent_scenario, AgentScenario)
                    if scenario.id != case.task.id or scenario.version != case.version:
                        raise ValueError("policy_agent_scenario_case_binding_mismatch")
                    trace = load(args.agent_trace, AgentTrace)
                    if trace.final_output != plan.judge_input.candidate_output:
                        raise ValueError("policy_agent_final_output_binding_mismatch")
                    trace_scores = agent_policy_scores(policy, scenario, trace)
                ranges = tuple(
                    r["range_sha256"]
                    for r in plan.judge_input.authorized_excerpts
                    if r.get("origin") == "CURRENT_AUTHORIZED_SOURCE" and "range_sha256" in r
                )
                result = policy_diagnostic(
                    case,
                    policy,
                    plan,
                    load(args.review, StructuredGrade),
                    actual_ranges=ranges,
                    trace_scores=trace_scores,
                )
            elif args.command == "judge-request":
                from citeweave.evaluation.foundation.contracts import Rubric
                from citeweave.evaluation.foundation.hybrid import JUDGE_PROMPT_TEXT, blind_judge_request

                result = blind_judge_request(
                    plan,
                    load(args.rubric, Rubric),
                    Path(args.prompt_text).read_text("utf8") if args.prompt_text else JUDGE_PROMPT_TEXT,
                )
            elif args.command == "workspace-refresh":
                from citeweave.evaluation.foundation.core import EvaluationInput, ScoreRevision
                from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot
                from citeweave.evaluation.foundation.workspace_review import refresh_review

                result = refresh_review(
                    load(args.workspace, WorkspaceSnapshot),
                    load(args.input, EvaluationInput),
                    load(args.previous_score, ScoreRevision),
                    plan,
                    load(args.review, ReviewImport),
                    output,
                    judge=load(args.judge_result, JudgeResult) if args.judge_result else None,
                    family=args.family,
                    cluster=args.cluster,
                    second_review=load(args.second_review, ReviewImport) if args.second_review else None,
                    adjudication=load(args.adjudication, ReviewImport) if args.adjudication else None,
                ).model_dump(mode="json")
            elif args.command == "bind-reviewed-plan":
                from citeweave.evaluation.foundation.gold_workflow import (
                    HumanReviewer,
                    ReviewDecision,
                    ReviewPacket,
                    approve_gold,
                )

                packet = load(args.packet, ReviewPacket)
                receipt = json.loads(Path(args.approval).read_bytes())
                gold, actual = approve_gold(
                    packet,
                    tuple(ReviewDecision.model_validate(v) for v in receipt["decisions"]),
                    tuple(HumanReviewer.model_validate(v) for v in receipt["reviewers"]),
                    independent_required=receipt["independent_required"],
                    adjudication=ReviewDecision.model_validate(receipt["adjudication"])
                    if receipt["adjudication"]
                    else None,
                )
                if actual != receipt:
                    raise ValueError("actual_approval_receipt_mismatch")
                result = ReviewPlan.model_validate(
                    {
                        **plan.model_dump(mode="json"),
                        "version": str(int(plan.version) + 1),
                        "gold_status": gold.status,
                        "gold_packet": packet.model_dump(mode="json"),
                        "gold_approval": receipt,
                        "judge_input": {
                            **plan.judge_input.model_dump(mode="json"),
                            "gold": artifact_ref(gold).model_dump(mode="json"),
                        },
                    }
                ).model_dump(mode="json")
            elif args.command == "human-import":
                review = load(args.review, ReviewImport)
                assessment = import_human(plan, review)
                result = dict(
                    assessment=assessment.model_dump(mode="json"),
                    scores=[
                        s.model_dump(mode="json")
                        for s in semantic_vector(plan, assessment, human_import=review)
                    ],
                    import_identity=artifact_ref(review).model_dump(mode="json"),
                    authenticity="OWNER_CUSTODY_REQUIRED",
                )
            elif args.command == "judge-import":
                from citeweave.evaluation.foundation.contracts import ArtifactRef

                accounting = load(args.accounting, ArtifactRef) if args.accounting else None
                result = (
                    JudgeProviderAdapter(load(args.judge_identity, JudgeIdentity))
                    .grade(plan, Path(args.judge_output).read_text("utf8"), accounting=accounting)
                    .model_dump(mode="json")
                )
            elif args.command == "human-agreement":
                result = human_agreement(
                    plan,
                    load(args.review, ReviewImport),
                    load(args.second_review, ReviewImport),
                    adjudication=load(args.adjudication, ReviewImport) if args.adjudication else None,
                )
            else:
                result = paired_calibration(
                    plan,
                    load(args.review, ReviewImport),
                    load(args.judge_result, JudgeResult),
                    family=args.family,
                    cluster=args.cluster,
                    critical_categories=("context_support", "source_attribution"),
                )
        store.write("result", args.command, result)
    print(
        json.dumps(
            dict(command=args.command, status="COMPLETE", result_sha256=digest(result)), ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
