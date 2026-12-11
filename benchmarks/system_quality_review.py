"""Portable same-receipt review: full actual bytes, readable MD, HTML, JSON and ZIP."""

import argparse
import hashlib
import html
import json
import re
import shutil
import zipfile
from html.parser import HTMLParser
from pathlib import Path

from benchmarks.memory_study import read, save
from citeweave.settings import ROOT


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values, self.active, self.parts, self.links = {}, None, [], []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "pre" and "data-block" in attributes:
            self.active, self.parts = attributes["data-block"], []
        if tag in {"a", "img"}:
            value = attributes.get("href") or attributes.get("src")
            if value:
                self.links.append(value)

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "pre" and self.active:
            self.values[self.active] = "".join(self.parts)
            self.active = None


def copy_receipts(roots, review):
    allowed_top = {
        "frozen-manifest.json",
        "grant.json",
        "document-bindings.json",
        "accounting-summary.json",
        "campaign-journal.jsonl",
        "closed-phase.json",
        "resume-verification.json",
        "archive-restore-verification.json",
        "viewer-verification.json",
    }
    copied, run_ids = [], set()
    for root in roots:
        paths = [
            p
            for folder in ("positions", "live", "lifecycle", "runs", "jobs")
            for p in (root / folder).rglob("*")
            if p.is_file()
        ]
        paths += [root / name for name in allowed_top if (root / name).is_file()]
        for source in sorted(set(paths)):
            relative = source.relative_to(root)
            if source.suffix not in {".json", ".jsonl", ".txt", ".bin"} or ".private" in source.name:
                continue
            destination = review / "raw" / root.name / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied.append(destination)
            if source.name == "outcome.json":
                identity = read(source).get("run_id")
                if identity:
                    run_ids.add(identity)
    for folder in (
        "interpretation-context",
        "interpretation-operations",
        "interpretation-location-operations",
    ):
        directory = ROOT / ".runtime" / folder
        for source in directory.rglob("receipt.json") if directory.exists() else []:
            if not any(identity in source.parts for identity in run_ids):
                continue
            destination = review / "raw" / folder / source.relative_to(directory)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied.append(destination)
    return copied


def project_links(content, origin):
    result = []
    for match in re.finditer(r"\]\(([^)]+)\)", content):
        target = match[1].split("#")[0]
        if not target or "://" in target or target.startswith(("#", "/")):
            continue
        path = (origin.parent / target).resolve()
        if not path.is_relative_to(ROOT) or path.relative_to(ROOT).parts[0] not in {
            "docs",
            "src",
            "tests",
            "benchmarks",
        }:
            raise ValueError("project_link_outside_public_source_allowlist")
        if not path.is_file():
            raise ValueError("project_source_link_missing")
        result.append((match[1], path))
    return result


