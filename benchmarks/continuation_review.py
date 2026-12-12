"""Local same-receipt review of independent Evidence and Memory continuations.

Copies only named actual positions and their real model inputs/outputs. No
configuration, credential, database dump or invented answer is exported.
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--memory", type=Path, required=True)
    parser.add_argument("--state-use", type=Path)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    destination = args.out.resolve()
    if not destination.is_relative_to(ROOT / "output"):
        raise ValueError("local_ignored_owner_review_required")
    review = destination / "review"
    review.mkdir(parents=True, exist_ok=False)
    evidence, memory = read(args.evidence), read(args.memory)
    rows = evidence["rows"] + memory["rows"]
    # Historical S05 remains a separately labelled exposed reference; it is not
    # relabelled as an independently executed control in the new batch.
    rows += memory["retained_S05_development_comparison"]["old_actual_rows"]
    state_use = read(args.state_use) if args.state_use else None
    if state_use:
        rows += state_use["rows"]
    blocks = []

    def block(title, value, kind):
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        blocks.append(
            dict(
                id=f"B{len(blocks) + 1:05}",
                title=title,
                kind=kind,
                text=text,
                sha256=sha(text.encode("utf8")),
            )
        )

    summary = """本轮 Goal 仍未完成；旧默认不变。独立 Evidence 的三个自主父案 Strict0/3→2/3、必要1/9→6/9，发布3/3→2/3；其中 ASY04 是未调优新题的正常浏览器内容收益，ASY05 固定实际 Interpreter 另计。Memory 原 S05 从空会话实现真实活动 True→False 替换和浏览器后续使用，原冻结三标准1/3→3/3；中英双语新题因同时继承被替换旧值而失败。Memory 全体1/2Strict父案、4/5发布。两个候选独立 opt-in，不组合晋级。20轮完整通过、Memory双语纠正与普通正确问题的新增端到端保护仍未获证。

此包仅为当前续研的实际原始问答/Context/状态/Trace及模型 wire 核查，不替代此前20轮和11父案的完整基线包。开发、首次新题、固定意图及历史参考分开标注。评分者是实施助手，非独立盲审。未发布答案完整列入分母；物理引用有效不冒充语义支持。

