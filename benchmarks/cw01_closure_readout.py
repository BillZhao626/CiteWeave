"""Thin CW-01 readout using the existing position/receipt primitives.

No Judge, keyword grading, retrieval experiment or synthetic replacement answer.
"""

import argparse
import html
import json
import shutil
import statistics
import subprocess
import zipfile
from decimal import Decimal
from pathlib import Path

from benchmarks import system_quality_metrics as existing
from benchmarks.cw01_closure import CAMPAIGN, FREEZE
from benchmarks.memory_study import read, save, sha
from benchmarks.system_quality_review import Blocks
from citeweave.costs import maximum_cost
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget
from citeweave.settings import ROOT, Settings


def compact_receipts(destination):
    """Reuse the established F-file/source-map pattern for Windows path limits."""
    sources = {
        p
        for folder in ("positions", "runs", "live", "jobs")
        for p in (CAMPAIGN / folder).rglob("*")
        if p.is_file()
    }
    sources.update(
        CAMPAIGN / name
        for name in (
            "grant.json",
            "document-bindings.json",
            "accounting-summary.json",
            "campaign-journal.jsonl",
        )
        if (CAMPAIGN / name).is_file()
    )
    run_ids = {
        read(p)["run_id"] for p in (CAMPAIGN / "positions").rglob("outcome.json") if read(p).get("run_id")
    }
    run_ids.update(
        read(
            ROOT
            / ".runtime/product-candidate-final-20261212/validation/L01"
            / f"turn-{turn:02}"
            / "outcome.json"
        )["run_id"]
        for turn in (16, 17)
    )
    for folder in (
        "interpretation-context",
        "interpretation-operations",
        "interpretation-location-operations",
        "interpretation-state-action-representations",
        "interpretation-diagnostics",
    ):
        sources.update(
            p
            for p in (ROOT / ".runtime" / folder).rglob("*")
            if p.is_file() and any(r in p.parts for r in run_ids)
        )
    copied, mapping = [], []
    for source in sorted(sources):
        if source.suffix not in {".json", ".jsonl", ".txt", ".bin"} or any(
            s in source.name.lower() for s in ("private", "authorization", "configuration", "balance")
        ):
            continue
        target = destination / "raw" / f"F{len(copied) + 1:05}{source.suffix}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        if sha(target.read_bytes()) != sha(source.read_bytes()):
            raise ValueError("cw01_raw_copy_identity")
        copied.append(target)
        mapping.append(
            dict(
                original=source.relative_to(ROOT).as_posix(),
                exported=target.relative_to(destination).as_posix(),
                sha256=sha(source.read_bytes()),
            )
        )
    save(destination / "source-paths.json", mapping)
    return copied


def collect():
    cases = read(FREEZE)["cases"]
    development = read(ROOT / "benchmarks/product_candidate_validation.json")["long_conversation"]
    all_cases = [
        (
            dict(
                id="DEV-L01-16",
                turns=[
                    dict(
                        question=development["turns"][15]["question"],
                        necessary=development["turns"][15]["required"],
                    )
                ],
            ),
            ["baseline", "decision-first-v1", "repair-v1"],
            "development",
        ),
        *[(c, ["baseline", "repair-v1"], "frozen_confirmation") for c in cases],
    ]
    browser = CAMPAIGN / "browser-plan.json"
    if browser.exists():
        all_cases.append((read(browser), ["repair-v1"], "browser_live_continuation"))
    rows = []
    for case, arms, cohort in all_cases:
        for arm in arms:
            for index, turn in enumerate(case["turns"], 1):
                path = CAMPAIGN / "positions" / case["id"] / arm / f"turn-{index:02}"
                row = existing.position(
                    path,
                    [CAMPAIGN],
                    key=f"{case['id']}/{arm}/{index:02}",
                    parent=case["id"],
                    arm=arm,
                    required=turn["necessary"],
                    question=turn["question"],
                    cohort=cohort,
                )
                run = CAMPAIGN / "runs" / str(row["run_id"])
                row["published_state"] = (
                    read(run / "published-state.json") if (run / "published-state.json").is_file() else None
                )
                row["actual_model_calls"] = []
                for request in sorted((run / "provider").glob("*/request.json")):
                    wire = read(request)
                    row["actual_model_calls"].append(
                        dict(
                            request=wire,
                            request_sha256=sha(request.read_bytes()),
                            response=request.with_name("output.txt").read_text("utf8")
                            if request.with_name("output.txt").is_file()
                            else None,
                            response_file_sha256=sha(request.with_name("output.txt").read_bytes())
                            if request.with_name("output.txt").is_file()
                            else None,
                        )
                    )
                rows.append(row)
    return rows


