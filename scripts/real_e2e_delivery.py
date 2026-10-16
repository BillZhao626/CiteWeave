"""Private same-receipt E2E review export; never dispatches or supplies scores."""

import argparse
import csv
import hashlib
import html
import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from real_e2e_environment import RUN, load
from real_retrieval_baseline import DATA

from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.dataset_preparation import load_preparation
from citeweave.evaluation.foundation.dataset_review import excerpts, fence
from citeweave.evaluation.support import support_coverage
from citeweave.settings import ROOT


def percentiles(values):
    return (
        dict(
            n=len(values),
            p50=float(np.percentile(values, 50)),
            p95=float(np.percentile(values, 95)),
            min=min(values),
            max=max(values),
        )
        if values
        else dict(n=0, p50=None, p95=None)
    )


def coverage(row, mapping):
    case = mapping["cases"][row["case_id"]]
    if (row.get("reason") or "").startswith("actual_prefix_not_accepted:"):
        return dict(status="NOT_MEASURED_TARGET_NOT_DISPATCHED_PREFIX_IS_NOT_TARGET_CONTEXT")
    turns = row.get("turns", [])
    trace = turns[-1].get("component_traces", []) if turns else []
    if not trace:
        return dict(status="NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE")

    def measure(eids):
        result = support_coverage(
            [mapping["spans"][eid] for eid in eids],
            case["groups"],
            case["aspects"],
            row["input"]["model_input"]["scope_source_ids"],
        )
        result.update(
            satisfied_aspects=[
                a["aspect_id"] for a in case["aspects"] if set(a["required_groups"]) <= set(result["groups"])
            ],
            missing_aspects=[
                a["aspect_id"]
                for a in case["aspects"]
                if not set(a["required_groups"]) <= set(result["groups"])
            ],
        )
        return result

    stages = trace[-1]["stages"]
    stage = next(s for s in stages if s["stage"] == "pack")
    result = measure(stage["evidence_ids"])
    stage_results = {s["stage"]: measure(s["evidence_ids"]) for s in stages}
    initial = list(
        dict.fromkeys(eid for s in stages if s["stage"] in {"dense", "bm25"} for eid in s["evidence_ids"])
    )
    stage_results["initial_union"] = measure(initial)
    return dict(
        status="EXACT_RANGE_COVERAGE_PROVISIONAL_NOT_SEMANTIC_SUPPORT",
        **result,
        actual_evidence_ids=stage["evidence_ids"],
        stages=stage_results,
        required_group_count=len(case["groups"]),
        required_aspect_count=len(case["aspects"]),
        final_generation_dispatched=any(
            p["purpose"] == "generation" and p["dispatch_committed"] for p in turns[-1]["provider"]
        ),
    )


def grade_summary(result):
    if not result or result.get("result", {}).get("status") != "SCORED":
        return dict(status=result.get("status", "NOT_RUN") if result else "NOT_RUN", task_success=None)
    assessment = result["result"]["assessment"]
    dimensions = {
        k: dict(Counter(x["verdict"] for x in v["labels"])) for k, v in assessment["metrics"].items()
    }
    all_labels = [x["verdict"] for v in assessment["metrics"].values() for x in v["labels"]]
    success = "PASS" if all(x == "PASS" for x in all_labels) else "FAIL" if "FAIL" in all_labels else "UNSURE"
    return dict(status="UNCALIBRATED_JUDGE_DIAGNOSTIC", task_success=success, dimensions=dimensions)


