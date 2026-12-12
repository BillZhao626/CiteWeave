"""Provider-free, portable full receipts for the final staged product validation.

Only actual named positions, their durable receipts and public project sources
are exported. Configuration, database dumps, balances and grants are excluded.
"""

import argparse
import html
import json
import re
import shutil
import zipfile
from pathlib import Path

from benchmarks.memory_study import read, save, sha
from benchmarks.system_quality_review import Blocks, copy_project, project_links
from citeweave.settings import ROOT, Settings


def export(args):
    destination = args.out.resolve()
    if not destination.is_relative_to(ROOT / "output"):
        raise ValueError("ignored_owner_review_required")
    review = destination / "review"
    review.mkdir(parents=True, exist_ok=False)
    result = read(args.readout)
    rows, blocks = result["rows"], []

    def block(title, value, kind):
        content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        blocks.append(
            dict(
                id=f"B{len(blocks) + 1:05}",
                title=title,
                kind=kind,
                text=content,
                sha256=sha(content.encode("utf8")),
            )
        )

    report = ROOT / "docs/PRODUCT_FINAL_RESULT_20261212.md"
    summary = report.read_text("utf8")
    starts = [
        report,
        ROOT / "docs/PRODUCT_FINAL_METRICS_20261212.json",
        ROOT / "docs/MEMORY_INTERVIEW_GUIDE.md",
        ROOT / "docs/RETRIEVAL_INTERVIEW_GUIDE.md",
        ROOT / "docs/RETRIEVAL_RESEARCH_SOURCES.md",
        ROOT / "benchmarks/product_candidate_validation.json",
        ROOT / "benchmarks/product_crossdomain_cases.json",
        ROOT / "benchmarks/product_browser_case.json",
        ROOT / "benchmarks/product_validation.py",
        ROOT / "benchmarks/product_readout.py",
        ROOT / "benchmarks/product_review.py",
    ]
    project_sources = copy_project(review, starts)
    for original, target in project_links(summary, report):
        summary = summary.replace(
            "](" + original + ")", "](project/" + target.relative_to(ROOT).as_posix() + ")"
        )
    (review / "REPORT.md").write_text(summary, encoding="utf8")
    block("Outcome, full denominators and adoption", summary, "assessment_not_actual_model_output")
    block(
        "Scoring, measured metrics and limitations",
        {k: v for k, v in result.items() if k != "rows"},
        "actual_metrics_implementer_scored_not_independent_blind",
    )
    files, run_ids, owners = set(), set(), set()
    for row in rows:
        position, owner = Path(row["path"]), Path(row["owner"])
        if not all(p.resolve().is_relative_to(ROOT / ".runtime") for p in (position, owner)):
            raise ValueError("position_outside_owned_receipts")
        owners.add(owner)
        block(row["key"] + " · question", row["question"], "exact_question_or_unexecuted_script")
        block(
            row["key"] + " · published answer",
            row["actual_answer"] or f"NO PUBLISHED ANSWER · {row['status']}",
            "exact_published_answer_or_explicit_missing",
        )
        block(row["key"] + " · complete position", row, "actual_receipts_and_frozen_assessment")
        if position.exists():
            files.update(p for p in position.rglob("*") if p.is_file())
        if row["run_id"]:
            run_ids.add(row["run_id"])
            files.update(p for p in (owner / "runs" / row["run_id"]).rglob("*") if p.is_file())
    for owner in owners:
        for name in (
            "frozen-manifest.json",
            "campaign-journal.jsonl",
            "closed-phase.json",
            "prior-authority.json",
            "accounting-summary.json",
            "resume-verification.json",
            "archive-restore-verification.json",
        ):
            if (owner / name).is_file():
                files.add(owner / name)
    for folder in (
        "interpretation-context",
        "interpretation-operations",
        "interpretation-state-action-representations",
    ):
        for source in (ROOT / ".runtime" / folder).rglob("*.json"):
            if any(identity in source.parts for identity in run_ids):
                files.add(source)
    for name in (
        "assessments.json",
        "assessment-template.json",
        "masked-review.json",
        "masked-review.md",
        "actual-resource-usage.json",
        "evidence-controls.json",
    ):
        if (args.readout.parent / name).is_file():
            files.add(args.readout.parent / name)
    source_paths = []
    for source in sorted(files):
        if source.suffix not in {".json", ".jsonl", ".txt", ".bin", ".md"} or any(
            forbidden in source.name.lower()
            for forbidden in ("private", "authorization", "configuration", "balance", "grant")
        ):
            continue
        relative = source.resolve().relative_to(ROOT)
        target = review / "raw" / f"F{len(source_paths) + 1:05}{source.suffix}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        source_paths.append(
            dict(
                original=relative.as_posix(),
                exported=target.relative_to(review).as_posix(),
                sha256=sha(source.read_bytes()),
            )
        )
        if source.suffix != ".bin":
            block(relative.as_posix(), source.read_text("utf8"), "full_actual_receipt")
        if source.name == "request.json" and source.parent.parent.name == "provider":
            for number, message in enumerate(read(source).get("messages", ()), 1):
                block(
                    relative.as_posix() + f" · model message {number}",
                    message["content"],
                    "exact_actual_model_message",
                )
    save(review / "source-paths.json", source_paths)
    rights, included = read(args.corpus / "rights.json"), {}
    for filename in sorted(
        {
            citation["filename"]
            for row in rows
            if row["published"]
            for citation in read(Path(row["path"]) / "result.json")["body"]["result"].get("citations", ())
        }
    ):
        source = args.corpus / filename
        digest = sha(source.read_bytes())
        notice = rights[digest]
        if (
            notice["filename"] != filename
            or sha(notice["attribution"].encode("utf8")) != notice["notice_sha256"]
        ):
            raise ValueError("licensed_source_or_attribution_identity")
        target = review / "sources" / filename
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(source, target)
        included[digest] = notice
    save(review / "sources/attribution.json", included)
    screenshots = []
    for source in sorted((ROOT / "output/playwright/product-final-20261212").glob("*.png")):
        target = review / "screenshots" / source.name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(source, target)
        screenshots.append(target.relative_to(review).as_posix())
    save(
        review / "records.json",
        dict(
            receipt="citeweave-final-staged-validation-20261212",
            result=result,
            exact_blocks=blocks,
            scope="All43 planned positions, including unexecuted and unpublished. Historical independent gains are separately linked, not pooled.",
        ),
    )
    markdown, sections = ["# CiteWeave · full actual final receipts\n\n"], []
    for item in blocks:
        begin = f"<!-- citeweave-block:{item['id']}:begin sha256={item['sha256']} -->"
        end = f"<!-- citeweave-block:{item['id']}:end -->"
        if begin in item["text"] or end in item["text"]:
            raise ValueError("cross_format_marker_collision")
        fence = "`" * max(4, max((len(v) for v in re.findall(r"`+", item["text"])), default=0) + 1)
        markdown += [
            f"## {item['title']}\n\n{item['kind']}\n\n{fence}\n{begin}\n",
            item["text"],
            f"\n{end}\n{fence}\n\n",
        ]
        sections.append(
            f'<details id="{item["id"]}"><summary>{html.escape(item["title"])} · {html.escape(item["kind"])}</summary><pre data-block="{item["id"]}">{html.escape(item["text"])}</pre></details>'
        )
    full_md = "".join(markdown)
    (review / "FULL_RECEIPTS.md").write_text(full_md, encoding="utf8")
    document = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CiteWeave final actual results</title><style>body{max-width:1100px;margin:24px auto;padding:16px;font:16px/1.6 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}details{padding:8px;border-bottom:1px solid #ddd}nav a{margin-right:16px}img{max-width:100%}</style><h1>CiteWeave · 最后一批实际结果，Goal PARTIAL</h1><nav><a href="REPORT.md">结果与边界</a><a href="FULL_RECEIPTS.md">完整可读回执</a><a href="records.json">结构化JSON</a><a href="sha256.json">SHA256</a><a href="source-paths.json">原始路径与字节映射</a></nav><pre>'
        + html.escape(summary)
        + "</pre>"
        + "".join(f'<p><a href="{p}">{html.escape(p)}</a></p>' for p in screenshots)
        + "".join(sections)
        + "</html>"
    )
    (review / "FULL_RECEIPTS.html").write_text(document, encoding="utf8")
    index = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CiteWeave actual answers</title><style>body{max-width:1100px;margin:24px auto;padding:16px;font:16px/1.6 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}section{border-bottom:1px solid #ddd;padding:12px}nav a{margin-right:16px}</style><h1>CiteWeave · 43个实际/未执行位置，Goal PARTIAL</h1><nav><a href="REPORT.md">采用决定与指标</a><a href="FULL_RECEIPTS.md">完整可读Markdown</a><a href="FULL_RECEIPTS.html">完整HTML回执</a><a href="records.json">完整JSON</a><a href="source-paths.json">原始文件映射</a><a href="sha256.json">SHA256</a></nav><p>以下保留完整用户原话和已发布答案；模型原始输入、完整Context、状态和Trace在上述同回执文件及raw/中。未执行和未发布不补Gold答案。实施者评分，非独立盲审。</p>'
        + "".join(
            f"<section><h2>{html.escape(row['key'])} · {html.escape(row['status'])} · Strict {row['strict']}</h2><pre>{html.escape(row['question'])}</pre><pre>{html.escape(row['actual_answer'] or 'NO PUBLISHED ANSWER')}</pre><p>{html.escape(str(row['assessment']))}</p></section>"
            for row in rows
        )
        + "".join(f'<p><a href="{p}">{html.escape(p)}</a></p>' for p in screenshots)
        + "</html>"
    )
    (review / "index.html").write_text(index, encoding="utf8")
    parsed = Blocks()
    parsed.feed(document)
    cursor = 0
    for item in blocks:
        begin = f"<!-- citeweave-block:{item['id']}:begin sha256={item['sha256']} -->\n"
        end = f"\n<!-- citeweave-block:{item['id']}:end -->"
        start = full_md.index(begin, cursor) + len(begin)
        stop = full_md.index(end, start)
        cursor = stop + len(end)
        if (
            full_md[start:stop] != item["text"]
            or parsed.values.get(item["id"]) != item["text"]
            or sha(item["text"].encode("utf8")) != item["sha256"]
        ):
            raise ValueError("cross_format_actual_text_identity")
    parsed.feed(index)
    for target in parsed.links:
        if target != "sha256.json" and not (review / target).is_file():
            raise ValueError("portable_html_link_missing")
    for original, target in project_links(report.read_text("utf8"), report):
        if not (review / "project" / target.relative_to(ROOT)).is_file():
            raise ValueError("report_project_link_missing")
    for source in project_sources:
        if source.suffix == ".md":
            for _, target in project_links(source.read_text("utf8"), source):
                if not (review / "project" / target.relative_to(ROOT)).is_file():
                    raise ValueError("portable_project_link_missing")
    configuration = read(args.configuration)
    secrets = [
        str(value).encode()
        for key, value in configuration.items()
        if re.search(r"TOKEN|KEY|PASSWORD|SECRET|DATABASE_URL", key) and len(str(value)) >= 20
    ]
    key = Settings(_env_file=ROOT / ".env").deepseek_api_key.get_secret_value()
    if key:
        secrets.append(key.encode())
    for path in review.rglob("*"):
        if path.is_file() and any(secret in path.read_bytes() for secret in secrets):
            raise ValueError("known_secret_in_export_body_withheld")
    manifest = {
        p.relative_to(review).as_posix(): sha(p.read_bytes())
        for p in sorted(review.rglob("*"))
        if p.is_file()
    }
    save(review / "sha256.json", manifest)
    archive = destination / "CiteWeave-Final-Validation-20261212.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path in sorted(review.rglob("*")):
            if path.is_file():
                output.write(path, (Path("review") / path.relative_to(review)).as_posix())
    with zipfile.ZipFile(archive) as exported:
        if exported.testzip() is not None:
            raise ValueError("zip_crc_failed")
        for path, digest in manifest.items():
            if sha(exported.read("review/" + path)) != digest:
                raise ValueError("zip_byte_identity")
    verification = dict(
        status="PASS_EXPORT_IDENTITY_NOT_GOAL_OR_QUALITY_PASS",
        planned_positions=len(rows),
        published=sum(row["published"] for row in rows),
        exact_blocks=len(blocks),
        files=len(manifest),
        raw_files=len(source_paths),
        archive_sha256=sha(archive.read_bytes()),
        known_secret_scan=True,
        private_configuration_and_database_dumps_excluded=True,
        local_owner_review_only=True,
    )
    save(destination / "verification.json", verification)
    return verification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readout", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    print(export(parser.parse_args()))


if __name__ == "__main__":
    main()