def summarize(rows, assessments):
    for row in rows:
        value = assessments.get(row["key"])
        if value is None:
            row.update(assessment=None, strict=None)
            continue
        if value["answer_sha256"] != row["answer_sha256"] or len(value["aspects"]) != len(row["required"]):
            raise ValueError("cw01_assessment_actual_answer_or_denominator_mismatch")
        if not all(type(v) is bool for v in value["aspects"]):
            raise ValueError("cw01_boolean_aspect_assessment_required")
        row["assessment"] = value
        row["strict"] = (
            row["published"] and all(value["aspects"]) and value["usable"] and not value["material_error"]
        )
    summary = {}
    for arm in ("baseline", "repair-v1"):
        selected = [r for r in rows if r["cohort"] == "frozen_confirmation" and r["arm"] == arm]
        parents = {r["parent_id"] for r in selected}
        memory = {"CW-H1", "CW-H2", "CW-H3", "CW-E2"}
        state_keys = {"CW-H1/01", "CW-H2/02", "CW-H3/01", "CW-H3/02", "CW-E2/01", "CW-E2/02"}
        states = [r for r in selected if r["parent_id"] + "/" + r["key"].split("/")[-1] in state_keys]

        def parent_pass(p):
            return all(r["strict"] is True for r in selected if r["parent_id"] == p)

        summary[arm] = dict(
            parents_strict=sum(parent_pass(p) for p in parents),
            parents_total=6,
            memory_parents_strict=sum(parent_pass(p) for p in memory),
            memory_parents_total=4,
            published=sum(r["published"] for r in selected),
            planned_turns=9,
            strict_turns=sum(r["strict"] is True for r in selected),
            necessary_pass=sum(sum(r["assessment"]["aspects"]) for r in selected if r["assessment"]),
            necessary_total=18,
            state_decision_correct=sum(
                r["assessment"].get("state_decision_correct") is True for r in states if r["assessment"]
            ),
            state_decision_total=6,
            state_use_answer_correct=sum(
                r["assessment"].get("state_use_answer_correct") is True for r in states if r["assessment"]
            ),
            state_use_answer_total=6,
            multi_turn_final_correct=sum(
                next(r for r in reversed(selected) if r["parent_id"] == p)["strict"] is True for p in memory
            ),
            multi_turn_final_total=4,
            prompt_tokens=sum(r["prompt_tokens"] for r in selected),
            completion_tokens=sum(r["completion_tokens"] for r in selected),
            e2e_median_ms=statistics.median(r["elapsed_ms"] for r in selected if r["elapsed_ms"] is not None),
            known_usage_peak_miss_yuan=str(
                sum((maximum_cost(r["prompt_tokens"], r["completion_tokens"]) for r in selected), start=0)
            ),
            provider_usage_estimate_yuan=str(
                sum(
                    Decimal(str(p.get("estimated_yuan") or 0))
                    for r in selected
                    for p in r["trace"].get("operational", {}).get("provider_phases", [])
                )
            ),
        )
    return summary