def copy_project(review, start):
    queue, copied = list(start), set()
    while queue:
        source = queue.pop()
        if source in copied:
            continue
        target = review / "project" / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied.add(source)
        if source.suffix == ".md":
            queue.extend(p for _, p in project_links(source.read_text("utf8"), source))
    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roots", type=Path, nargs="+", required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    args = parser.parse_args()
    destination = args.out.resolve()
    review = destination / "review"
    review.mkdir(parents=True, exist_ok=False)
    metrics, blocks = read(args.metrics), []

    def block(title, text, kind):
        identity = f"B{len(blocks) + 1:05}"
        blocks.append(dict(id=identity, title=title, kind=kind, text=text, sha256=sha(text.encode("utf8"))))

    summary = args.summary.read_text("utf8")
    sources = copy_project(
        review,
        [
            args.summary.resolve(),
            ROOT / "docs/RETRIEVAL_INTERVIEW_GUIDE.md",
            ROOT / "docs/MEMORY_INTERVIEW_GUIDE.md",
            ROOT / "docs/RETRIEVAL_RESEARCH_SOURCES.md",
        ],
    )
    for original, path in project_links(summary, args.summary.resolve()):
        summary = summary.replace(
            "](" + original + ")",
            "](project/"
            + path.relative_to(ROOT).as_posix()
            + ("#" + original.split("#", 1)[1] if "#" in original else "")
            + ")",
        )
    block("Result and adoption decision", summary, "summary_not_actual_output")
    block(
        "Scheduled and blueprint denominators",
        json.dumps(read(ROOT / "benchmarks/system_quality_schedule.json"), ensure_ascii=False, indent=2),
        "preregistered_execution_scope",
    )
    spec = read(ROOT / "benchmarks/system_quality_cases.json")
    measured = {r["parent_id"] for r in metrics["rows"] if r["cohort"] in {"historical", "confirmation"}}
    unmeasured = [
        dict(
            case_id=identity,
            status="NOT_SCHEDULED_PRIMARY_R2_ONLY" if identity == "R01" else "NOT_SCHEDULED_BUDGET",
            actual_answer=None,
            assessment=None,
            separate_cohort_keys=[
                r["key"]
                for r in metrics["rows"]
                if r["cohort"] == "retrieval_iteration2_confirmation" and r["parent_id"] == identity + "-R2"
            ],
        )
        for identity in spec["historical_ids"] + [c["id"] for c in spec["new_cases"]]
        if identity not in measured
    ]
    block(
        "Unmeasured frozen parents - no inferred successes",
        json.dumps(unmeasured, ensure_ascii=False, indent=2),
        "explicit_missing_assessments",
    )
    development = []
    for root in args.roots:
        for path in (root / "lifecycle").glob("S0[12]/D/turn-*/outcome.json"):
            development.append(
                dict(
                    path=str(path),
                    status=read(path)["status"],
                    assessment=None,
                    exposure="EXPOSED_FIRST_ITERATION_DEVELOPMENT_NOT_IN_CONFIRMATION_SCORE",
                )
            )
    block(
        "First-iteration development assessments remain separate",
        json.dumps(development, ensure_ascii=False, indent=2),
        "explicit_unscored_development_positions",
    )
    for row in metrics["rows"]:
        block(row["key"] + " · actual user question", row["question"], "actual_or_planned_question")
        block(
            row["key"] + " · actual published answer",
            row["actual_answer"] or f"NO PUBLISHED ANSWER · {row['status']}",
            "actual_answer_or_explicit_missing",
        )
        block(
            row["key"] + " · rubric and assessment",
            json.dumps(
                dict(
                    required=row["required"],
                    assessment=row["assessment"],
                    status=row["status"],
                    run_id=row["run_id"],
                    acceptance_id=row["acceptance_id"],
                    answer_sha256=row["answer_sha256"],
                ),
                ensure_ascii=False,
                indent=2,
            ),
            "assessment_not_model_evidence",
        )
    copied = copy_receipts([p.resolve() for p in args.roots], review)
    for name in ("supplemental-metrics.json", "assessments.json", "masked-review.json"):
        source = args.metrics.parent / name
        if source.is_file():
            shutil.copy2(source, review / name)
    assessment_map = args.metrics.parent / "mask-map.private.json"
    if assessment_map.is_file():
        shutil.copy2(assessment_map, review / "assessment-bindings.json")
    for name in ("publication-scan.json", "protection-verification.json", "browser-verification.json"):
        source = ROOT / ".runtime" / name
        if source.is_file():
            shutil.copy2(source, review / name)
    for source in copied:
        if source.suffix in {".json", ".jsonl", ".txt"}:
            text = source.read_text("utf8")
            block(source.relative_to(review).as_posix(), text, "full_actual_receipt")
            if source.name == "request.json" and source.parent.parent.name == "provider":
                request = read(source)
                for index, message in enumerate(request.get("messages", []), 1):
                    block(
                        source.relative_to(review).as_posix() + f" · message {index} ({message['role']})",
                        message["content"],
                        "exact_actual_model_message",
                    )
    notices = {}
    inherited = read(ROOT / "benchmarks/memory_study_cases.json")
    for family, entry in inherited["sources"].items():
        source = args.corpus / entry["file"]
        if sha(source.read_bytes()) != entry["sha256"]:
            raise ValueError("licensed_source_identity_changed")
        target = review / "sources" / source.name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(source, target)
        notices[family] = entry
    save(review / "sources" / "attribution.json", notices)
    screen_root = ROOT / "output/playwright"
    for source in screen_root.glob("*.png"):
        target = review / "screenshots" / source.name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(source, target)
    for name in ("release-check.log", "pg-check.log", "mypy.log"):
        source = ROOT / ".runtime" / name
        if source.is_file():
            target = review / "engineering" / name
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(source, target)
    (review / "REPORT.md").write_text(summary, encoding="utf8")
    shutil.copy2(args.metrics, review / "metrics.json")
    save(
        review / "records.json",
        dict(
            receipt="citeweave-system-quality-20261211",
            metrics=metrics,
            unmeasured_parents=unmeasured,
            exact_blocks=blocks,
        ),
    )
    markdown = [
        "# CiteWeave · Full actual system-quality receipts\n",
        "Model declarations, inputs and outputs below are preserved in full. Rubrics are labelled separately.\n",
    ]
    parts = []
    for b in blocks:
        marker = f"<!-- citeweave-block:{b['id']}:begin sha256={b['sha256']} -->"
        end = f"<!-- citeweave-block:{b['id']}:end -->"
        if marker in b["text"] or end in b["text"]:
            raise ValueError("review_marker_collision")
        # Fence length is chosen from the actual text so nested source code
        # never truncates a readable Markdown receipt.
        fence = "`" * max(4, max((len(v) for v in re.findall(r"`+", b["text"])), default=0) + 1)
        markdown += [
            f"\n## {b['title']}\n\n{b['kind']} · SHA256 {b['sha256']}\n\n{fence}\n",
            marker + "\n" + b["text"] + "\n" + end + "\n",
            fence + "\n",
        ]
        parts.append(
            f"<details><summary>{html.escape(b['title'])} · {html.escape(b['kind'])}</summary>"
            f"<p>SHA256 <code>{b['sha256']}</code></p>"
            f'<pre data-block="{b["id"]}">{html.escape(b["text"])}</pre></details>'
        )
    (review / "FULL_RECEIPTS.md").write_text("".join(markdown), encoding="utf8")
    document = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CiteWeave System Quality</title>'
    )
    document += "<style>body{max-width:1180px;margin:32px auto;padding:0 24px;font:16px/1.65 system-ui;color:#202332;background:#faf9f6}a{color:#574095}details{margin:12px 0;border:1px solid #d9d5e2;border-radius:8px;padding:12px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.65 ui-monospace,monospace}code{overflow-wrap:anywhere}nav a{margin-right:18px}</style>"
    document += '<h1>CiteWeave · Memory closure & retrieval quality</h1><p>Same-receipt actual outputs. Missing and unpublished results remain visible.</p><nav><a href="REPORT.md">结果与采用决定</a><a href="FULL_RECEIPTS.md">完整可读 Markdown</a><a href="records.json">结构化 JSON</a><a href="sha256.json">哈希清单</a></nav>'
    document += "<details open><summary>Outcome</summary><pre>" + html.escape(summary) + "</pre></details>"
    for filename, caption in [
        (
            "i02-boundary-e15-highlight-visible.png",
            "I02 · actual qualified answer and physical page3 highlight",
        ),
        (
            "live-20-turns-with-missing-final.png",
            "Actual twenty-turn candidate · missing final remains visible",
        ),
        ("insufficient-ci-approval-baseline.png", "Actual baseline · manual cannot establish CI approval"),
    ]:
        if (review / "screenshots" / filename).is_file():
            document += f'<figure><img src="screenshots/{filename}" style="max-width:100%" alt="{caption}"><figcaption>{caption}</figcaption></figure>'
    document += "".join(parts) + "</html>"
    (review / "index.html").write_text(document, encoding="utf8")
    # Compare exact text independently through the exported HTML parser and MD
    # markers, rather than trusting successful component generation.
    parsed = Blocks()
    parsed.feed(document)
    md = (review / "FULL_RECEIPTS.md").read_text("utf8")
    for b in blocks:
        pattern = rf"<!-- citeweave-block:{b['id']}:begin sha256={b['sha256']} -->\n([\s\S]*?)\n<!-- citeweave-block:{b['id']}:end -->"
        found = re.search(pattern, md)
        if not found or found[1] != b["text"] or parsed.values[b["id"]] != b["text"]:
            raise ValueError("cross_format_actual_text_identity")
    for target in parsed.links:
        if target.startswith(("https://", "http://", "#")):
            continue
        if target != "sha256.json" and not (review / target.split("#")[0]).is_file():
            raise ValueError("portable_relative_link_missing")
    for source in sources:
        for _, target in project_links(source.read_text("utf8"), source) if source.suffix == ".md" else []:
            if not (review / "project" / target.relative_to(ROOT)).is_file():
                raise ValueError("portable_project_markdown_link_missing")
    # Exact known secrets are checked without ever printing their bytes. Raw
    # credentials, private config and DB dump are outside the export allowlist.
    from citeweave.settings import Settings

    configuration = read(args.configuration)
    secrets = [str(v).encode() for k, v in configuration.items() if k.endswith("TOKEN") and len(str(v)) >= 24]
    key = Settings(_env_file=ROOT / ".env").deepseek_api_key.get_secret_value()
    if key:
        secrets.append(key.encode())
    for source in review.rglob("*"):
        if source.is_file() and any(secret in source.read_bytes() for secret in secrets):
            raise ValueError("export_secret_match_body_withheld")
    manifest = {
        p.relative_to(review).as_posix(): sha(p.read_bytes())
        for p in sorted(review.rglob("*"))
        if p.is_file()
    }
    save(review / "sha256.json", manifest)
    archive = destination / "CiteWeave-System-Quality-20261211.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for source in sorted(review.rglob("*")):
            if source.is_file():
                output.write(source, (Path("review") / source.relative_to(review)).as_posix())
    with zipfile.ZipFile(archive) as exported:
        if exported.testzip() is not None:
            raise ValueError("portable_zip_crc")
        for relative, expected in manifest.items():
            if sha(exported.read("review/" + relative)) != expected:
                raise ValueError("portable_zip_byte_identity")
    verification = dict(
        receipt="citeweave-system-quality-20261211",
        verification="PASS",
        exact_blocks=len(blocks),
        manifest_files=len(manifest),
        portable_links=len(parsed.links),
        portable_project_files=len(sources),
        zip_entries=len(manifest) + 1,
        archive_sha256=sha(archive.read_bytes()),
        archive_bytes=archive.stat().st_size,
        known_secret_scan="PASS",
        included_private_configuration=False,
        included_database_dump=False,
    )
    save(destination / "verification.json", verification)
    print(json.dumps(verification))


if __name__ == "__main__":
    main()
