"""Policy impact projection in the existing five-format Human review export."""

import copy
import html
import json
import re

from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.gold_policy import GoldPolicy, validate_policy


def validate_policy_review(data, review):
    if review["dataset_sha256"] != digest(data):
        raise ValueError("policy_review_dataset_mismatch")
    ids = [c.task.id for c in data.cases]
    rows = review["rows"]
    if [r["case_id"] for r in rows] != ids or len({r["case_id"] for r in rows}) != len(ids):
        raise ValueError("policy_review_full_membership_required")
    policies = [GoldPolicy.model_validate(c) for c in review["contracts"]]
    if [p.case.id for p in policies] != ids:
        raise ValueError("policy_contract_membership_required")
    for case, row, policy in zip(data.cases, rows, policies, strict=True):
        validate_policy(case, policy)
        if row["new_case_sha256"] != digest(case):
            raise ValueError("impact_case_hash_mismatch")
        before = copy.deepcopy(case.model_dump(mode="json"))
        seen = set()
        for diff in row["differences"]:
            path = diff["field"]
            if path in seen:
                raise ValueError("duplicate_impact_field")
            seen.add(path)
            parts = path.lstrip("/").split("/")
            target = before
            for part in parts[:-1]:
                target = target[part]
            if (parts[-1] in target) != diff.get("after_exists", True) or target.get(parts[-1]) != diff[
                "after"
            ]:
                raise ValueError("impact_after_value_mismatch")
            if diff.get("before_exists", True):
                target[parts[-1]] = diff["before"]
            else:
                del target[parts[-1]]
        if digest(before) != row["old_case_sha256"]:
            raise ValueError("impact_old_hash_not_reconstructible")
        if (
            before["task"]["question"] != case.task.question
            or before["history"] != case.model_dump(mode="json")["history"]
        ):
            raise ValueError("historical_question_or_prefix_changed")
        if before["split"] != case.split or row["exposure"] != "DEVELOPMENT_EXPOSED":
            raise ValueError("exposure_or_split_relabelled")
        if set(row["rules"]) != {str(n) for n in range(1, 12)}:
            raise ValueError("all_policy_rules_must_be_checked")
    if (
        review["owner_policy"]["status"] != "OWNER_POLICY_CHANGE_APPROVED"
        or review["owner_policy"]["per_case_gold_approval"]
    ):
        raise ValueError("policy_approval_is_not_gold_approval")