def export(rows, summary, destination, configuration):
    destination = destination.resolve()
    if not destination.is_relative_to(ROOT / "output"):
        raise ValueError("cw01_ignored_owner_delivery_required")
    destination.mkdir(parents=True, exist_ok=False)
    blocks = []

    def block(title, value):
        content = (
            value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, default=str)
        )
        blocks.append(
            dict(id=f"B{len(blocks) + 1:05}", title=title, text=content, sha256=sha(content.encode("utf8")))
        )

    report = (ROOT / "docs/M1_MEMORY_CLOSURE.md").read_text("utf8")
    block("Decision and full denominators", report)
    source_revision = dict(
        commit=subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        decision_context_sha256=sha((ROOT / "src/citeweave/decision_context.py").read_bytes()),
        frozen_confirmation_sha256=sha(FREEZE.read_bytes()),
        actual_run_source_identities="Retained separately per actual position; this is the delivery source revision.",
    )
    save(destination / "source-identity.json", source_revision)
    block("Delivery source revision", source_revision)
    block("Quantitative comparison", summary)
    block(
        "Missing independent assessments",
        dict(
            independent_human="NOT_PERFORMED",
            judge="NOT_PERFORMED",
            formal_claim_support="NOT_PERFORMED",
            scoring="IMPLEMENTER_FULL_ACTUAL_REVIEW",
        ),
    )
    for row in rows:
        block(row["key"] + " — actual question", row["question"])
        block(
            row["key"] + " — FULL ACTUAL PUBLISHED ANSWER",
            row["actual_answer"] or "NO PUBLISHED ANSWER · " + row["status"],
        )
        block(row["key"] + " — full actual contexts, native responses, state and trace", row)
    copied = compact_receipts(destination)
    for name in (
        "manifest.json",
        "model-dispatch-sealed.json",
        "actual-native-diagnosis.json",
        "major-repair.json",
        "development-review.json",
        "writer-input-groups.json",
        "environment-index-restoration.json",
        "browser-plan.json",
        "assessments.json",
        "protection-verification.json",
        "browser-verification.json",
        "citation-and-input-identity.json",
    ):
        source = CAMPAIGN / name
        if source.is_file():
            target = destination / "raw" / "closure" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            copied.append(target)
    historical = ROOT / ".runtime/product-candidate-final-20261212"
    for turn in (16, 17):
        position = historical / "validation/L01" / f"turn-{turn:02}"
        identity = read(position / "outcome.json")["run_id"]
        for source in (historical / "runs" / identity).rglob("*"):
            if (
                source.is_file()
                and source.suffix in {".json", ".jsonl", ".txt", ".bin"}
                and "private" not in source.name
            ):
                target = (
                    destination
                    / "raw"
                    / "historical-L01"
                    / f"turn-{turn:02}"
                    / source.relative_to(historical / "runs" / identity)
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                copied.append(target)
    for source in sorted(copied):
        if source.suffix != ".bin":
            block(source.relative_to(destination).as_posix(), source.read_text("utf8"))
    # Retain the original published failure as a reference, without re-exporting
    # the historical database or all historical experiments.
    old = ROOT / ".runtime/product-candidate-final-20261212/validation/L01"
    for turn in (16, 17):
        for source in sorted((old / f"turn-{turn:02}").glob("*.json")):
            block(f"historical-reference/L01/{turn}/{source.name}", read(source))
    save(destination / "records.json", dict(rows=rows, summary=summary, blocks=blocks))
    markdown = (
        "[HTML review](index.html) · [Structured JSON](records.json) · [Hashes](sha256.json)\n\n"
        + "\n\n".join(
            f"## {b['title']}\n\n``````text\n<!-- citeweave-block:{b['id']}:begin sha256={b['sha256']} -->\n{b['text']}\n<!-- citeweave-block:{b['id']}:end -->\n``````"
            for b in blocks
        )
    )
    (destination / "FULL_RECEIPTS.md").write_text(markdown, encoding="utf8", newline="\n")
    document = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CiteWeave M1 actual answers</title><style>body{max-width:1150px;margin:20px auto;padding:16px;font:16px/1.65 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}details{border-bottom:1px solid #ddd;padding:10px}nav a{margin-right:14px}</style><h1>CiteWeave M1 · full actual comparison</h1><nav><a href="FULL_RECEIPTS.md">完整 Markdown</a><a href="records.json">结构化 JSON</a><a href="sha256.json">哈希清单</a></nav>'
        + "".join(
            f'<details {"open" if "actual question" in b["title"] or "FULL ACTUAL PUBLISHED ANSWER" in b["title"] or b["id"] == "B00001" else ""}><summary>{html.escape(b["title"])}</summary><pre data-block="{b["id"]}">{html.escape(b["text"])}</pre></details>'
            for b in blocks
        )
        + "</html>"
    )
    (destination / "index.html").write_text(document, encoding="utf8", newline="\n")
    parsed = Blocks()
    parsed.feed(document)
    cursor = 0
    for b in blocks:
        begin = f"<!-- citeweave-block:{b['id']}:begin sha256={b['sha256']} -->\n"
        end = f"\n<!-- citeweave-block:{b['id']}:end -->"
        start = markdown.index(begin, cursor) + len(begin)
        stop = markdown.index(end, start)
        actual = markdown[start:stop]
        cursor = stop + len(end)
        if actual != b["text"] or parsed.values.get(b["id"]) != actual or sha(actual.encode()) != b["sha256"]:
            raise ValueError("cw01_cross_format_identity")
    secrets = [
        str(v).encode()
        for k, v in read(configuration).items()
        if any(s in k for s in ("KEY", "TOKEN", "PASSWORD", "DATABASE_URL")) and len(str(v)) >= 20
    ]
    key = Settings(_env_file=ROOT / ".env").deepseek_api_key.get_secret_value()
    if key:
        secrets.append(key.encode())
    manifest = {}
    for path in sorted(destination.rglob("*")):
        if path.is_file():
            content = path.read_bytes()
            if any(s in content for s in secrets):
                raise ValueError("cw01_secret_in_export_body_withheld")
            manifest[path.relative_to(destination).as_posix()] = sha(content)
    save(destination / "sha256.json", manifest)
    for link in parsed.links:
        if not (destination / link).is_file():
            raise ValueError("cw01_portable_relative_link")
    archive = destination.parent / "CiteWeave-M1-Memory-Closure.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as zipped:
        for path in sorted(destination.rglob("*")):
            if path.is_file():
                zipped.write(path, (Path("review") / path.relative_to(destination)).as_posix())
    with zipfile.ZipFile(archive) as zipped:
        if zipped.testzip() is not None or any(
            sha(zipped.read("review/" + p)) != h for p, h in manifest.items()
        ):
            raise ValueError("cw01_portable_zip_identity")
    verification = dict(
        cross_format_blocks=len(blocks),
        raw_files=len(copied),
        files=len(manifest),
        relative_links=len(parsed.links),
        archive_sha256=sha(archive.read_bytes()),
        archive_bytes=archive.stat().st_size,
        known_secret_scan=True,
        no_database_export=True,
    )
    save(destination.parent / "verification.json", verification)
    return verification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--export", type=Path)
    parser.add_argument("--configuration", type=Path)
    args = parser.parse_args()
    rows = collect()
    summary = summarize(rows, read(args.assessment) if args.assessment else {})
    grant = RecoveryCampaignGrant.model_validate(read(CAMPAIGN / "grant.json"))
    budget = SettledCampaignBudget(CAMPAIGN, grant)
    budget.check_unresolved(budget.evidence())
    accounting = budget.summary()
    save(
        CAMPAIGN / "readout.json",
        dict(
            rows=rows,
            summary=summary,
            accounting=accounting,
            assessment_method="IMPLEMENTER_REVIEW_NOT_INDEPENDENT_HUMAN_OR_JUDGE",
            missing_assessments={
                "independent_human": "NOT_PERFORMED",
                "judge": "NOT_PERFORMED",
                "formal_claim_support": "NOT_PERFORMED",
            },
        ),
    )
    if args.export:
        print("CW01_EXPORT", export(rows, summary, args.export, args.configuration))
    else:
        print("CW01_READOUT", len(rows), summary, "SAFE_CNY", accounting["settled_peak_exposure_yuan"])


if __name__ == "__main__":
    main()
