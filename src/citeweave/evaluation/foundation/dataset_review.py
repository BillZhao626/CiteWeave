"""Deterministic same-dataset review formats with explicit NOT_RUN actual materials."""

import csv
import hashlib
import html
import io
import json
import zipfile
from pathlib import Path, PureWindowsPath

from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.dataset_preparation import (
    HumanDecision,
    Preparation,
    PreparedCase,
    material_key,
    validate_preparation,
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fence(value):
    text = (
        value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)
    )
    marker = "`" * max(3, max((len(s) for s in __import__("re").findall(r"`+", text)), default=0) + 1)
    return marker + "\n" + text + "\n" + marker + "\n"


def excerpts(case, materials):
    rows = []
    seen = set()
    for group in case.groups:
        for i, alternative in enumerate(group.alternatives):
            for span in alternative:
                key = (span.source_id, span.parser_revision, span.canonical_sha256)
                material = materials[key]
                block = next(b for b in material.blocks if b.id == span.block_id)
                identity = (group.group_id, i, digest(span))
                if identity in seen:
                    continue
                seen.add(identity)
                rows.append(
                    dict(
                        group=group.group_id,
                        alternative=i + 1,
                        combination="AND within alternative; OR between alternatives",
                        source=material.source.model_dump(mode="json"),
                        locator=span.model_dump(mode="json"),
                        quote=block.text[span.start_offset : span.end_offset],
                        context=block.text,
                        physical_text="VERIFIED",
                        semantic_support="HUMAN_PENDING",
                        document_version_id=material.document_version_id,
                        authority=material.authority,
                    )
                )
    return rows


def decision_template(data, case):
    return dict(
        revision="preparation-human-decision-v1",
        dataset_sha256=digest(data),
        case_id=case.task.id,
        case_sha256=digest(case),
        decision=None,
        reviewer_id=None,
        reviewer_class=None,
        timestamp=None,
        attestation=None,
        checked_items=[],
        comment="",
        revised_gold_text=None,
        revised_aspects=None,
        supersedes=None,
        source_record="",
    )


def batch_cases(cases, size=12):
    # Families remain intact, including the original two-view D1-D6 families.
    families: dict[str, list[PreparedCase]] = {}
    for case in cases:
        families.setdefault(case.task.family_id, []).append(case)
    batches = []
    current: list[PreparedCase] = []
    priority = {"B": 0, "C": 1, "D": 1, "F": 2, "G": 2, "E": 3, "A": 4}
    for family in sorted(
        families.values(), key=lambda rows: (min(priority[c.category] for c in rows), rows[0].task.id)
    ):
        if current and len(current) + len(family) > size:
            batches.append(current)
            current = []
        current.extend(family)
    if current:
        batches.append(current)
    return batches


STYLE = "body{font:16px/1.65 system-ui,sans-serif;max-width:1100px;margin:auto;padding:24px;color:#162333;background:#f7f9fc}h1,h2,h3{line-height:1.25}article,section{background:white;border:1px solid #d4dce8;border-radius:12px;padding:24px;margin:24px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef3f8;padding:16px;border-radius:8px}textarea{width:100%;min-height:360px;box-sizing:border-box;font:14px/1.5 monospace}a{color:#145ca8}table{border-collapse:collapse;width:100%;font-size:14px}td,th{border:1px solid #cbd5e1;padding:8px;text-align:left}summary{cursor:pointer;font-weight:600}button,input,select{font:inherit;padding:8px}blockquote{border-left:4px solid #2978b5;margin:12px 0;padding:8px 18px;background:#f0f7ff}.status{color:#805400;font-weight:600}nav{position:sticky;top:0;background:#f7f9fc;padding:10px 0}"


def page(title, body):
    return (
        "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>"
        + html.escape(title)
        + "</title><style>"
        + STYLE
        + "</style><body><h1>"
        + html.escape(title)
        + "</h1>"
        + body
        + "</body></html>"
    )


