"""Bound reference-answer development forms and deterministic old Judge probes."""

import argparse
import json
from html import escape
from pathlib import Path

from evaluation_e4a import answer_form
from evaluation_e4bc import load
from evaluation_e5_dev import RUN, E5Store

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.development_format import json_format_probe
from citeweave.evaluation.foundation.hybrid import JudgeProviderAdapter, JudgeResult, ReviewPlan
from citeweave.settings import ROOT

HISTORY = ROOT / ".runtime/evaluation/e3/recovery-20261010"


def reference_review(output):
    if output.exists():
        raise ValueError("e5_fresh_review_output_required")
    store = E5Store(output)
    entries = []
    for directory in (HISTORY / "projection-03", HISTORY / "projection-continuation-01"):
        for path in sorted(directory.glob("review-plan-final-*.json")):
            plan = ReviewPlan.model_validate(load(path))
            if plan.execution_status != "ACCEPTED":
                continue
            name = directory.name + "-" + path.name.removeprefix("review-plan-final-").removesuffix(".json")
            store.write("plan-" + name, plan)
            form = answer_form(plan)
            form["independent_blind"] = False
            store.write("owner-form-" + name, form)
            html = directory / ("answer-review-final-" + path.name.removeprefix("review-plan-final-"))
            html = html.with_suffix(".html")
            entries.append(
                dict(
                    id=name,
                    plan_sha256=digest(plan),
                    claim_ids=list(plan.judge_input.planned_claims),
                    necessary_aspects=list(plan.judge_input.planned_aspects),
                    original_html=str(html.relative_to(ROOT)),
                    form="owner-form-" + name + ".json",
                )
            )
    store.write(
        "manifest",
        dict(
            entries=entries,
            human_labels=0,
            review_mode="OWNER_NONBLIND_DEVELOPMENT",
            certification="PENDING",
            original_artifacts_rewritten=False,
        ),
    )
    rows = "".join(
        "<li><a href='"
        + escape(Path(e["original_html"]).resolve().as_uri())
        + "'>"
        + escape(e["id"])
        + " — 原始答案、逐Claim、必要方面、实际Context及引用</a> · <a download href='"
        + e["form"]
        + "'>Owner开发标签空表</a></li>"
        for e in entries
    )
    (output / "owner-review.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>E5 historical answer development review</title><h1>七个已保存Accepted答案：Owner非盲开发审核</h1><p>请填写下载的JSON表：真实reviewer身份、时间、每个metric/item_id的标签与证据理由。independent_blind保持false。空表与每份准确ReviewPlan绑定；这不是双人独立认证。当前实际Human标签为0。</p><ol>"
        + rows
        + "</ol>",
        encoding="utf8",
    )
    print(json.dumps(dict(review_plans=len(entries), human_labels=0)))


def judge_probes(output):
    if output.exists():
        raise ValueError("e5_fresh_probe_output_required")
    store = E5Store(output)
    summary = load(HISTORY / "judge-01/summary.json")
    rows = []
    for row in summary["rows"]:
        tid = row["task_id"]
        original = JudgeResult.model_validate(row["result"])
        plan = ReviewPlan.model_validate(load(HISTORY / ("judge-01/review-plan-" + tid + ".json")))
        receipt = load(HISTORY / ("judge-01/provider-result-" + row["call_id"] + ".json"))
        if digest(receipt["text"]) != original.raw_sha256:
            raise ValueError("e5_original_judge_hash_conflict")
        probe = json_format_probe(receipt["text"])
        identity = original.judge.model_copy(
            update={"id": original.judge.id + "-format-probe", "version": "1-format-probe"}
        )
        derived = JudgeProviderAdapter(identity).grade(
            plan, probe["normalized"], accounting=original.accounting
        )
        store.write(
            "probe-" + tid,
            dict(
                probe=probe,
                original_result=original.model_dump(mode="json"),
                derived_result=derived.model_dump(mode="json"),
                semantic_correction_performed=False,
                historical_status=original.status,
                diagnosis="Format validity alone does not repair omitted MUST predicate or false IETF aspect PASS.",
            ),
        )
        rows.append(
            dict(
                task_id=tid,
                original_status=original.status,
                probe_status=derived.status,
                transformation=probe["transformation"],
            )
        )
    store.write("summary", dict(rows=rows, provider_calls=0, calibration="UNCALIBRATED", human_labels=0))
    print(json.dumps(rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("review", "probes"))
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.mode == "review":
        reference_review(args.output or RUN / "reference-review-01")
    else:
        judge_probes(args.output or RUN / "format-probes-01")