def collect():
    root = RUN / "execution-01"
    manifest = load(root / "manifest.json")
    actual = {(r["arm"], r["case_id"]): r for r in load(root / "task-matrix.json")}
    judges = (
        {(r["arm"], r["case_id"]): r for r in load(root / "judge-summary.json")}
        if (root / "judge-summary.json").exists()
        else {}
    )
    original_judges = dict(judges)
    recovery = RUN / "judge-geometry-02"
    if (recovery / "judge-summary.json").exists():
        judges.update({(r["arm"], r["case_id"]): r for r in load(recovery / "judge-summary.json")})
    data = load_preparation(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json")
    cases = {c.task.id: c for c in data.cases}
    materials = {(m.source.id, m.parser_revision, m.canonical_sha256): m for m in data.materials}
    projection = load(root / "mqtt-scoring-projection.json")
    projected = projection["mapping"]
    strict = (
        load(RUN / "run-01/gold-mapping-recovered.json")
        if (RUN / "run-01/gold-mapping-recovered.json").exists()
        else load(RUN / "run-01/gold-mapping.json")
    )
    ai = load(RUN / "ai-review.json") if (RUN / "ai-review.json").exists() else {}
    source_ids = {s["raw_sha256"]: s["source_id"] for s in load(RUN / "sources.json")}
    records = []
    frozen_cases = dict(cases)
    previous = {}
    owner_decisions = {}
    if manifest.get("recovery_candidate"):
        prior_root = ROOT / ".runtime/evaluation/real-e2e-20261016/execution-01"
        previous = {r["case_id"]: r for r in load(prior_root / "task-matrix.json") if r["arm"] == "pool20"}
        decisions_root = RUN / "owner-decisions-v2"
        if not decisions_root.exists():
            decisions_root = RUN / "owner-decisions"
        owner_decisions = {
            r["original_case"]["task"]["id"]: r for r in load(decisions_root / "decisions.json")["receipts"]
        }
        updated = load_preparation(decisions_root / "candidate-dataset.json")
        for candidate in updated.cases:
            if candidate.task.id in cases and cases[candidate.task.id].task == candidate.task:
                cases[candidate.task.id] = candidate
    for planned in manifest["planned"]:
        key = planned["arm"], planned["case_id"]
        row = actual.get(
            key,
            dict(
                case_id=key[1],
                arm=key[0],
                input=planned,
                status="NOT_RUN",
                actual_answer=None,
                reason="local_execution_interruption",
            ),
        )
        case = cases[key[1]]
        rejected = None
        if not row.get("accepted"):
            if row.get("view"):
                finals = [
                    e["raw_message"].get("content")
                    for e in row["view"]["trace"]
                    if e["kind"] == "model_decision" and not e["raw_message"].get("tool_calls")
                ]
                rejected = finals[-1] if finals else None
            else:
                finals = [
                    p["text"]
                    for t in row.get("turns", [])
                    for p in t["provider"]
                    if p["purpose"] == "generation"
                ]
                rejected = finals[-1] if finals else None
        record = dict(
            actual=row,
            planned=planned,
            required_aspects=[a.model_dump(mode="json") for a in case.aspects],
            answerability=case.answerability,
            refusal_boundary=case.refusal_boundary,
            gold=case.gold.model_dump(mode="json"),
            gold_groups=[g.model_dump(mode="json") for g in case.groups],
            reference_evidence=excerpts(case, materials),
            judge=judges.get(key),
            judge_attempts=[r for r in (original_judges.get(key), judges.get(key)) if r is not None]
            if judges.get(key) != original_judges.get(key)
            else [original_judges[key]]
            if key in original_judges
            else [],
            provisional_judge_summary=grade_summary(judges.get(key)),
            ai_review=ai.get(key[0] + ":" + key[1]),
            human=None,
            human_status="HUMAN_PENDING",
            actual_rejected_raw_final=rejected,
            actual_citation_reading=[
                dict(
                    label=c["label"],
                    evidence_id=c["evidence_id"],
                    version=c["document_version_id"],
                    quote=c["span"]["quote"],
                    block=c["span"]["block_id"],
                    offsets=[c["span"]["start_offset"], c["span"]["end_offset"]],
                    pages=sorted({b["page_index"] + 1 for b in c["span"]["boxes"]}),
                    source_id=source_ids[c["span"]["source_sha256"]],
                    semantic_support="HUMAN_PENDING",
                )
                for c in (
                    row.get("actual_answer", {}).get("answer", {}).get("citations", [])
                    if isinstance(row.get("actual_answer"), dict)
                    else row.get("citations", [])
                )
            ],
            strict_pack_coverage=coverage(row, strict),
            derivative_pack_coverage=coverage(row, projected),
        )
        if manifest.get("recovery_candidate"):
            record.update(
                previous_execution=previous[key[1]],
                frozen_gold=frozen_cases[key[1]].gold.model_dump(mode="json"),
                owner_decision=owner_decisions.get(key[1]),
                comparison_status="EXPOSED_DEVELOPMENT_PROVISIONAL / SAME_FROZEN_QUESTION_AND_SOURCE_BYTES / NEW_PRODUCT_UUIDS",
            )
        records.append(record)
    budget = load((recovery if (recovery / "budget-final.json").exists() else root) / "budget-final.json")
    return dict(
        revision="real-e2e-human-answer-review-v1",
        manifest=manifest,
        budget=budget,
        records=records,
        human_labels=0,
        independent_test=0,
        calibration="AGREEMENT_NOT_MEASURED",
        quality_status="PROVISIONAL_DEVELOPMENT_ONLY",
        strict_vs_margin_projection=True,
        scoring_projection={k: v for k, v in projection.items() if k != "mapping"},
        judge_projection="Original v1 plus explicit geometry-elided v2 for previously NOT_SENT blocked inputs; original attempts unchanged; full quotes/source/version/offsets preserved and geometry expansion equality verified.",
    )


def export(out):
    if out.exists() or not out.resolve().is_relative_to(RUN.resolve()):
        raise ValueError("fresh_owned_review_required")
    packet = collect()
    out.mkdir(parents=True)
    raw_dir = out / "receipts"
    raw_dir.mkdir()
    # Exact request/response bodies and traces; only the explicit execution allowlist.
    execution = RUN / "execution-01"
    for pattern in (
        "request-*.json",
        "provider-result-*.json",
        "response-wire-*.json",
        "response-wire-*.bin",
        "agent-view.json",
        "logical-result.json",
        "admission-*.json",
        "case-admission.json",
        "interpretation-reuse.json",
        "owner-form-*.json",
        "plan-*.json",
        "judge-result-*.json",
        "blind-*.json",
        "projection-*.json",
    ):
        for path in execution.rglob(pattern):
            target = raw_dir / path.relative_to(execution)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        recovery = RUN / "judge-geometry-02"
        if recovery.exists():
            for path in recovery.rglob(pattern):
                target = raw_dir / recovery.name / path.relative_to(recovery)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
    for name in ("manifest.json", "budget-final.json", "judge-summary.json"):
        recovery = RUN / "judge-geometry-02"
        if (recovery / name).exists():
            target = raw_dir / recovery.name / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(recovery / name, target)
    files = [
        RUN / "quality-protocol.json",
        RUN / "price-verification.json",
        RUN / "authorization-receipt.json",
        RUN / "ai-review.json",
        RUN / "agent-span-internal-diagnostic.json",
        RUN / "receipt-verification.json",
        RUN / "latency-cost-summary.json",
        RUN / "retrieval-answer-attribution.json",
        RUN / "controlled-pair-summary.json",
        execution / "manifest.json",
        execution / "grant.json",
        execution / "budget-final.json",
        execution / "task-matrix.json",
        execution / "run-summary.json",
    ]
    for p in files:
        if p.exists():
            shutil.copyfile(p, raw_dir / p.name)
    if packet["manifest"].get("recovery_candidate"):
        old = ROOT / ".runtime/evaluation/real-e2e-20261016/review-02/receipts"
        # Historical review receipts are an already authorized publication
        # allowlist. Credentials/configuration were never included there.
        shutil.copytree(old, raw_dir / "historical-pilot")
        shutil.copytree(RUN / "owner-decisions", raw_dir / "owner-decisions")
        if (RUN / "owner-decisions-v2").exists():
            shutil.copytree(RUN / "owner-decisions-v2", raw_dir / "owner-decisions-v2")
    sources = out / "sources"
    sources.mkdir()
    for row in load(RUN / "sources.json"):
        shutil.copyfile(ROOT / row["raw_path"], sources / (row["source_id"] + ".pdf"))
    (sources / "NOTICE.md").write_text(
        "Private local Owner review only. These fixed official IETF/OASIS PDFs retain their original notices and rights. Inclusion is not a grant of public redistribution. No remote publication is authorized.\n",
        "utf8",
    )
    (out / "HUMAN_REVIEW_README.md").write_text(
        "# Actual answer review\n\n1. Open review.html; failures appear first. Read the original question, actual accepted or rejected output, and all necessary aspects.\n2. Open the fixed source PDF and exact citation quote/page. Reference Gold is a separate proposed target, never a substitute for actual model context. Inspect full record for the actual sent messages/Pack/tools.\n3. Review correctness, all necessary aspects, normative strength/roles, cited semantic support, refusal boundaries and Agent final completion. Record PASS/PARTIAL/FAIL/UNSURE with reasons.\n4. human-decisions.csv contains all 41 frozen positions and execution hashes. Enter actual reviewer identity/time only if supplied by that person; blank fields are not labels. This task-level table is not itself a Core assessment.\n5. receipts/**/owner-form-*.json are the existing Core per-unit/per-dimension blank forms for prepared actual outputs; fill those forms, preserve output/evidence/segmentation/rubric bindings, and use the existing import_human workflow. Tasks without an accepted output remain execution failures/missing assessments.\n6. Actual Human labels can then be paired with matching Judge assessments using existing paired_calibration/calibration_statistics. Human0 currently; no formal quality or agreement percentage is available.\n",
        "utf8",
    )
    (out / "review.json").write_bytes(canonical(packet))
    text = [
        "# CiteWeave real E2E answer review\n",
        "PROVISIONAL / HUMAN_PENDING. Exact actual outputs below; reference evidence is explicitly separate from actual model context.\n",
        "[Structured JSON](review.json) · [Human decisions](human-decisions.csv)\n",
    ]
    cards = []
    templates = []
    ordered = sorted(
        packet["records"],
        key=lambda r: (
            not bool((r["ai_review"] or {}).get("severe_errors")),
            r["actual"]["status"] in {"ACCEPTED", "COMPLETED"},
            {"FAIL": 0, "PARTIAL": 1, "UNSURE": 2, "PASS": 3}.get((r["ai_review"] or {}).get("verdict"), 4),
            r["actual"]["arm"],
            r["actual"]["case_id"],
        ),
    )
    for record in ordered:
        row = record["actual"]
        key = row["arm"] + "-" + row["case_id"]
        answer = row.get("actual_answer")
        answer_text = answer.get("text") if isinstance(answer, dict) else answer
        answer_text = answer_text or (
            ("[REJECTED RAW MODEL FINAL — NOT ACCEPTED]\n" + record["actual_rejected_raw_final"])
            if record["actual_rejected_raw_final"]
            else "[No accepted final answer; see actual raw Provider response and failure state.]"
        )
        brief = json.dumps(
            dict(
                necessary_aspects=record["required_aspects"],
                answerability=record["answerability"],
                refusal_boundary=record["refusal_boundary"],
                ai=record["ai_review"],
                judge=record["provisional_judge_summary"],
                human="HUMAN_PENDING",
            ),
            ensure_ascii=False,
            indent=2,
        )
        full = json.dumps(record, ensure_ascii=False, indent=2)
        citation_text = json.dumps(record["actual_citation_reading"], ensure_ascii=False, indent=2)
        citation_html = "".join(
            f'<li><a href="sources/{html.escape(c["source_id"])}.pdf#page={c["pages"][0]}">{html.escape(c["label"])} · PDF {c["pages"]}</a><blockquote>{html.escape(c["quote"])}</blockquote><small>{html.escape(c["version"])} · {html.escape(c["block"])} · {c["offsets"]} · semantic support HUMAN_PENDING</small></li>'
            for c in record["actual_citation_reading"]
        )
        links = " ".join(
            f'<a href="sources/{html.escape(s)}.pdf">{html.escape(s)} PDF</a>'
            for s in row["input"]["model_input"]["scope_source_ids"]
        )
        cards.append(
            f'<article id="{key}"><h2>{html.escape(key)}</h2><p class="status">{html.escape(row["status"])} · HUMAN_PENDING</p><h3>原问题</h3><p class="question">{html.escape(row["input"]["model_input"]["question"])}</p><h3>实际模型最终答案</h3><pre class="answer">{html.escape(answer_text)}</pre><h3>实际引用原文</h3><ul>{citation_html or "<li>无已接受的引用；原始尝试见完整记录。</li>"}</ul><h3>必要方面与开发诊断</h3><pre>{html.escape(brief)}</pre><p>{links}</p><details><summary>完整实际执行、证据、上下文、工具与评分记录</summary><pre class="full-record">{html.escape(full)}</pre></details></article>'
        )
        if record.get("previous_execution"):
            old_answer = record["previous_execution"].get("actual_answer")
            old_text = old_answer.get("text") if isinstance(old_answer, dict) else old_answer
            old_text = old_text or "[No accepted historical final; exact failed execution in full record.]"
            cards[-1] = cards[-1].replace(
                "<h3>实际模型最终答案</h3>",
                "<h3>冻结历史实际答案</h3><pre>"
                + html.escape(old_text)
                + "</pre><h3>新版本实际模型最终答案</h3>",
            )
            text.append("### 冻结历史实际答案\n" + old_text + "\n")
        text += [
            f"\n## {key} — {row['status']}\n",
            "### 原问题\n" + row["input"]["model_input"]["question"] + "\n",
            "### 实际最终答案\n" + answer_text + "\n",
            "### 实际引用原文\n" + fence(citation_text),
            "### 必要方面与开发诊断\n" + fence(brief),
            "### 完整记录\n" + fence(record),
        ]
        templates.append(
            dict(
                arm=row["arm"],
                case_id=row["case_id"],
                execution_sha256=digest(row),
                decision="",
                reviewer_id="",
                timestamp="",
                comment="",
            )
        )
    with (out / "human-decisions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(templates[0]))
        writer.writeheader()
        writer.writerows(templates)
    markdown = "\n".join(text)
    assert all(fence(record) in markdown for record in packet["records"])
    (out / "review.md").write_text(markdown, "utf8")
    style = "body{font:16px/1.65 system-ui;max-width:1100px;margin:auto;padding:24px;background:#f4f6fa;color:#142234}article{padding:24px;margin:24px 0;background:white;border:1px solid #d3dce8;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f8;padding:16px}.status{font-weight:bold;color:#875600}summary{cursor:pointer}a{color:#145ca8}"
    summary = dict(
        planned=len(packet["records"]),
        statuses=dict(Counter(r["actual"]["status"] for r in packet["records"])),
        human=0,
        judge="UNCALIBRATED",
        release="NOT_AUTHORIZED",
    )
    baseline = [r for r in packet["records"] if r["actual"]["arm"] == "pool20"]
    candidate = [r for r in packet["records"] if r["actual"]["arm"] == "pool60"]
    header = (
        "<p><strong>正式正确题数、完整题数、证据支持率：NOT_MEASURED；Human 0。</strong></p>"
        + "<p>基线33题："
        + html.escape(str(dict(Counter(r["actual"]["status"] for r in baseline))))
        + "。候选8题："
        + html.escape(str(dict(Counter(r["actual"]["status"] for r in candidate))))
        + "。</p>"
        + "<p>基线AI预审（非人工成绩）："
        + html.escape(
            str(dict(Counter((r["ai_review"] or {}).get("verdict", "UNASSESSED") for r in baseline)))
        )
        + "。发布建议NO-GO；主质量完整成功的执行上限20/32=62.5%。</p>"
        + "<p>Judge：10 SCORED / 4 INVALID / 11 BLOCKED / 16 NOT_RUN；14次实际请求中1次UNKNOWN触发停止，未重发。全部Human待审，独立Test 0。</p>"
    )
    if packet["manifest"].get("recovery_candidate"):
        full = [r for r in packet["records"] if r["actual"]["arm"] == "repair"]
        targeted = [r for r in packet["records"] if r["actual"]["arm"] == "targeted"]
        header = (
            "<p><strong>冻结历史20/33 Accepted；新完整33题："
            + html.escape(str(dict(Counter(r["actual"]["status"] for r in full))))
            + "；独立定向10题："
            + html.escape(str(dict(Counter(r["actual"]["status"] for r in targeted))))
            + "。</strong></p>"
        )
        header += "<p>Accepted是执行结果，语义质量PROVISIONAL；Human 0、独立Test 0，正式发布NO-GO。五项Owner候选和原Gold分别保留；STOP_SENDING修订题未替代冻结33题。</p>"
        header += "<p>新Judge按完整单位分母有界切批，未评分批次保留NOT_RUN；历史UNKNOWN不重发。各批实际结果见完整记录。</p>"
    bound = json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
    content = (
        f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CiteWeave 真实答案审核</title><style>{style}</style><body><h1>CiteWeave 真实答案审核</h1><p>开发级暂定结果；失败、未运行和缺失评价均保留。</p>{header}<details><summary>全部{len(packet["records"])}位置的执行汇总</summary><pre>{html.escape(json.dumps(summary, ensure_ascii=False, indent=2))}</pre></details><nav><a href="review.md">完整 Markdown</a> · <a href="review.json">结构 JSON</a> · <a href="human-decisions.csv">人工决定表</a> · <a href="HUMAN_REVIEW_README.md">审核步骤</a> · <a href="hashes.json">Hash manifest</a></nav>'
        + "".join(cards)
        + f'<details id="bound-receipt"><summary>同批完整结构收据</summary><pre>{html.escape(bound)}</pre></details></body></html>'
    )
    (out / "review.html").write_text(content, "utf8")
    members = {
        p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "hashes.json").write_bytes(canonical(dict(revision="sha256-members-v1", members=members)))
    with zipfile.ZipFile(out / "portable.zip", "x", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file() and p.name != "portable.zip":
                z.write(p, p.relative_to(out).as_posix())
    extracted = out.with_name(out.name + "-extracted")
    with zipfile.ZipFile(out / "portable.zip") as z:
        z.extractall(extracted)
    assert all(
        hashlib.sha256((extracted / name).read_bytes()).hexdigest() == sha for name, sha in members.items()
    )
    assert json.loads((out / "review.json").read_bytes()) == json.loads(
        (extracted / "review.json").read_bytes()
    )
    print("REVIEW_EXPORTED", len(packet["records"]), "hash_members", len(members))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    export(p.parse_args().output)