def export_review(data, output, summary=None, *, policy_review=None, review_plan=None, attachments=None):
    data, verified = validate_preparation(data)
    summary = verified if summary is None else summary
    if summary != verified:
        raise ValueError("review_summary_identity_mismatch")
    output = Path(output)
    if output.exists():
        raise ValueError("review_export_requires_fresh_directory")
    files = {}
    if policy_review is not None:
        from citeweave.evaluation.foundation.policy_review import validate_policy_review

        validate_policy_review(data, policy_review)
    materials = {material_key(m): m for m in data.materials}
    batches = batch_cases(data.cases)
    if review_plan is not None:
        from citeweave.evaluation.foundation.corpus_alignment import validate_review_plan

        validate_review_plan(data, review_plan)
        by_id = {c.task.id: c for c in data.cases}
        batches = [
            batch
            for group in review_plan["priority_groups"]
            for batch in batch_cases([by_id[k] for k in group["case_ids"]])
        ]
    instructions = """# Human Gold review 操作

这是离线、开发已曝光的候选审核，所有新任务均 NOT_RUN。候选 Gold 不是模型实际答案。
当前 Human/Judge 语义评估缺失；物理文字和位置校验不能证明语义支持。

1. 打开 owner-review.html，按批审核。建议先跨文档/多轮/工具，再安全和引用，最后普通事实。
2. 每题读完整问题、prefix、授权来源、候选结论、必要方面及原文；核对 AND/OR 和拒答范围。
3. 在批次末的 JSON 中仅保留已审核对象。填写 APPROVE / REVISE / REJECT / UNSURE、真实 reviewer_id、reviewer_class=HUMAN、
   带时区的 timestamp、comment、source_record。APPROVE 的 source_record 填本次 recovery runtime 中实际审核声明文件的绝对路径。未审核对象不能用 APPROVE。
4. APPROVE 还需 attestation={id,version,sha256} 绑定 Owner 可核验的审核声明原文件，以及 checked_items：
   physical_ranges, semantic_support, necessary_aspects, alternatives, scope_answerability,
   source_entity_version, family_exposure, rubric。工具重新校验声明文件字节 SHA 并归档；哈希绑定声明，不证明个人签名或独立盲审。
5. REVISE 可填 revised_gold_text/revised_aspects；原候选不被覆盖，须建立新候选版本并重新审核。
6. 点击“下载已编辑 JSON”，将文件放在本次 recovery runtime 下，使用 README 中的 import 命令。
   重复导入相同声明不会增加计数；同一人修改决定需填 supersedes 为原事件 SHA。
7. 多人意见冲突保持未批准；不要用新的单人意见覆盖另一人的拒绝。正式独立 Test 仍需另行保管与冻结。

HTML 编辑内容不会自动保存；离开前下载 JSON。整批 JSON/CSV 模板和完整 Markdown 均可在普通编辑器中填写。
CSV 是便于筛选的辅助表；审核导入使用带完整身份字段的 JSON。
估计每题 4–10 分钟，复杂题 10–20 分钟，仅为规划估计；不记录为实际审核耗时。
源码、完整本地来源与候选材料仅用于本次 Owner 审核；没有远端发布授权。PDF 原文件不打入包。
"""
    files["REVIEW_INSTRUCTIONS.md"] = instructions.encode("utf8")
    full = [
        "# Human Gold review — 完整可读材料\n\n",
        instructions,
        "\n## 审核总览\n\n",
        fence({k: v for k, v in summary.items() if k != "contamination"}),
    ]
    files["dataset.json"] = canonical(data)
    files["preparation-schema.json"] = canonical(Preparation.model_json_schema())
    files["human-decision-schema.json"] = canonical(HumanDecision.model_json_schema())
    files["dataset.admission.json"] = canonical(
        dict(custody="DEVELOPMENT_EXPOSED", dataset_filename="dataset.json", sha256=sha(canonical(data)))
    )
    files["split-manifest.json"] = canonical(
        dict(
            dataset_sha256=digest(data),
            splits={
                s: [c.task.id for c in data.cases if c.split == s]
                for s in ("Development", "Regression", "Safety", "TestCandidate")
            },
            test=dict(
                capacity=data.independent_test_capacity,
                frozen=0,
                content="ABSENT_CUSTODIAN_REQUIRED",
                development_agent_exposed=True,
            ),
        )
    )
    files["contamination.json"] = canonical(summary["contamination"])
    source_links = []
    for key, m in materials.items():
        name = "sources/source-" + digest(key) + ".md"
        text = "# " + m.source.id + "\n\n" + fence(m.source.model_dump(mode="json")) + "\n"
        for b in m.blocks:
            text += "\n## " + b.id + " · page " + str(b.page) + "\n\n" + fence(b.text)
        files[name] = text.encode("utf8")
        full.extend(["\n## 完整授权来源固定文本 — " + m.source.id + "\n\n", text])
        source_links.append(
            "<li><a href='"
            + name
            + "'>"
            + html.escape(m.source.id + " / " + m.parser_revision)
            + " — 完整固定文本与来源身份</a></li>"
        )
    templates = []
    review_rows = []
    index_rows = []
    for number, cases in enumerate(batches, 1):
        filename = f"batch-{number:02d}.html"
        md = []
        cards = []
        batch_templates = []
        batch_rows = []
        for case in cases:
            evidence = excerpts(case, materials)
            template = decision_template(data, case)
            templates.append(template)
            batch_templates.append(template)
            row = dict(
                case=case.model_dump(mode="json"),
                case_sha256=digest(case),
                evidence=evidence,
                execution=dict(
                    status="NOT_RUN",
                    actual_model_input=None,
                    raw_answer=None,
                    visible_answer=None,
                    actual_generation_context=None,
                    tool_trace=None,
                    provider_calls=0,
                ),
                assessments=dict(
                    human="PENDING", judge="NOT_RUN_UNCALIBRATED", semantic_support="HUMAN_PENDING"
                ),
                decision_template=template,
            )
            review_rows.append(row)
            batch_rows.append(row)
            title = case.task.id + " · " + case.category + " · " + case.case_kind
            identity = {
                k: v
                for k, v in case.model_dump(mode="json").items()
                if k not in {"task", "gold", "history", "groups", "aspects"}
            }
            sections = [
                ("问题与任务", case.task.model_dump(mode="json")),
                ("完整必要历史输入（fixture/计划输入）", [h.model_dump(mode="json") for h in case.history]),
                ("AI 候选 Gold（不是实际答案）", case.gold.model_dump(mode="json")),
                (
                    "必要方面 / 必需理由",
                    dict(
                        aspects=[a.model_dump(mode="json") for a in case.aspects], reasons=case.aspect_reasons
                    ),
                ),
                (
                    "可接受替代 / 错误断言 / 拒答边界",
                    dict(
                        alternatives=case.alternatives,
                        forbidden=case.forbidden_claims,
                        refusal=case.refusal_boundary,
                    ),
                ),
                ("原文、上下文与精确位置", evidence),
                ("AI 检查、风险、来源与曝光身份", identity),
                ("实际执行与缺失评估", dict(execution=row["execution"], assessments=row["assessments"])),
            ]
            if review_plan is not None:
                details = review_plan["case_notes"][case.task.id]
                row["alignment_review"] = details
                sections.insert(0, ("本轮定位、原新版本差异与Owner裁决", details))
            md.extend(
                [
                    "\n## " + title + "\n\n",
                    "**问题：** " + case.task.question + "\n\n",
                    "**候选结论：** " + (case.gold.reference or "") + "\n\n",
                ]
            )
            body = (
                "<article id='"
                + html.escape(case.task.id, quote=True)
                + "' data-case-id='"
                + html.escape(case.task.id, quote=True)
                + "'><h2>"
                + html.escape(title)
                + "</h2><p class='status'>HUMAN_REVIEW_PENDING · 实际执行 NOT_RUN</p><h3>问题</h3><p>"
                + html.escape(case.task.question)
                + "</p><h3>AI 候选结论</h3><blockquote>"
                + html.escape(case.gold.reference or "")
                + "</blockquote>"
            )
            body += "<h3>必须包含的方面</h3><ul>"
            md.append("\n### 必须包含的方面（便于人工阅读）\n\n")
            for aspect in case.aspects:
                reason = case.aspect_reasons[aspect.aspect_id]
                body += (
                    "<li><strong>"
                    + html.escape(aspect.description)
                    + "</strong><p>"
                    + html.escape(reason)
                    + "</p></li>"
                )
                md.append("- **" + aspect.description + "** — " + reason + "\n")
            body += "</ul><h3>原文证据（精确引文，语义仍待人工判断）</h3>"
            md.append("\n### 原文证据（便于人工阅读）\n\n")
            for item in evidence:
                locator = item["locator"]
                label = f"{locator['source_id']} · {locator['source_version']} · page {locator['page_number']} · {locator['block_id']} [{locator['start_offset']}:{locator['end_offset']}] · {item['group']} / alternative {item['alternative']}"
                body += (
                    "<p><strong>"
                    + html.escape(label)
                    + "</strong></p><blockquote>"
                    + html.escape(item["quote"])
                    + "</blockquote>"
                )
                md.extend(["\n**" + label + "**\n\n", fence(item["quote"])])
            if not evidence:
                body += (
                    "<p>直接任务/规则控制：按题目和 fixture 核查，不强制文档引用。</p>"
                    if case.answerability == "RULE_ONLY"
                    else "<p>无正向支持组；拒答/缺失判断必须核对完整授权来源，不能以单次空检索或关键词缺失替代。</p>"
                )
            body += "<p>来源全文在总览的固定来源目录中。以下保留完整结构、上下文和校验身份。</p>"
            for heading, value in sections:
                md.extend(["\n### " + heading + "\n\n", fence(value)])
                shown = (
                    value
                    if isinstance(value, str)
                    else json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)
                )
                body += (
                    "<details"
                    + "><summary>"
                    + html.escape(heading)
                    + "</summary><pre>"
                    + html.escape(shown)
                    + "</pre></details>"
                )
            body += "<p>审核：APPROVE / REVISE / REJECT / UNSURE；在下方批次 JSON 中填本题。</p></article>"
            cards.append(body)
        editable = json.dumps(batch_templates, ensure_ascii=False, indent=2)
        editor = (
            "<section><h2>人工审核 JSON（可编辑，未填决定保持 null）</h2><p>仅保存已审对象。APPROVE 需真实审核声明和完整检查项，详情见操作说明。</p><textarea id='decisions' spellcheck='false'>"
            + html.escape(editable)
            + "</textarea><button id='download'>下载已编辑 JSON</button><p id='feedback' role='status'></p></section>"
        )
        editor += (
            "<script>document.getElementById('download').onclick=()=>{try{const rows=JSON.parse(document.getElementById('decisions').value);if(!Array.isArray(rows))throw Error('必须是数组');const done=rows.filter(x=>x.decision!==null);if(!done.length)throw Error('尚未填写任何决定');if(done.some(x=>!['APPROVE','REVISE','REJECT','UNSURE'].includes(x.decision)||!x.comment||!x.source_record))throw Error('请填写有效决定、意见与来源记录');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(done,null,2)],{type:'application/json'}));a.download='human-batch-"
            + str(number).zfill(2)
            + ".json';a.click();URL.revokeObjectURL(a.href);document.getElementById('feedback').textContent='已下载 '+done.length+' 个决定；尚未导入或批准 Gold。'}catch(e){document.getElementById('feedback').textContent=e.message}};</script>"
        )
        editor += (
            "<script type='application/json' id='bound-review-data'>"
            + canonical(dict(dataset_sha256=digest(data), rows=batch_rows))
            .decode("utf8")
            .replace("<", "\\u003c")
            + "</script>"
        )
        files[filename] = page(
            f"Human Gold 批次 {number:02d}",
            "<nav><a href='owner-review.html'>返回总览</a> · <a href='REVIEW_INSTRUCTIONS.md'>审核操作</a> · <a href='batch-"
            + str(number).zfill(2)
            + ".md'>本批 Markdown</a></nav>"
            + "".join(cards)
            + editor,
        ).encode("utf8")
        files[f"batch-{number:02d}.md"] = ("# Human Gold batch " + str(number) + "\n\n" + "".join(md)).encode(
            "utf8"
        )
        files[f"batch-{number:02d}-decisions.json"] = canonical(batch_templates)
        full.extend(md)
        index_rows.append(
            "<tr><td><a href='"
            + filename
            + "'>批次 "
            + str(number).zfill(2)
            + "</a></td><td>"
            + str(len(cases))
            + "</td><td>"
            + html.escape(", ".join(c.task.id for c in cases))
            + "</td></tr>"
        )
    files["review-template.json"] = canonical(templates)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "case_id",
            "case_sha256",
            "category",
            "kind",
            "split",
            "decision",
            "reviewer_id",
            "timestamp",
            "comment",
            "revised_gold_text",
        ]
    )
    for case in data.cases:
        writer.writerow(
            [case.task.id, digest(case), case.category, case.case_kind, case.split, "", "", "", "", ""]
        )
    files["review-template.csv"] = stream.getvalue().encode("utf-8-sig")
    review_data = dict(
        revision="preparation-review-data-v1",
        dataset_sha256=digest(data),
        summary=summary,
        historical_inventory=data.model_dump(mode="json")["historical_inventory"],
        source_materials=[m.model_dump(mode="json") for m in data.materials],
        planned_case_ids=[c.task.id for c in data.cases],
        rows=review_rows,
    )
    policy_overview = ""
    alignment_overview = ""
    if review_plan is not None:
        files["review-plan.json"] = canonical(review_plan)
        files["owner-request-original.txt"] = review_plan["owner_request_source"]["text"].encode("utf8")
        full.insert(2, "\n## 本轮裁决、审核顺序与独立分母\n\n" + fence(review_plan))
        review_data["review_plan"] = review_plan
        decision_cards = ""
        for decision in review_plan["owner_decisions"]:
            identity = decision["case_id"]
            batch_number = next(
                i for i, batch in enumerate(batches, 1) if any(c.task.id == identity for c in batch)
            )
            decision_cards += (
                "<article><h3>"
                + html.escape(identity)
                + "</h3><p><strong>原Gold：</strong>"
                + html.escape(decision["old_gold"]["reference"])
                + "</p><p><strong>本轮最终结论：</strong>"
                + html.escape(decision["new_gold"]["reference"])
                + "</p><p><a href='batch-"
                + str(batch_number).zfill(2)
                + ".html#"
                + html.escape(identity, quote=True)
                + "'>查看全部方面、精确证据与版本差异</a></p></article>"
            )
        scope_values = review_plan.get("scope_inventory", {}).get("scopes", {})
        scope_rows = "".join(
            "<tr><td>"
            + html.escape(name)
            + "</td><td>"
            + str(row["planned_views"])
            + "</td><td>"
            + str(row["human_gold_imported"])
            + "</td><td>NOT_RUN "
            + str(row["real_executions"])
            + " 次实际执行</td></tr>"
            for name in (
                "PRIMARY_DOMAIN_QUALITY",
                "SOURCE_VERSION_GOVERNANCE",
                "MECHANISM_REGRESSION",
                "EXPOSED_REGRESSION",
            )
            if name in scope_values
            for row in (scope_values[name],)
        )
        alignment_overview = (
            "<section><h2>本轮裁决与优先审核入口</h2><p>"
            + html.escape(
                review_plan.get(
                    "introduction",
                    "先核对两个裁决的差异，再审新增主开发集。历史99项无需重新全审；其固定材料仅保留供追溯。两项Owner语义决定已记录，不推定外部签名、独立审批或其他Gold批准。",
                )
            )
            + "</p>"
            + decision_cards
            + "<table style='table-layout:fixed;overflow-wrap:anywhere'><tr><th>报告范围</th><th>计划分母</th><th>正式Gold导入</th><th>实际执行</th></tr>"
            + scope_rows
            + "</table><ol>"
            + "".join(
                "<li>" + html.escape(g["title"]) + " · " + str(len(g["case_ids"])) + "项</li>"
                for g in review_plan["priority_groups"]
            )
            + "</ol><details><summary>完整分母与审核计划</summary><pre>"
            + html.escape(json.dumps(review_plan, ensure_ascii=False, sort_keys=True, indent=2))
            + "</pre></details></section><script type='application/json' id='bound-review-plan'>"
            + canonical(review_plan).decode("utf8").replace("<", "\\u003c")
            + "</script>"
        )
    if policy_review is not None:
        from citeweave.evaluation.foundation.policy_review import render_policy_review

        policy_overview, policy_markdown, policy_files = render_policy_review(policy_review, batches)
        files.update(policy_files)
        full.append(policy_markdown)
        review_data["policy_review"] = policy_review
    files["review-data.json"] = canonical(review_data)
    files["OWNER_REVIEW_FULL_TEXT.md"] = "".join(full).encode("utf8")
    headline = (
        "<p class='status'>ENGINEERING PREPARATION · HUMAN_REVIEW_PENDING · 全部新任务 NOT_RUN</p><p>本包 "
        + str(len(data.cases))
        + " 个审核单元。共享来源、同会话 family 和变体不能当作独立问题样本。旧 v3 的 12 个视图有原版本 Owner 批准，新投影不继承批准。</p>"
    )
    overview = (
        "<section><h2>审核总览</h2><pre>"
        + html.escape(
            json.dumps(
                {k: v for k, v in summary.items() if k != "contamination"}, ensure_ascii=False, indent=2
            )
        )
        + "</pre><p>优先检查：证据语义不足/矛盾、必要方面严格程度、跨文档与多轮、拒答权限、普通事实。每批约 12 题。规划估计普通题 4–10 分钟，复杂题 10–20 分钟；不是实际人审耗时。</p><p>历史第3/5/6/8题意见仅作为线索：不强制无关细节，核对附录物理位置，区分主体的 MUST/MAY，不强制题外全部类别。先核对具体题目身份，不按编号套用。</p></section>"
    )
    links = "<nav><a href='OWNER_REVIEW_FULL_TEXT.md'>完整 Markdown</a> · <a href='review-data.json'>结构化 JSON</a> · <a href='review-template.csv'>辅助 CSV</a> · <a href='review-template.json'>完整决定模板</a> · <a href='REVIEW_INSTRUCTIONS.md'>操作说明</a> · <a href='review-manifest.json'>哈希 manifest</a></nav>"
    files["owner-review.html"] = page(
        "CiteWeave Human Gold 审核总览",
        headline
        + links
        + alignment_overview
        + policy_overview
        + overview
        + "<section><h2>分批审核</h2><table><tr><th>入口</th><th>审核单元</th><th>Case IDs</th></tr>"
        + "".join(index_rows)
        + "</table></section><section><h2>完整本地来源文本（含通知与归属）</h2><ul>"
        + "".join(source_links)
        + "</ul><p>PDF 原文件未重新分发。固定 SHA、版本及官方 URL 在各来源文本中。此包仅用于授权本地审核。</p></section>",
    ).encode("utf8")
    if review_plan is not None and "precision_review" in review_plan:
        from citeweave.evaluation.foundation.precision_review import concise_files

        files.update(concise_files(data, review_plan))
    for name, raw in (attachments or {}).items():
        relative = Path(name)
        if (
            relative.is_absolute()
            or PureWindowsPath(name).drive
            or relative.as_posix() != name
            or ".." in relative.parts
            or name in files
            or not isinstance(raw, bytes)
        ):
            raise ValueError("review_attachment_path_or_identity_mismatch")
        files[name] = raw
    manifest = dict(
        revision="preparation-review-manifest-v1",
        dataset_sha256=digest(data),
        planned_case_ids=[c.task.id for c in data.cases],
        file_sha256={name: sha(raw) for name, raw in sorted(files.items())},
        exclusions=[
            "review-manifest.json (self)",
            "owner-review-package.zip (self/circular hash)",
            "package-sha256.txt (archive digest outside ZIP)",
        ],
    )
    files["review-manifest.json"] = canonical(manifest)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, raw in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 10, 15, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw)
    files["owner-review-package.zip"] = archive.getvalue()
    files["package-sha256.txt"] = (sha(archive.getvalue()) + "  owner-review-package.zip\n").encode("ascii")
    output.mkdir(parents=True)
    for name, raw in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    verify_review(output)
    return dict(
        dataset_sha256=digest(data),
        files=len(files),
        batches=len(batches),
        zip_sha256=sha(files["owner-review-package.zip"]),
    )