def render_policy_review(review, batches):
    from citeweave.evaluation.foundation.dataset_review import fence

    links = {
        c.task.id: f"batch-{i:02d}.html#{c.task.id}" for i, batch in enumerate(batches, 1) for c in batch
    }
    summary = review["summary"]
    intro = (
        "# 本轮政策修订与逐题影响\n\n"
        "OWNER_POLICY_CHANGE_APPROVED 仅批准11项通用原则。所有候选仍待逐题语义审核，AI修改不是Human Gold。\n\n"
        "优先审核Development变更、语义争议与通信高风险项；Regression保持历史曝光。工程控制通过代码测试，不要求逐题模型语义批准。\n\n"
    )
    md = [
        intro,
        fence(summary),
        "\n## Owner政策记录\n\n",
        fence(review["owner_policy"]),
        "\n## 新版评分契约（旧分数不直接可比）\n\n",
        fence(review["rubric"]),
    ]
    body = (
        "<section><h2>本轮变更与争议优先审核</h2><p class='status'>政策已批准；逐题 Gold 未批准。AI 建议 / HUMAN_REVIEW_PENDING</p>"
        + f"<p><strong>全量检查 {summary['views']} 个视图 · 通信 {summary['telecom_views']} 个</strong></p>"
        + f"<p>修订 <strong>{summary['gold_changed']} 个 Gold</strong>、{summary['classification_changed']} 个分类、{summary['execution_contracts']} 个 Agent 契约；通信候选变更 {summary['telecom_changed']} 个。</p>"
        + f"<p><strong>{summary['statuses'].get('NO_CHANGE', 0)} 个无需修改</strong>；<strong>{summary['semantic_disputes']} 个有语义争议</strong>。争议与修订可重叠。正式 Human Gold 批准仍为 0。</p>"
        + "<p>先看 Development 的变更、语义争议，再看 Regression。下方完整批次保留全部视图。工程控制通过代码和测试核查。</p>"
        + "<p><a href='CROSS_DOMAIN_IMPACT.md'>完整影响矩阵 Markdown</a> · <a href='TELECOM_AUDIT.md'>72项通信矩阵</a> · <a href='policy-review.json'>结构化矩阵、契约和差异</a>。可携带旁边的 owner-review-package.zip；解压后离线阅读。</p>"
        + "<details><summary>详细计数与分类口径</summary><pre>"
        + html.escape(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2))
        + "</pre></details>"
        + "<label>显示 <select id='impact-filter'><option value='changed'>仅变更与争议</option><option value='telecom'>通信全部</option><option value='all'>全部视图</option></select></label>"
    )
    cards = []
    ordered = sorted(
        review["rows"],
        key=lambda r: (
            not r["semantic_dispute"],
            r["split"] != "Development",
            r["status"] == "NO_CHANGE",
            r["case_id"],
        ),
    )
    for row in ordered:
        changed = bool(row["differences"]) or row["semantic_dispute"] or row["execution_contract_changed"]
        cards.append(
            "<article class='impact' data-changed='"
            + str(changed).lower()
            + "' data-telecom='"
            + str(row["telecom"]).lower()
            + "'"
            + (" hidden" if not changed else "")
            + "><h3><a href='"
            + html.escape(links[row["case_id"]], quote=True)
            + "'>"
            + html.escape(row["case_id"])
            + " — 完整问题/原文/审核表</a></h3><p>"
            + html.escape(row["status"] + " · " + row["split"])
            + "</p><p>"
            + html.escape(row["checks"]["question_scope"]["question"])
            + "</p><p>"
            + html.escape(row["reason"])
            + "</p><p>"
            + html.escape(row["review_reason"])
            + "</p><details><summary>旧版与新版完整差异 / 关联规则</summary><pre>"
            + html.escape(
                json.dumps(
                    dict(differences=row["differences"], rules=row["rules"]),
                    ensure_ascii=False,
                    sort_keys=True,
                    indent=2,
                )
            )
            + "</pre></details></article>"
        )
        md.extend(
            ["\n## " + row["case_id"] + " · " + row["status"] + "\n\n", row["reason"] + "\n\n", fence(row)]
        )
    body += (
        "".join(cards)
        + "</section><script>document.getElementById('impact-filter').onchange=e=>{document.querySelectorAll('.impact').forEach(x=>{x.hidden=e.target.value==='changed'?x.dataset.changed!=='true':e.target.value==='telecom'?x.dataset.telecom!=='true':false})};</script>"
    )
    body += (
        "<script type='application/json' id='bound-policy-review'>"
        + canonical(review).decode().replace("<", "\\u003c")
        + "</script>"
    )
    for contract in review["contracts"]:
        md.extend(["\n### " + contract["case"]["id"] + " 评分分层契约\n\n", fence(contract)])
    full = "".join(md)
    telecom_md = "# Telecom Gold Audit Matrix — AI applicability review, not Human approval\n\n"
    telecom_md += "72项由原Dataset与来源Manifest成员关系确定，包含16项安全视图。\n\n"
    for row in review["rows"]:
        if row["telecom"]:
            telecom_md += "\n## " + row["case_id"] + "\n\n" + row["reason"] + "\n\n" + fence(row)
    return (
        body,
        full,
        {
            "policy-review.json": canonical(review),
            "CROSS_DOMAIN_IMPACT.md": full.encode(),
            "TELECOM_AUDIT.md": telecom_md.encode(),
            "gold-policy-schema.json": canonical(GoldPolicy.model_json_schema()),
        },
    )


def verify_policy_formats(data, review, output):
    validate_policy_review(data, review)
    if json.loads((output / "policy-review.json").read_bytes()) != review:
        raise ValueError("policy_json_projection_mismatch")
    text = (output / "owner-review.html").read_text(encoding="utf8")
    match = re.search(
        r"<script type='application/json' id='bound-policy-review'>(.*?)</script>", text, re.DOTALL
    )
    if match is None or json.loads(match[1]) != review:
        raise ValueError("policy_html_projection_mismatch")
    from citeweave.evaluation.foundation.dataset_review import batch_cases

    _, markdown, expected = render_policy_review(review, batch_cases(data.cases))
    if markdown not in (output / "OWNER_REVIEW_FULL_TEXT.md").read_text(encoding="utf8"):
        raise ValueError("policy_full_markdown_missing")
    for name, raw in expected.items():
        if (output / name).read_bytes() != raw:
            raise ValueError("policy_matrix_projection_mismatch")
