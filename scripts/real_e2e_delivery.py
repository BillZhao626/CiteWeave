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


def actual_context_view(record):
    def traces(row):
        return dict(
            native_agent_trace=row.get("view", {}).get("trace"),
            turns=[
                dict(
                    task_id=t["task_id"],
                    provider=t["provider"],
                    component_traces=t["component_traces"],
                    context_budget=t["context_budget"],
                    metadata=t["metadata"],
                    operational=t["readback"].get("operational"),
                    reliability_events=t["readback"]["reliability_events"],
                )
                for t in row.get("turns", [])
            ],
        )

    return dict(
        actual_sent_requests=record["actual_sent_requests"],
        actual_judge_requests=record["actual_judge_requests"],
        actual_traces=traces(record["actual"]),
        previous_sent_requests=record.get("previous_sent_requests", []),
        previous_traces=traces(record["previous_execution"]) if record.get("previous_execution") else None,
        boundary="Exact actual inputs/traces, not summaries or Gold. Complete immutable raw record, API readbacks and audit geometry in the linked per-record JSON and full Markdown/JSON.",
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
    if result and "batches" in result:
        valid = [b for b in result["batches"] if b["status"] == "SCORED"]
        labels = [
            (metric, label)
            for b in valid
            for metric, cell in b["result"]["assessment"]["metrics"].items()
            for label in cell["labels"]
        ]
        expected = sum(len(ids) for b in result["batches"] for ids in b["units"].values())
        return dict(
            status="UNCALIBRATED_BATCH_DIAGNOSTIC",
            batch_states=dict(Counter(b["status"] for b in result["batches"])),
            scored_labels=len(labels),
            planned_labels=expected,
            missing_labels=expected - len(labels),
            dimensions={
                m: dict(Counter(label["verdict"] for metric, label in labels if metric == m))
                for m, _ in labels
            },
            task_success=None,
            human="HUMAN_PENDING",
        )
    if not result or result.get("result", {}).get("status") != "SCORED":
        return dict(status=result.get("status", "NOT_RUN") if result else "NOT_RUN", task_success=None)
    assessment = result["result"]["assessment"]
    dimensions = {
        k: dict(Counter(x["verdict"] for x in v["labels"])) for k, v in assessment["metrics"].items()
    }
    all_labels = [x["verdict"] for v in assessment["metrics"].values() for x in v["labels"]]
    success = "PASS" if all(x == "PASS" for x in all_labels) else "FAIL" if "FAIL" in all_labels else "UNSURE"
    return dict(status="UNCALIBRATED_JUDGE_DIAGNOSTIC", task_success=success, dimensions=dimensions)


def collect(root=None):
    root = root or RUN / "execution-01"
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
            execution_name=root.name,
            actual_sent_requests=[
                dict(
                    file=str(p.relative_to(root)),
                    byte_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                    body=load(p),
                )
                for p in sorted((root / key[0] / key[1]).glob("request-*.json"))
                if not p.name.startswith("request-identity-")
            ],
            actual_judge_requests=[
                dict(
                    file="request-" + b["call_id"] + ".json",
                    body=load(root / ("request-" + b["call_id"] + ".json")),
                )
                for b in (judges.get(key) or {}).get("batches", [])
                if b.get("call_id") and (root / ("request-" + b["call_id"] + ".json")).exists()
            ],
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
                previous_sent_requests=[
                    dict(
                        file=str(p.relative_to(prior_root)),
                        byte_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                        body=load(p),
                    )
                    for p in sorted((prior_root / "pool20" / key[1]).glob("request-*.json"))
                    if not p.name.startswith("request-identity-")
                ],
                frozen_gold=frozen_cases[key[1]].gold.model_dump(mode="json"),
                owner_decision=owner_decisions.get(key[1]),
                gold_assessment_boundary=(
                    "ORIGINAL_QUESTION_AND_SENDER_GOLD_MISMATCH; do not penalize original with revised sender-side Gold; Human adjudication required; revised task NOT_RUN"
                    if owner_decisions.get(key[1])
                    and owner_decisions[key[1]]["candidate_case"]["task"]
                    != owner_decisions[key[1]]["original_case"]["task"]
                    else "PROVISIONAL; same Task identity; explicit Owner candidate Gold where applicable"
                ),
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


def collect_all():
    directories = sorted(p for p in RUN.glob("execution-*") if (p / "manifest.json").exists())
    packets = [collect(p) for p in directories]
    result = dict(packets[-1])
    result["records"] = [r for p in packets for r in p["records"]]
    result["campaigns"] = [
        dict(
            execution_name=directory.name,
            manifest=p["manifest"],
            budget=p["budget"],
            grant=load(directory / "grant.json"),
            manifest_byte_sha256=hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest(),
            budget_byte_sha256=hashlib.sha256((directory / "budget-final.json").read_bytes()).hexdigest(),
        )
        for directory, p in zip(directories, packets, strict=True)
    ]
    result["revision"] = "quality-repair-all-actual-iterations-v1"
    result["budget"] = dict(
        rag_calls=sum(p["budget"]["summary"]["rag_calls"] for p in packets),
        judge_calls=sum(p["budget"]["summary"]["judge_calls"] for p in packets),
        reserved_yuan=str(
            sum(__import__("decimal").Decimal(p["budget"]["summary"]["reserved_yuan"]) for p in packets)
        ),
        same_original_deadline=True,
        owner_limits=dict(generation=300, judge=60, logical=120, cny="50"),
        bill="UNAVAILABLE",
        separate_journals_preserved=True,
    )
    assert len({(r["actual"]["arm"], r["actual"]["case_id"]) for r in result["records"]}) == len(
        result["records"]
    )
    result["judge_projection"] = (
        "Exact disjoint metric/unit batches with full actual output and distinct source reference; all INVALID and NOT_RUN preserved. New output identity template after sixty actual calls is provider-free, real stability NOT_VERIFIED."
    )
    result["execution_modes"] = {
        directory.name: p["manifest"].get("interpretation_reuse")
        for directory, p in zip(directories, packets, strict=True)
    }
    result["provider_free_diagnostics"] = [
        dict(path=str(p.relative_to(RUN)), receipt=load(p))
        for p in sorted(RUN.glob("restore-*/*-provider-free.json"))
    ]
    result["diagnostics"] = {
        name: load(RUN / name)
        for name in (
            "repair-comparison-all.json",
            "pack-coverage-comparison.json",
            "agent-recovery-statistics.json",
            "judge-engineering-audit.json",
            "preservation-verification.json",
            "fixed-source-verification.json",
            "source-hash-git-audit.json",
            "owned-resources-empty.json",
            "desktop-final-status.json",
        )
        if (RUN / name).exists()
    }
    if (RUN / "human-preparation-01/preparation.json").exists():
        result["human_form_preparation"] = load(RUN / "human-preparation-01/preparation.json")
    return result


def export(out):
    if RUN.name == "release-quality-20261017":
        from release_quality_review import export_release

        return export_release(out)
    if out.exists() or not out.resolve().is_relative_to(RUN.resolve()):
        raise ValueError("fresh_owned_review_required")
    packet = collect_all()
    out.mkdir(parents=True)
    (out / "records").mkdir()
    raw_dir = out / "receipts"
    raw_dir.mkdir()
    # Exact request/response bodies and traces; only the explicit execution allowlist.
    allowlist = (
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
    )
    for number, execution in enumerate(sorted(RUN.glob("execution-*")), 1):
        if not (execution / "manifest.json").exists():
            continue
        prefix = raw_dir / ("e" + str(number))
        for pattern in allowlist:
            for path in execution.rglob(pattern):
                target = prefix / path.relative_to(execution)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        for name in (
            "manifest.json",
            "grant.json",
            "budget-final.json",
            "task-matrix.json",
            "run-summary.json",
            "judge-summary.json",
            "browser-readonly-result.json",
        ):
            path = execution / name
            if path.exists():
                prefix.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, prefix / name)
    for name in (
        "owner-request.txt",
        "quality-protocol.json",
        "price-verification.json",
        "authorization-receipt.json",
        "ai-review.json",
        "receipt-verification.json",
        "repair-comparison-all.json",
        "latency-cost-summary.json",
        "preservation-verification.json",
    ):
        path = RUN / name
        if path.exists():
            shutil.copyfile(path, raw_dir / name)
    old = ROOT / ".runtime/evaluation/real-e2e-20261016/review-02/receipts"
    shutil.copytree(old, raw_dir / "h0")
    for name in ("owner-decisions", "owner-decisions-v2", "human-preparation-01"):
        if (RUN / name).exists():
            shutil.copytree(RUN / name, raw_dir / name)
    for p in RUN.glob("restore-*/*-provider-free.json"):
        target = raw_dir / p.parent.name / p.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, target)
    sources = out / "sources"
    sources.mkdir()
    for row in load(RUN / "sources.json"):
        shutil.copyfile(ROOT / row["raw_path"], sources / (row["source_id"] + ".pdf"))
    (sources / "NOTICE.md").write_text(
        "Private local Owner review only. These fixed official IETF/OASIS PDFs retain their original notices and rights. Inclusion is not a grant of public redistribution. No remote publication is authorized.\n",
        "utf8",
    )
    (out / "HUMAN_REVIEW_README.md").write_text(
        "# Actual answer review\n\n1. Open review.html; failures appear first. Read the original question, actual accepted or rejected output, and all necessary aspects.\n2. Open the fixed source PDF and exact citation quote/page. Reference Gold is a separate proposed target, never a substitute for actual model context. Inspect full record for the actual sent messages/Pack/tools.\n3. Review correctness, all necessary aspects, normative strength/roles, cited semantic support, refusal boundaries and Agent final completion. Record PASS/PARTIAL/FAIL/UNSURE with reasons.\n4. human-decisions.csv contains all planned positions across all executions and execution hashes. Enter actual reviewer identity/time only if supplied by that person; blank fields are not labels. This task-level table is not itself a Core assessment.\n5. receipts/**/owner-form-*.json are the existing Core per-unit/per-dimension blank forms for prepared actual outputs; fill those forms, preserve output/evidence/segmentation/rubric bindings, and use the existing import_human workflow. Tasks without an accepted output remain execution failures/missing assessments.\n6. Actual Human labels can then be paired with matching Judge assessments using existing paired_calibration/calibration_statistics. Human0 currently; no formal quality or agreement percentage is available.\n",
        "utf8",
    )
    (out / "review.json").write_bytes(canonical(packet))
    text = [
        "# CiteWeave real E2E answer review\n",
        "PROVISIONAL / HUMAN_PENDING. Exact actual outputs below; reference evidence is explicitly separate from actual model context.\n",
        "[Structured JSON](review.json) · [Human decisions](human-decisions.csv)\n",
    ]
    text += [
        "## 完整共享收据（各轮授权、账本、模式和无Provider复核）\n",
        fence({k: v for k, v in packet.items() if k != "records"}),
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
                gold_assessment_boundary=record.get("gold_assessment_boundary"),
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
        context_view = actual_context_view(record)
        record_path = "records/" + key + ".json"
        (out / record_path).write_bytes(canonical(record))
        context_text = json.dumps(context_view, ensure_ascii=False, indent=2)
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
            f'<article id="{key}"><h2>{html.escape(key)}</h2><p class="status">{html.escape(row["status"])} · HUMAN_PENDING</p><h3>原问题</h3><p class="question">{html.escape(row["input"]["model_input"]["question"])}</p><h3>实际模型最终答案</h3><pre class="answer">{html.escape(answer_text)}</pre><h3>实际引用原文</h3><ul>{citation_html or "<li>无已接受的引用；原始尝试见完整记录。</li>"}</ul><h3>必要方面与开发诊断</h3><pre>{html.escape(brief)}</pre><p>{links} · <a class="record-link" href="{record_path}">完整不可变JSON原文（含全部读回与审计坐标）</a></p><details><summary>全部实际请求、模型上下文与工具/运行轨迹</summary><pre class="actual-context">{html.escape(context_text)}</pre></details></article>'
        )
        historical_markdown = []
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
            historical_markdown.append("### 冻结历史实际答案\n" + old_text + "\n")
        text += [
            f"\n## {key} — {row['status']}\n",
            "### 原问题\n" + row["input"]["model_input"]["question"] + "\n",
            *historical_markdown,
            "### 实际最终答案\n" + answer_text + "\n",
            "### 实际引用原文\n" + fence(citation_text),
            "### 固定来源文件\n"
            + " · ".join(f"[{s}](sources/{s}.pdf)" for s in row["input"]["model_input"]["scope_source_ids"]),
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
    style = "body{font:16px/1.65 system-ui;max-width:1100px;margin:auto;padding:24px;background:#f4f6fa;color:#142234}article{padding:24px;margin:24px 0;background:white;border:1px solid #d3dce8;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f8;padding:16px}.status{font-weight:bold;color:#875600}textarea.full-record,textarea.shared-record{box-sizing:border-box;width:100%;height:460px;resize:vertical;overflow:auto;font:13px/1.4 Consolas,monospace;white-space:pre;background:#edf2f8;color:#142234}summary{cursor:pointer}a{color:#145ca8}"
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
        by_arm = {
            arm: dict(Counter(r["actual"]["status"] for r in packet["records"] if r["actual"]["arm"] == arm))
            for arm in sorted({r["actual"]["arm"] for r in packet["records"]})
        }
        header = (
            "<p><strong>冻结历史20/33 Accepted。各轮独立实际结果：</strong></p><pre>"
            + html.escape(json.dumps(by_arm, ensure_ascii=False, indent=2))
            + "</pre>"
        )
        header += "<p>第三轮20个独立单轮解释结果复用并重新Core校验；其余5个单轮、4个多轮和4个Agent使用新模型路径。全33题重新检索/生成或自主工具执行；不得称为全33题新Interpreter调用，不比较完整E2E延迟。</p>"
        header += "<p>Accepted是执行结果，语义质量PROVISIONAL；Human0、独立Test0，正式发布NO-GO。五项Owner候选和原Gold分别保留；STOP_SENDING修订题未替代冻结33题。</p>"
        header += "<p>Judge60次实际调用：所有有效、无效、未评分批次保留；后续输出模板仅无Provider验证，稳定性未证明。历史UNKNOWN未重发。</p>"
    header += "<p>citation-probe-v1是最后1项独立格式修复探针；不得将其替换第三轮的UNKNOWN来拼接33题成功率。该新规范化配置的完整33题回归NOT_RUN。</p>"
    # Exact actual inputs/traces are embedded; complete records are linked.
    # Bind shared metadata separately to
    # avoid duplicating hundreds of MB or eagerly rendering hidden geometry.
    bound = json.dumps(
        {k: v for k, v in packet.items() if k != "records"}, ensure_ascii=False, separators=(",", ":")
    )
    (out / "shared-receipt.json").write_text(bound, "utf8")
    content = (
        f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CiteWeave 真实答案审核</title><style>{style}</style><body><h1>CiteWeave 真实答案审核</h1><p>开发级暂定结果；失败、未运行和缺失评价均保留。</p>{header}<details><summary>全部{len(packet["records"])}位置的执行汇总</summary><pre>{html.escape(json.dumps(summary, ensure_ascii=False, indent=2))}</pre></details><nav><a href="review.md">完整 Markdown</a> · <a href="review.json">结构 JSON</a> · <a href="human-decisions.csv">人工决定表</a> · <a href="HUMAN_REVIEW_README.md">审核步骤</a> · <a href="hashes.json">Hash manifest</a></nav>'
        + "".join(cards)
        + '<p><a href="shared-receipt.json">完整共享收据（授权/账本/模式/全部诊断）</a></p></body></html>'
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
                info = zipfile.ZipInfo(p.relative_to(out).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                z.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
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
