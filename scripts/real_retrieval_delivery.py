"""Same-receipt readable review and finite aggregate of existing real results."""

import argparse
import hashlib
import html
import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path
from statistics import mean

import numpy as np

from citeweave.evaluation.foundation.contracts import canonical


def load(path):
    return json.loads(path.read_bytes())


def percentile(values):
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


def aggregate(scores):
    scored = [s for s in scores if s["scoring_status"] == "SCORED_PROVISIONAL"]
    result = dict(
        planned=len(scores),
        statuses=dict(Counter(s["status"] for s in scores)),
        scored=len(scored),
        mapping_unavailable=sum(s.get("mapping_status") == "BLOCKED" for s in scores),
    )
    if not scored:
        return result
    stages = {}
    for name in ["dense", "bm25", "rrf", "rrf_pool", "bge", "pack"]:
        rows = [s["stages"][name] for s in scored]
        metrics = {}
        metric_denominators = {}
        for key in ["recall@5", "recall@10", "recall@20", "mrr@10", "mrr@20", "ndcg@10", "ndcg@20"]:
            # First equal-weight collections within a case, then equal-weight cases.
            per_case = [
                mean(v[key] for v in r["rankings"].values() if v.get(key) is not None)
                for r in rows
                if any(v.get(key) is not None for v in r["rankings"].values())
            ]
            if per_case:
                metrics[key] = mean(per_case)
                metric_denominators[key] = dict(
                    cases=len(per_case),
                    collection_or_global_rankings=sum(
                        v.get(key) is not None for r in rows for v in r["rankings"].values()
                    ),
                )
        stages[name] = dict(
            ranking_metrics=metrics,
            ranking_denominators=metric_denominators,
            complete_ranges=sum(r["range_count"] for r in rows),
            range_denominator=sum(r["range_denominator"] for r in rows),
            complete_aspects=sum(r["aspect_count"] for r in rows),
            aspect_denominator=sum(r["aspect_denominator"] for r in rows),
            complete_groups=sum(len(r["coverage"]["groups"]) for r in rows),
            group_denominator=sum(r.get("group_denominator", r["aspect_denominator"]) for r in rows),
            macro_group_coverage=mean(r["coverage"]["group_coverage"] for r in rows),
        )
    result.update(
        stages=stages,
        pack_complete=sum(s["pack_complete"] for s in scored),
        pack_support_complete=sum(s["pack_support_complete"] for s in scored),
        loss_case_counts=dict(Counter(x["category"] for s in scored for x in s["losses"])),
        loss_range_occurrences={
            category: sum(len(x["ranges"]) for s in scored for x in s["losses"] if x["category"] == category)
            for category in {x["category"] for s in scored for x in s["losses"]}
        },
        branch_complete_range_contribution={
            "dense_only": sum(
                len(set(s["stages"]["dense"]["range_ids"]) - set(s["stages"]["bm25"]["range_ids"]))
                for s in scored
            ),
            "bm25_only": sum(
                len(set(s["stages"]["bm25"]["range_ids"]) - set(s["stages"]["dense"]["range_ids"]))
                for s in scored
            ),
            "both": sum(
                len(set(s["stages"]["dense"]["range_ids"]) & set(s["stages"]["bm25"]["range_ids"]))
                for s in scored
            ),
        },
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    out = args.output.resolve()
    if out.exists() or not out.is_relative_to(run.parent):
        raise ValueError("fresh_local_review_required")
    out.mkdir()
    mapping = load(run / "gold-mapping.json")
    scores = load(run / "baseline-scores.json")
    records = [load(p) for p in sorted((run / "baseline").glob("*.json"))]
    tool_root = run / (
        "tool-probes-recovery-02" if (run / "tool-probes-recovery-02").exists() else "tool-probes"
    )
    tool_probes = [load(p) for p in sorted(tool_root.glob("cw-primary-*.json"))]
    cohorts = {
        c: aggregate([s for s in scores if s["execution_class"] == c])
        for c in sorted({s["execution_class"] for s in scores})
    }
    repeats = {
        name: [load(p) for p in sorted((run / name).glob("*.json"))]
        for name in ["early-smoke-01", "smoke", "repeat-1", "repeat-2", "pool60"]
    }
    latency = {
        name: percentile([r["elapsed_ms"] for r in rows if r["status"] == "COMPLETED"])
        for name, rows in {
            "baseline-single": [
                r for r in records if r["input"]["execution_class"] == "SINGLE_TURN_RETRIEVAL"
            ],
            **repeats,
        }.items()
    }
    timings = {}
    for name, rows in {"baseline": records, **repeats}.items():
        collected = {}
        for r in rows:
            for stage in r.get("performance", {}).get("stages", []):
                collected.setdefault(stage["name"], []).append(stage["elapsed_ms"])
        timings[name] = {key: percentile(values) for key, values in collected.items()}
    product_latency = {
        name: percentile(
            [
                r["trace"]["retrieval_elapsed_ms"]
                for r in rows
                if r["status"] == "COMPLETED" and r.get("trace", {}).get("retrieval_elapsed_ms") is not None
            ]
        )
        for name, rows in {
            "baseline-single": [
                r for r in records if r["input"]["execution_class"] == "SINGLE_TURN_RETRIEVAL"
            ],
            **repeats,
        }.items()
    }
    comparison = None
    if (run / "pool60-scores.json").exists():
        candidate = load(run / "pool60-scores.json")
        base = {s["case_id"]: s for s in scores}
        actual_base = {r["input"]["case_id"]: r for r in records}
        actual_candidate = {r["input"]["case_id"]: r for r in repeats["pool60"]}
        pairs = []
        for s in candidate:
            b = base[s["case_id"]]
            if s["scoring_status"] == b["scoring_status"] == "SCORED_PROVISIONAL":
                before_rank = next(iter(b["stages"]["bge"]["rankings"].values()))
                after_rank = next(iter(s["stages"]["bge"]["rankings"].values()))
                pairs.append(
                    dict(
                        case_id=s["case_id"],
                        pack_range_delta=s["stages"]["pack"]["range_count"]
                        - b["stages"]["pack"]["range_count"],
                        aspect_delta=s["stages"]["pack"]["aspect_count"]
                        - b["stages"]["pack"]["aspect_count"],
                        complete_before=b["pack_complete"],
                        complete_after=s["pack_complete"],
                        latency_delta_ms=s["elapsed_ms"] - b["elapsed_ms"],
                        product_latency_delta_ms=actual_candidate[s["case_id"]]["trace"][
                            "retrieval_elapsed_ms"
                        ]
                        - actual_base[s["case_id"]]["trace"]["retrieval_elapsed_ms"],
                        bge_metric_deltas={
                            key: after_rank[key] - before_rank[key]
                            for key in (
                                "recall@5",
                                "recall@10",
                                "recall@20",
                                "mrr@10",
                                "mrr@20",
                                "ndcg@10",
                                "ndcg@20",
                            )
                        },
                    )
                )
        comparison = dict(
            candidate=aggregate(candidate),
            paired_baseline=aggregate([base[p["case_id"]] for p in pairs]),
            paired_candidate=aggregate(
                [s for s in candidate if s["case_id"] in {p["case_id"] for p in pairs}]
            ),
            pairs=pairs,
            comparison_denominator=len(pairs),
            paired_product_latency={
                "baseline": percentile(
                    [actual_base[p["case_id"]]["trace"]["retrieval_elapsed_ms"] for p in pairs]
                ),
                "candidate": percentile(
                    [actual_candidate[p["case_id"]]["trace"]["retrieval_elapsed_ms"] for p in pairs]
                ),
            },
            excluded_from_paired_quality=[
                dict(case_id=s["case_id"], status=s["status"], scoring_status=s["scoring_status"])
                for s in candidate
                if s["case_id"] not in {p["case_id"] for p in pairs}
            ],
            regressions=[p for p in pairs if p["pack_range_delta"] < 0 or p["aspect_delta"] < 0],
            regression_definition="regressions refers only to Pack range/aspect coverage; ranking_regressions is separate",
            ranking_regressions=[
                p for p in pairs if any(delta < -1e-12 for delta in p["bge_metric_deltas"].values())
            ],
            recommendation="KEEP_FOR_FURTHER_VALIDATION"
            if sum(p["aspect_delta"] for p in pairs) > 0
            else "INCONCLUSIVE",
            independent_validation=False,
            production_default_changed=False,
        )
    summary = dict(
        status="REAL_RETRIEVAL_BASELINE_COMPLETE"
        if cohorts["SINGLE_TURN_RETRIEVAL"]["scored"] == 24
        else "PARTIAL_REAL_RETRIEVAL_BASELINE",
        quality="PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED",
        cohorts=cohorts,
        mapping=mapping["status_counts"],
        latency=latency,
        product_retrieval_latency=product_latency,
        stage_timings=timings,
        ablation=comparison,
        measurement_limits="Serial local resident models; first query after ingestion is not cold model load. No production SLO or independent certification. Dense/BM25 ranks are collection-local; case macro averages then cohort macro.",
        provider_calls=0,
        judge_calls=0,
        human_gold_approvals=0,
        actual_generated_answers=0,
        autonomous_agent_completions=0,
        agent_component_probes=dict(
            planned=4,
            actual=len(tool_probes),
            tool_statuses=dict(
                Counter(c["response"]["status"] for r in tool_probes for c in r.get("calls", []))
            ),
            autonomous_completions=0,
        ),
    )
    packet = dict(
        summary=summary,
        baseline_manifest=load(run / "baseline-manifest.json"),
        scores=scores,
        actual_baseline=records,
        actual_other_runs=repeats,
        actual_tool_probes=tool_probes,
        tool_probe_attempts=dict(
            original="tool-probes",
            recovered=tool_root.name,
            failure="Original reader JSONDecodeError while ingestion receipt was being written; two completed receipts preserved byte-for-byte"
            if tool_root.name != "tool-probes"
            else None,
        ),
        tool_probe_plan=load(run / "tool-probes/plan.json")
        if (run / "tool-probes/plan.json").exists()
        else None,
        mapping={k: v for k, v in mapping.items() if k not in {"children", "spans"}},
        next_e2e_inputs=load(run / "next-e2e-inputs.json"),
        mqtt_membership_diagnosis=load(run.parent / "mqtt-membership-diagnosis.json"),
        actual_verification=load(run.parent / "actual-verification.json"),
        resource_final_verification={
            k: v for k, v in load(run.parent / "resource-final-verification.json").items() if k != "after"
        },
        operational_receipts={
            name: (run.parent / name).read_text(encoding="utf8", errors="strict")
            for name in [
                "run-01.log",
                "tool-probes.log",
                "tool-probes-recovery-02.log",
                "environment-recovery.json",
                "progress-readback.json",
            ]
        },
        missing_assessments=dict(human=None, judge=None, semantic_answers=None),
        authorization="Local retrieval only; no paid generation or autonomous tool decisions",
    )
    (out / "review.json").write_bytes(canonical(packet))
    (out / "summary.json").write_bytes(canonical(summary))
    lines = [
        "# CiteWeave v6 real retrieval review",
        "",
        summary["quality"],
        "",
        "Actual generated answers: NOT_RUN. Human/Judge assessments: MISSING. Candidate Gold is scoring-side only.",
        "",
        "## Measured results",
        "```json",
        json.dumps(summary, ensure_ascii=False, indent=2),
        "```",
        "",
    ]
    cards = []
    by_score = {s["case_id"]: s for s in scores}
    for r in records:
        identity = r["input"]["case_id"]
        q = r["input"]["model_input"]
        case = [
            f"## {identity}",
            "",
            f"State: {r['status']} / {r['input']['execution_class']}",
            "",
            "### Original question (verbatim)",
            "```text",
            q["question"],
            "```",
            "",
            "### Exact task input",
            "```json",
            json.dumps(q, ensure_ascii=False, indent=2),
            "```",
            "",
            "### Actual answer and assessments",
            "Generation NOT_RUN; Human MISSING; Judge MISSING.",
            "",
            "### Actual EvidencePack context",
            "```json",
            r.get("pack", {}).get("prompt_json", "NOT_RUN"),
            "```",
            "",
            "### Actual ranked retrieval children",
            "",
        ]
        for c in r.get("candidates", []):
            child = mapping["children"][c["candidate_id"]]
            case.extend(
                [
                    f"#### RRF {c['rrf_rank']} / BGE {(c.get('bge') or {}).get('output_rank', 'NOT_ENTERED')}: {c['candidate_id']}",
                    f"Source: {child['source_id']}; version: {child['version_id']}",
                    "```text",
                    child["text"],
                    "```",
                    "```json",
                    json.dumps(c, ensure_ascii=False, indent=2),
                    "```",
                    "",
                ]
            )
        case.extend(
            [
                "### Complete actual receipt (inputs, contexts, model calls, branches, trace and timings)",
                "```json",
                json.dumps(r, ensure_ascii=False, indent=2),
                "```",
                "",
                "### Provisional scoring only",
                "```json",
                json.dumps(by_score[identity], ensure_ascii=False, indent=2),
                "```",
                "",
            ]
        )
        text = "\n".join(case)
        lines.append(text)
        cards.append(
            f'<details id="{html.escape(identity)}"><summary>{html.escape(identity)} — {html.escape(r["status"])}</summary><pre>{html.escape(text)}</pre></details>'
        )
    lines.extend(
        [
            "## Complete same-receipt structured dataset including repeats, candidate and mapping",
            "```json",
            json.dumps(packet, ensure_ascii=False, indent=2),
            "```",
        ]
    )
    (out / "review.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    page = (
        '<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CiteWeave real retrieval</title><style>body{font:16px system-ui;max-width:1100px;margin:30px auto;padding:16px;color:#172333}summary{padding:16px;background:#eef3f7;cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px ui-monospace;line-height:1.55}details{margin:14px 0}a{color:#075aa8}</style><h1>CiteWeave v6 实际检索审核</h1><p>PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED</p><p>生成答案未执行；Human/Judge 评价缺失。所有输入、实际 Pack、阶段排名、模型请求和失败均保留。</p><p><a href="review.md">完整 Markdown</a> · <a href="review.json">结构化 JSON</a> · <a href="summary.json">指标</a> · <a href="manifest.json">哈希清单</a> · <a href="review.zip">便携 ZIP</a></p><details open><summary>Measured summary</summary><pre>'
        + html.escape(json.dumps(summary, ensure_ascii=False, indent=2))
        + "</pre></details>"
        + "".join(cards)
        + "<details><summary>Complete same-receipt dataset (including repeats and candidate)</summary><pre>"
        + html.escape(json.dumps(packet, ensure_ascii=False, indent=2))
        + "</pre></details></html>"
    )
    single = cohorts["SINGLE_TURN_RETRIEVAL"]
    table = f"<h2>单轮实际基线：{single['statuses'].get('COMPLETED', 0)}/{single['planned']}执行成功，{single['scored']}题可评分</h2>"
    table += '<table cellpadding="10" style="border-collapse:collapse;width:100%"><tr><th>阶段</th><th>Recall@20</th><th>完整精确范围</th><th>完整必要方面</th></tr>'
    for stage, values in single.get("stages", {}).items():
        recall = values["ranking_metrics"].get("recall@20")
        shown = f"{recall:.1%}" if recall is not None else "不适用"
        table += f"<tr><td>{stage}</td><td>{shown}</td><td>{values['complete_ranges']}/{values['range_denominator']}</td><td>{values['complete_aspects']}/{values['aspect_denominator']}</td></tr>"
    table += "</table><p>Dense/BM25按实际集合排名计算，再按题等权平均；完整范围与AND/OR必要方面独立计量。治理题单列。性能与工具探针见展开详情。</p>"
    page = page.replace(
        "<details open><summary>Measured summary", table + "<details><summary>Measured summary", 1
    )
    actual_html = html.unescape(
        page.split(
            "<summary>Complete same-receipt dataset (including repeats and candidate)</summary><pre>", 1
        )[1].split("</pre>", 1)[0]
    )
    assert json.loads(actual_html) == packet
    actual_md = "\n".join(lines).rsplit("```json\n", 1)[1].rsplit("\n```", 1)[0]
    assert json.loads(actual_md) == packet
    (out / "review.html").write_text(page, encoding="utf8")
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}
    (out / "manifest.json").write_bytes(
        canonical(
            dict(
                algorithm="sha256",
                members=manifest,
                excluded=["manifest.json", "review.zip"],
                receipt_sha256=hashlib.sha256((out / "review.json").read_bytes()).hexdigest(),
            )
        )
    )
    with zipfile.ZipFile(out / "review.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for p in sorted(out.iterdir()):
            if p.name != "review.zip":
                item = zipfile.ZipInfo(p.name, (2026, 10, 16, 0, 0, 0))
                item.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(item, p.read_bytes())
    extract = out.parent / (out.name + "-extracted")
    if extract.exists():
        raise ValueError("fresh_portable_verification_required")
    with zipfile.ZipFile(out / "review.zip") as archive:
        archive.extractall(extract)
    # ZIP download is supplied beside the extracted HTML too, without a recursive archive.
    shutil.copyfile(out / "review.zip", extract / "review.zip")
    assert all(
        hashlib.sha256((extract / name).read_bytes()).hexdigest() == value for name, value in manifest.items()
    )
    assert all(r["input"]["case_id"] in page and r["input"]["case_id"] in "\n".join(lines) for r in records)
    (out.parent / (out.name + "-verification.json")).write_bytes(
        canonical(
            dict(
                cases=len(records),
                hash_members=len(manifest),
                portable_hashes=True,
                full_html_markdown_json_identity=True,
                relative_links=True,
                receipt_sha256=hashlib.sha256((out / "review.json").read_bytes()).hexdigest(),
            )
        )
    )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
