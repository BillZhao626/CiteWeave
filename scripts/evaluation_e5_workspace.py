"""Append E5 development diagnostics to the existing authenticated Workspace."""

import argparse
import json
from decimal import Decimal
from pathlib import Path

from evaluation_e4a import page
from evaluation_e4bc import load
from evaluation_e5_dev import RUN, E5Store

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.development_projection import (
    DevelopmentAIView,
    DevelopmentDiagnosticView,
    DevelopmentJudgeView,
    DevelopmentLabelView,
)
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.expert_projection import CampaignView
from citeweave.evaluation.foundation.hybrid import JudgeResult, ReviewPlan
from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot


def project(output):
    if output.exists():
        raise ValueError("e5_fresh_workspace_required")
    store = E5Store(output)
    snapshot = WorkspaceSnapshot.model_validate(load(RUN / "projection-after-01/workspace.json"))
    judged = load(RUN / "judge-02/summary.json")
    v3 = load(RUN / "judge-03/summary.json")
    judged = {**judged, "rows": [*judged["rows"], *v3["rows"]], "budget": v3["budget"]}
    certificate = load(RUN / "attempt-01/certificate.json")
    configuration = load(RUN / "attempt-01/configuration.json")
    config_ref = ArtifactRef(id=configuration["id"], version="1", sha256=digest(configuration))
    journal = [
        json.loads(s)
        for s in (RUN / "attempt-01/budget/campaign-journal.jsonl").read_text("utf8").splitlines()
    ]
    reservations = {r["call_id"]: r for r in journal if r["kind"] == "RESERVED"}
    judge_views = {}
    for row in judged["rows"]:
        if row["transport"] != "COMPLETED":
            continue
        tid = row["task_id"]
        directory = "judge-03" if tid.startswith("v3-") else "judge-02"
        receipt = load(RUN / (directory + "/provider-result-" + row["call_id"] + ".json"))
        form = load(RUN / (directory + "/blank-human-form-" + tid + ".json"))
        form["independent_blind"] = False
        judge_views[tid] = DevelopmentJudgeView(
            plan=ArtifactRef.model_validate(row["result"]["plan"]),
            result=JudgeResult.model_validate(row["result"]),
            transport=row["transport"],
            call_id=row["call_id"],
            raw_output=receipt["text"],
            actual_models=tuple(receipt["observed_models"]),
            input_tokens=receipt["usage"]["prompt_tokens"],
            output_tokens=receipt["usage"]["completion_tokens"],
            estimated_cny=row["cost"]["estimated_yuan"],
            reserved_cny=float(reservations[row["call_id"]]["reserved_yuan"]),
            blank_human_form_json=json.dumps(form, ensure_ascii=False),
            format_probe_json=json.dumps(
                load(RUN / (directory + "/format-probe-" + tid + ".json"))["probe"], ensure_ascii=False
            ),
            limitations=(
                "UNCALIBRATED; real Human labels0; accuracy/F1 NOT_MEASURED.",
                "v2 detects old MUST/IETF omissions but false-passes SHOULD and false-fails NIST. v3 repairs NIST/carryover diagnosis but still false-passes SHOULD and context sufficiency; no winner or calibration claim.",
            ),
        )
    rows = []
    manifest = []
    for view in snapshot.tasks:
        if not view.id.startswith("e5-"):
            rows.append(view)
            continue
        group = "before" if view.id.startswith("e5-before-") else "after"
        tid = view.task.id
        raw = load(RUN / ("attempt-01/" + group + "/execution-" + tid + ".json"))
        roots = ["Opt-in relevance-v2 preserves the frozen exact-quote/source/state guards."]
        roots += [raw["error_code"]] if raw.get("error_code") else []
        notes = [
            "Development only. Actual immutable context and Citation identities are retained; no Human certification."
        ]
        ai = None
        form_json = None
        judge_key = (
            "v3-before-should"
            if group == "before" and tid.endswith("followup")
            else "after-must"
            if group == "after" and tid == "e2-normative-must"
            else None
        )
        if view.answer_review:
            plan = ReviewPlan.model_validate(
                load(RUN / ("projection-" + group + "-01/review-plan-final-" + tid + ".json"))
            )
            form = load(RUN / ("projection-" + group + "-01/human-form-final-" + tid + ".json"))
            form["independent_blind"] = False
            form_json = json.dumps(form, ensure_ascii=False)
            store.write("owner-form-" + group + "-" + tid, form)
            labels = []
            for metric in ("claim_correctness", "context_support", "cited_span_support"):
                for claim in plan.judge_input.planned_claims:
                    verdict, rationale = (
                        "PASS",
                        "Source-checked development observation: exact saved context/cited excerpts jointly contain this claim; this is not an independent Human label.",
                    )
                    if tid.endswith("absence"):
                        verdict, rationale = (
                            "UNCERTAIN",
                            "Scoped refusal has no positive factual claim. Formal Human answerability is absent; do not infer document-wide absence from Pack.",
                        )
                    elif tid.endswith("followup"):
                        verdict = "PASS" if metric == "claim_correctness" and claim == "c01" else "FAIL"
                        rationale = "Positive SHOULD lacks the complete middle condition in actual line Pack. Second sentence imports SHOULD NOT's before-implementing condition. Literal citation validity cannot establish positive-rule support."
                    elif tid == "e2-source-ownership" and claim in {"c01", "c03", "c04"}:
                        verdict, rationale = (
                            "UNCERTAIN",
                            "IETF is volunteered parenthetically without actual supporting context; blanket GPU absence exceeds a finite Pack. Partial scoped refusal does not fill the missing institution.",
                        )
                    elif tid == "e2-version-invalidation-boundary" and claim in {"c04", "c05", "c06"}:
                        verdict, rationale = (
                            "UNCERTAIN",
                            "Scoped missing RFC2616 section is acknowledged; abstention sentence is not a new positive fact. The actual Pack lacks the complete old normative condition.",
                        )
                    labels.append(
                        DevelopmentLabelView(
                            metric=metric, item_id=claim, verdict=verdict, rationale=rationale
                        )
                    )
            for aspect in plan.judge_input.planned_aspects:
                fail = (
                    tid.endswith("followup")
                    and aspect == "implications"
                    or tid == "e2-source-ownership"
                    and aspect == "ietf"
                    or tid == "e2-version-invalidation-boundary"
                    and aspect == "old"
                )
                labels.append(
                    DevelopmentLabelView(
                        metric="aspect_completeness",
                        item_id=aspect,
                        verdict="FAIL" if fail else "PASS",
                        rationale=(
                            "The necessary aspect is missing or mixes an opposite rule; complete source-only availability cannot repair actual output."
                            if fail
                            else "The saved actual output explicitly states the necessary aspect; AI development observation awaiting Owner review."
                        ),
                    )
                )
            ai = DevelopmentAIView(
                plan=artifact_ref(plan),
                labels=tuple(labels),
                limitations=(
                    "AI sentence-based Claim proposal; some units contain multiple facts. No formal statistical denominator.",
                    "Owner nonblind development forms are blank; Human0 and formal semantic scores remain MISSING.",
                ),
            )
            manifest.append(
                dict(
                    id=view.id,
                    plan_sha256=digest(plan),
                    owner_form="owner-form-" + group + "-" + tid + ".json",
                )
            )
        if tid.endswith("followup"):
            roots.append(
                "Before accepted without history relevance; after inherited RFC2119 but proposed a changed task under continue, rejected by topic_relation_conflict. No controlled semantic answer pair."
            )
        if tid == "e2-version-invalidation-boundary":
            roots.append(
                "RFC2616 normative host paragraph remains absent; current answer distinguishes RFC9111 origin from historical host note and scopes refusal."
            )
        result = (raw.get("readback", {}).get("accepted") or {}).get("result", {})
        diagnostic = DevelopmentDiagnosticView(
            source_commit=certificate["binding"]["release_commit"],
            configuration=config_ref,
            result_kind=result.get("kind"),
            scoped_abstention=result.get("kind") == "evidence_insufficient",
            context_budget=tuple(raw.get("context_budget", ())),
            root_causes=tuple(roots),
            repair_candidate="E5 relevance-v2 / terminal-optional-v2 / physical-paragraph-v1; defaults unchanged",
            ai_review=ai,
            judge=judge_views.get(judge_key),
            blank_human_form_json=form_json,
            notes=tuple(notes),
        )
        rows.append(view.model_copy(update={"development": diagnostic}))
    rag_cost = sum(Decimal(str(c.estimated_cny)) for c in snapshot.campaigns if c.id.startswith("e5-"))
    judge_cost = sum(Decimal(str(v.estimated_cny)) for v in judge_views.values())
    parent = CampaignView(
        id="e5-dev-20261011-parent",
        manifest=ArtifactRef(
            id="e5-dev-20261011", version="1", sha256=digest(load(RUN / "preregistration.json"))
        ),
        status="DEVELOPMENT_EXECUTION_COMPLETE_QUALITY_PARTIAL",
        planned=12,
        accepted=10,
        unknown=1,
        failed=1,
        not_run=0,
        scoped_abstention=2,
        judge_calls=6,
        provider_calls=28,
        estimated_cny=float(rag_cost + judge_cost),
        reserved_cny=float(judged["budget"]["reserved_yuan"]),
        ceiling_cny=5,
        budget_scope="Parent before3+after9; envelopes not additive. 28 reserved attempts: 27 COMPLETED +1 KNOWN_NOT_SENT. Judge v2 6planned/4called/2NOT_RUN; distinct v3 2planned/2called. Shared Judge6-call/RAG12-turn limits exhausted; no retries.",
        blocks=(
            "SHOULD: topic_relation_conflict",
            "Organization: llm_connection_failed (KNOWN_NOT_SENT)",
            "Human0; science PENDING",
        ),
    )
    final = snapshot.model_copy(
        update={
            "id": "e5-dev-workspace",
            "version": "1",
            "tasks": tuple(rows),
            "campaigns": (*snapshot.campaigns, parent),
            "calibration": snapshot.calibration.model_copy(
                update={
                    "judge_calls": (snapshot.calibration.judge_calls or 0) + 6,
                    "judge_results": (
                        *snapshot.calibration.judge_results,
                        *(artifact_ref(v.result) for v in judge_views.values()),
                    ),
                    "judge_diagnostics": tuple(judge_views.values()),
                }
            ),
        }
    )
    final = WorkspaceSnapshot.model_validate(final.model_dump(mode="json"))
    store.write("workspace", final)
    store.write(
        "development-review-manifest",
        dict(entries=manifest, human_labels=0, review_mode="OWNER_NONBLIND_DEVELOPMENT"),
    )
    store.write(
        "report",
        dict(parent=parent.model_dump(mode="json"), judge_denominator=judged["rows"], rows=len(final.tasks)),
    )
    body = "<p>12回合：10Accepted /1UNKNOWN /1FAILED。Human0；Judge v2 4/6、独立v3 2/2（合计6次），UNCALIBRATED。请填写真实Owner身份和逐Claim/必要方面标签；保持independent_blind=false。</p>"
    body += "<p><a href='../reference-review-02/owner-review.html'>上一轮七个Accepted审核</a> · <a href='../judge-02/summary.json'>新Judge全部6个计划状态</a> · <a href='workspace.json'>117行Workspace投影</a></p>"
    for e in manifest:
        group = "before" if e["id"].startswith("e5-before-") else "after"
        tid = e["id"].removeprefix("e5-" + group + "-")
        body += f"<article><h2>{e['id']}</h2><a href='../projection-{group}-01/answer-review-final-{tid}.html'>实际答案 / Context / Claim / Aspect</a> · <a download href='{e['owner_form']}'>Owner开发空表</a></article>"
    (output / "owner-review.html").write_text(page("E5 Development review", body), encoding="utf8")
    print(json.dumps(dict(rows=len(final.tasks), parent=parent.model_dump(mode="json"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    project(parser.parse_args().output)