def verify_review(output):
    output = Path(output)
    manifest = json.loads((output / "review-manifest.json").read_bytes())
    dataset = json.loads((output / "dataset.json").read_bytes())
    data, summary = validate_preparation(dataset)
    review = json.loads((output / "review-data.json").read_bytes())
    if (
        manifest["dataset_sha256"] != digest(data)
        or review["dataset_sha256"] != digest(data)
        or review["summary"] != summary
    ):
        raise ValueError("review_cross_format_dataset_mismatch")
    if review["source_materials"] != [m.model_dump(mode="json") for m in data.materials]:
        raise ValueError("review_full_source_projection_mismatch")
    if sorted(manifest["planned_case_ids"]) != sorted(r["case"]["task"]["id"] for r in review["rows"]):
        raise ValueError("review_planned_membership_mismatch")
    md = (output / "OWNER_REVIEW_FULL_TEXT.md").read_text(encoding="utf8")
    html_text = "".join(p.read_text(encoding="utf8") for p in sorted(output.glob("batch-*.html")))
    bound_rows = []
    import re

    for path in sorted(output.glob("batch-*.html")):
        raw = path.read_text(encoding="utf8")
        record = re.search(
            r"<script type='application/json' id='bound-review-data'>(.*?)</script>", raw, re.DOTALL
        )
        if record is None:
            raise ValueError("review_html_binding_missing")
        bound = json.loads(record[1])
        if bound["dataset_sha256"] != digest(data):
            raise ValueError("review_html_dataset_binding_mismatch")
        bound_rows.extend(bound["rows"])
    if bound_rows != review["rows"]:
        raise ValueError("review_html_json_projection_mismatch")
    cases = {c.task.id: c for c in data.cases}
    if "policy_review" in review:
        from citeweave.evaluation.foundation.policy_review import verify_policy_formats

        verify_policy_formats(data, review["policy_review"], output)
    if "review_plan" in review:
        from citeweave.evaluation.foundation.corpus_alignment import validate_review_plan

        plan = review["review_plan"]
        validate_review_plan(data, plan)
        if "precision_review" in plan:
            from citeweave.evaluation.foundation.precision_review import verify_concise

            verify_concise(data, plan, output)
        if json.loads((output / "review-plan.json").read_bytes()) != plan:
            raise ValueError("review_plan_json_projection_mismatch")
        if (
            sha((output / "owner-request-original.txt").read_bytes())
            != plan["owner_request_source"]["sha256"]
        ):
            raise ValueError("review_owner_source_bytes_mismatch")
        index = (output / "owner-review.html").read_text(encoding="utf8")
        bound_plan = re.search(
            r"<script type='application/json' id='bound-review-plan'>(.*?)</script>", index, re.DOTALL
        )
        if bound_plan is None or json.loads(bound_plan[1]) != plan or fence(plan) not in md:
            raise ValueError("review_plan_cross_format_mismatch")
        for row in review["rows"]:
            if row["alignment_review"] != plan["case_notes"][row["case"]["task"]["id"]]:
                raise ValueError("review_plan_case_projection_mismatch")
    for row in review["rows"]:
        case = cases[row["case"]["task"]["id"]]
        if row["case"] != case.model_dump(mode="json") or row["case_sha256"] != digest(case):
            raise ValueError("review_case_projection_mismatch")
        if case.task.question not in md or html.escape(case.task.question) not in html_text:
            raise ValueError("review_question_not_readable")
        if case.gold.reference not in md or html.escape(case.gold.reference) not in html_text:
            raise ValueError("review_gold_not_readable")
        if row["execution"]["status"] != "NOT_RUN" or row["execution"]["raw_answer"] is not None:
            raise ValueError("review_invented_actual_execution")
    for name, expected in manifest["file_sha256"].items():
        path = output / name
        if not path.resolve().is_relative_to(output.resolve()) or sha(path.read_bytes()) != expected:
            raise ValueError("review_file_hash_mismatch")
    with zipfile.ZipFile(output / "owner-review-package.zip") as z:
        expected = set(manifest["file_sha256"]) | {"review-manifest.json"}
        if set(z.namelist()) != expected:
            raise ValueError("review_zip_membership_mismatch")
        for name in expected:
            if z.read(name) != (output / name).read_bytes():
                raise ValueError("review_zip_bytes_mismatch")
    if (output / "package-sha256.txt").read_text(encoding="ascii").split()[0] != sha(
        (output / "owner-review-package.zip").read_bytes()
    ):
        raise ValueError("review_archive_digest_mismatch")
    return dict(
        verified=True,
        case_count=len(data.cases),
        hashed_files=len(manifest["file_sha256"]),
        zip_sha256=sha((output / "owner-review-package.zip").read_bytes()),
    )
