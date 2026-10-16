"""A concise view of an existing, complete review receipt, not a second workflow."""

import html
import json

from citeweave.evaluation.foundation.contracts import canonical, digest


def concise_files(data, plan):
    review = plan["precision_review"]
    rows = review["checklist"]
    if [r["case_id"] for r in rows] != [c.task.id for c in data.cases]:
        raise ValueError("concise_checklist_membership_mismatch")
    materials = {m.source.id: m for m in data.materials}
    markdown = [
        "# 33题精简人工审核清单\n\nHUMAN_REVIEW_PENDING；全部 NOT_RUN，实际答案/上下文/工具轨迹及人工评估均缺失。\n\n"
    ]
    cards = []
    for index, (row, case) in enumerate(zip(rows, data.cases, strict=True), 1):
        if row["case_sha256"] != digest(case) or row["required"] != [a.description for a in case.aspects]:
            raise ValueError("concise_checklist_gold_mismatch")
        expected = []
        for group in case.groups:
            alternatives = []
            for alternative in group.alternatives:
                quotes = []
                for span in alternative:
                    block = next(b for b in materials[span.source_id].blocks if b.id == span.block_id)
                    quotes.append(
                        dict(
                            range=span.model_dump(mode="json"),
                            quote=block.text[span.start_offset : span.end_offset],
                        )
                    )
                alternatives.append(quotes)
            expected.append(dict(group_id=group.group_id, alternatives=alternatives))
        if row["evidence"] != expected:
            raise ValueError("concise_checklist_evidence_mismatch")
        evidence_md = []
        evidence_html = []
        for group in expected:
            alt_md, alt_html = [], []
            for alternative in group["alternatives"]:
                lines, blocks = [], []
                for entry in alternative:
                    span = entry["range"]
                    label = f"{span['source_id']} · PDF p{span['page_number']} · [{span['start_offset']},{span['end_offset']})"
                    lines.append(label + "\n\n> " + entry["quote"].replace("\n", "\n> "))
                    blocks.append(
                        "<p>"
                        + html.escape(label)
                        + "</p><blockquote>"
                        + html.escape(entry["quote"]).replace("\n", "<br>")
                        + "</blockquote>"
                    )
                alt_md.append("\n\n**AND**\n\n".join(lines))
                alt_html.append("<p><strong>AND</strong></p>".join(blocks))
            evidence_md.append(group["group_id"] + "\n\n" + "\n\n**OR**\n\n".join(alt_md))
            evidence_html.append(
                "<div><strong>"
                + html.escape(group["group_id"])
                + "</strong>"
                + "<p><strong>OR</strong></p>".join(alt_html)
                + "</div>"
            )
        heading = f"{index}. {case.objective}"
        markdown.append(
            "## "
            + heading
            + "\n\n通俗问题："
            + row["question"]
            + "\n\n最少必答要点：\n\n"
            + "\n".join("- " + x for x in row["required"])
            + "\n\n关键证据：\n\n"
            + "\n\n".join(evidence_md)
            + "\n\nAI预审建议："
            + row["advice"]
            + "\n\n需人工确认的争议："
            + row["dispute"]
            + "\n\n"
        )
        cards.append(
            "<article data-case-id='"
            + html.escape(case.task.id, quote=True)
            + "'><h2>"
            + html.escape(heading)
            + "</h2><p><strong>通俗问题：</strong>"
            + html.escape(row["question"])
            + "</p><p><strong>最少必答要点：</strong></p><ul>"
            + "".join("<li>" + html.escape(x) + "</li>" for x in row["required"])
            + "</ul><details><summary>关键证据（原文；AND / OR保留）</summary>"
            + "".join(evidence_html)
            + "</details><p><strong>AI预审建议：</strong>"
            + html.escape(row["advice"])
            + "</p><p><strong>需人工确认的争议：</strong>"
            + html.escape(row["dispute"])
            + "</p></article>"
        )
    payload = dict(dataset_sha256=digest(data), status="HUMAN_REVIEW_PENDING", rows=rows)
    body = (
        "<p>33题 · HUMAN_REVIEW_PENDING · 全部 NOT_RUN。证据默认折叠，可逐项展开。主答案质量32题；来源/版本治理1题单列。AI建议不是人审结论。便携ZIP与哈希文件在原交付目录旁。</p><nav><a href='HUMAN_CHECKLIST.md'>精简 Markdown</a> · <a href='HUMAN_CHECKLIST.json'>精简 JSON</a> · <a href='OWNER_REVIEW_FULL_TEXT.md'>完整同批次 Markdown</a> · <a href='review-data.json'>完整 JSON / 输入与缺失项</a> · <a href='owner-review.html'>完整审核与空白决定表</a> · <a href='review-manifest.json'>哈希清单</a></nav>"
        + "".join(cards)
    )
    if "mapping_report" in review:
        body = (
            "<p class='status'>真实检索基线："
            + html.escape(review["summary"]["retrieval_baseline_status"])
            + "；<a href='product-mapping-report.json'>离线产品映射及阻塞</a> · <a href='execution-classification.json'>33题执行分类</a></p>"
            + body
        )
    from citeweave.evaluation.foundation.dataset_review import page

    return {
        "human-checklist.html": page("33题精简人工审核清单", body).encode("utf8"),
        "HUMAN_CHECKLIST.md": "".join(markdown).encode("utf8"),
        "HUMAN_CHECKLIST.json": canonical(payload),
        "precision-audit.json": canonical(review["audit"]),
        "version-diff.json": canonical(review["version_diff"]),
        "metric-scope-manifest.json": canonical(review["scope_manifest"]),
        "precision-summary.json": canonical(review["summary"]),
        "targeted-audit.json": canonical(review["targeted_audit"]),
        **(
            {
                "product-mapping-report.json": canonical(review["mapping_report"]),
                "execution-classification.json": canonical(review["mapping_cases"]),
            }
            if "mapping_report" in review
            else {}
        ),
    }


def verify_concise(data, plan, output):
    for name, raw in concise_files(data, plan).items():
        if (output / name).read_bytes() != raw:
            raise ValueError("concise_review_cross_format_mismatch")
    return json.loads((output / "HUMAN_CHECKLIST.json").read_bytes())