当前共享49/50请求，安全费用CNY0.727576/1.50；最新Memory批9/10、0.137642/0.80。未重发不确定请求，1次剩余额度未转作其他题。"""
    if state_use:
        current = "当前互斥用途契约的真实确认：新表达 MT01 从空会话完成三轮原生写入/replace_target/inherit_value，3/3发布、6/6方面；普通 P02 正确2/2，原查询/排名/Pack1937不变且未写状态。此前 MR02 失败完整保留，不重评或编辑。新模式可独立显式使用；小样本不替代20轮完整验收，Goal仍未完成，旧默认不变。新批8/8请求、安全费用0.128338/0.65；当前共享57次、安全费用0.855914/1.50，旧未用1次继续封存。"
        summary = (
            current
            + "\n\n以下为此前相邻批次的实际结果，作为历史对照保留：\n\n"
            + summary.replace("当前共享49/50", "该阶段结束时共享49/50")
        )
    (review / "REPORT.md").write_text(summary + "\n", encoding="utf8")
    block("Current outcome and adoption boundaries", summary, "assessment_and_status_not_model_output")
    cohorts = [("Evidence", evidence), ("Memory v2", memory)]
    if state_use:
        cohorts.append(("Exclusive state-use confirmation", state_use))
    for label, result in cohorts:
        compact = {
            key: value
            for key, value in result.items()
            if key not in {"rows", "retained_S05_development_comparison"}
        }
        block(
            label + " full denominators, costs and limitations",
            compact,
            "actual_metrics_with_explicit_assessment_limits",
        )
    docs = [ROOT / "docs/EVIDENCE_SOURCE_CORRIDOR_RESULT.md", ROOT / "docs/MEMORY_REPLACEMENT_RESULT.md"]
    project_sources = copy_project(review, docs)
    for path in docs:
        block(path.name, path.read_text("utf8"), "implementation_report_not_actual_model_output")
    files, run_ids = set(), set()
    for row in rows:
        path, owner = Path(row["path"]), Path(row["owner"])
        if not path.resolve().is_relative_to(ROOT / ".runtime"):
            raise ValueError("actual_position_outside_owned_receipts")
        block(row["key"] + " · question", row["question"], "exact_actual_question")
        block(
            row["key"] + " · answer",
            row["actual_answer"] or f"NO PUBLISHED ANSWER · {row['status']}",
            "exact_published_answer_or_explicit_missing",
        )
        block(
            row["key"] + " · frozen aspects and assessment",
            {
                k: row.get(k)
                for k in (
                    "required",
                    "assessment",
                    "cohort",
                    "status",
                    "run_id",
                    "acceptance_id",
                    "answer_sha256",
                )
            },
            "rubric_and_open_implementer_assessment",
        )
        run_ids.add(row["run_id"])
        for folder in (path, owner / "runs" / str(row["run_id"])):
            for source in folder.rglob("*"):
                if (
                    source.is_file()
                    and source.suffix in {".json", ".txt", ".bin"}
                    and ".private" not in source.name
                ):
                    files.add((source, Path("raw") / owner.name / source.relative_to(owner)))
    for folder in (
        "interpretation-context",
        "interpretation-operations",
        "interpretation-location-operations",
        "interpretation-state-action-representations",
    ):
        source_root = ROOT / ".runtime" / folder
        for source in source_root.rglob("receipt.json") if source_root.exists() else ():
            if any(run_id in source.parts for run_id in run_ids):
                files.add((source, Path("raw") / folder / source.relative_to(source_root)))
    source_paths = []
    for number, (source, relative) in enumerate(sorted(files), 1):
        # Flat filenames keep the owner ZIP portable on ordinary Windows paths;
        # the exact original path and byte identity remain in the source map.
        target = review / "raw" / f"F{number:05}{source.suffix}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        source_paths.append(
            dict(
                original=relative.as_posix(),
                exported=target.relative_to(review).as_posix(),
                sha256=sha(source.read_bytes()),
            )
        )
        if source.suffix in {".json", ".txt"}:
            block(relative.as_posix(), source.read_text("utf8"), "full_actual_receipt")
            if source.name == "request.json" and source.parent.parent.name == "provider":
                for n, message in enumerate(read(source).get("messages", ()), 1):
                    block(
                        relative.as_posix() + f" · model message {n}",
                        message["content"],
                        "exact_actual_model_message",
                    )
    save(review / "source-paths.json", source_paths)
    rights = read(args.corpus / "rights.json")
    included = {}
    for filename in {
        c["filename"]
        for row in rows
        if row["published"]
        for c in read(Path(row["path"]) / "result.json")["body"]["result"].get("citations", ())
    }:
        source = args.corpus / filename
        digest = sha(source.read_bytes())
        notice = rights[digest]
        if (
            notice["filename"] != filename
            or sha(notice["attribution"].encode("utf8")) != notice["notice_sha256"]
        ):
            raise ValueError("licensed_source_or_notice_identity")
        target = review / "sources" / filename
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(source, target)
        included[digest] = notice
    save(review / "sources/attribution.json", included)
    for folder in (
        "evidence-neighborhood-20261212",
        "memory-replacement-20261212",
        "memory-state-use-20261212",
    ):
        for source in (ROOT / "output/playwright" / folder).glob("*.png"):
            target = review / "screenshots" / folder / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    save(
        review / "records.json",
        dict(
            receipt="citeweave-independent-continuations-20261212",
            evidence=evidence,
            memory=memory,
            state_use=state_use,
            exact_blocks=blocks,
            scope=f"{len(rows)} actual positions: eight Evidence, five Memory v2, three historical S05 reference, plus any supplied state-use confirmation; designs are not pooled",
        ),
    )
    md = ["# CiteWeave · full actual continuation receipts\n\n"]
    parts = []
    for item in blocks:
        begin = f"<!-- citeweave-block:{item['id']}:begin sha256={item['sha256']} -->"
        end = f"<!-- citeweave-block:{item['id']}:end -->"
        if begin in item["text"] or end in item["text"]:
            raise ValueError("cross_format_marker_collision")
        fence = "`" * max(4, max((len(v) for v in re.findall(r"`+", item["text"])), default=0) + 1)
        md += [
            f"## {item['title']}\n\n{item['kind']}\n\n{fence}\n{begin}\n",
            item["text"],
            f"\n{end}\n{fence}\n\n",
        ]
        parts.append(
            f'<details><summary>{html.escape(item["title"])} · {html.escape(item["kind"])}</summary><pre data-block="{item["id"]}">{html.escape(item["text"])}</pre></details>'
        )
    (review / "FULL_RECEIPTS.md").write_text("".join(md), encoding="utf8")
    document = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CiteWeave actual continuation results</title><style>body{max-width:1100px;margin:24px auto;padding:16px;font:16px/1.6 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}details{padding:8px;border-bottom:1px solid #ddd}nav a{margin-right:16px}</style><h1>CiteWeave · 实际续研结果</h1><nav><a href="REPORT.md">结果与边界</a><a href="FULL_RECEIPTS.md">完整原始记录</a><a href="records.json">JSON</a><a href="sha256.json">SHA256</a></nav><pre>'
        + html.escape(summary)
        + "</pre>"
        + "".join(parts)
        + "</html>"
    )
    (review / "index.html").write_text(document, encoding="utf8")
    parsed = Blocks()
    parsed.feed(document)
    md = (review / "FULL_RECEIPTS.md").read_text("utf8")
    for item in blocks:
        match = re.search(
            rf"<!-- citeweave-block:{item['id']}:begin sha256={item['sha256']} -->\n([\s\S]*?)\n<!-- citeweave-block:{item['id']}:end -->",
            md,
        )
        if not match or match[1] != item["text"] or parsed.values.get(item["id"]) != item["text"]:
            raise ValueError("cross_format_actual_text_mismatch")
    for target in parsed.links:
        if target != "sha256.json" and not (review / target).is_file():
            raise ValueError("portable_html_link_missing")
    for source in project_sources:
        if source.suffix == ".md":
            for _, target in project_links(source.read_text("utf8"), source):
                if not (review / "project" / target.relative_to(ROOT)).is_file():
                    raise ValueError("portable_project_link_missing")
    config = read(args.configuration)
    secrets = [str(v).encode() for k, v in config.items() if k.endswith("TOKEN") and len(str(v)) >= 24]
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
    archive = destination / "CiteWeave-Independent-Continuations-20261212.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path in sorted(review.rglob("*")):
            if path.is_file():
                output.write(path, (Path("review") / path.relative_to(review)).as_posix())
    with zipfile.ZipFile(archive) as exported:
        if exported.testzip() is not None:
            raise ValueError("zip_crc_failed")
        for path, digest in manifest.items():
            if sha(exported.read("review/" + path)) != digest:
                raise ValueError("zip_byte_identity_failed")
    verification = dict(
        status="PASS_EXPORT_IDENTITY_NOT_GOAL_OR_QUALITY_PASS",
        actual_positions=len(rows),
        exact_blocks=len(blocks),
        files=len(manifest),
        archive_sha256=sha(archive.read_bytes()),
        known_secret_scan=True,
        no_private_configuration=True,
        no_database_dump=True,
        local_owner_review_only=True,
    )
    save(destination / "verification.json", verification)
    print(verification)


if __name__ == "__main__":
    main()
