"""One receipt-bound data model produces all portable Owner review formats."""

import hashlib
import html
import io
import json
import re
import zipfile
from pathlib import PurePosixPath
from urllib.parse import quote

from citeweave.evaluation.foundation.contracts import canonical

FILES = (
    "owner-review.html",
    "OWNER_REVIEW_FULL_TEXT.md",
    "review-data.json",
    "review-manifest.json",
    "owner-review-package.zip",
)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def pointer(value, path):
    if path == "":
        return value
    if not path.startswith("/"):
        raise ValueError("review_pointer_invalid")
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def check(data, receipts):
    if data.get("revision") != "portable-owner-review-v1" or not data.get("tasks"):
        raise ValueError("review_data_invalid")
    keys = [t["key"] for t in data["tasks"]]
    if len(keys) != len(set(keys)) or set(keys) != set(data["planned_task_keys"]):
        raise ValueError("review_task_denominator_mismatch")
    for name in receipts:
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or not name.startswith("receipts/")
        ):
            raise ValueError("review_portable_receipt_path_required")
    for task in data["tasks"]:
        identity = task.get("identity_binding")
        if identity:
            raw = receipts[identity["receipt"]]
            record = json.loads(raw)
            if (
                pointer(record, identity["receipt_task_pointer"]) != task["identity"]["task_id"]
                or identity["task_id"] != task["identity"]["task_id"]
            ):
                raise ValueError("review_task_identity_conflict")
            if task["identity"]["receipt"] != identity["receipt"] or task["identity"][
                "receipt_sha256"
            ] != sha(raw):
                raise ValueError("review_execution_receipt_conflict")
            arm = identity.get("arm")
            if arm and (
                task["identity"].get("arm") != arm
                or not identity["receipt"].startswith("receipts/" + arm + "/")
            ):
                raise ValueError("review_arm_identity_conflict")
            if (
                identity.get("receipt_execution_pointer")
                and pointer(record, identity["receipt_execution_pointer"]) != task["identity"]["execution_id"]
            ):
                raise ValueError("review_execution_identity_conflict")
            # Agent context projection must reproduce the actual bound model requests.
            if task["agent_trace"]:
                contexts = [
                    e["body"]["messages"] for e in task["agent_trace"] if e["kind"] == "model_request"
                ]
                if contexts != task["actual_generation_context"]:
                    raise ValueError("review_agent_context_projection_conflict")
        for section in (
            "identity",
            "actual_input",
            "raw_answer",
            "visible_answer",
            "actual_generation_context",
            "evaluation",
            "agent_trace",
            "before_after",
            "bindings",
        ):
            if section not in task:
                raise ValueError("review_section_missing")
        # Human and calibrated Judge assessments must remain absent until actual
        # imports exist. This exporter does not implement an approval importer.
        for method in ("Human Reviewed", "Calibrated Judge", "Owner Development Review"):
            if task["evaluation"].get(method) != "PENDING":
                raise ValueError("review_unattested_label")
        bound = set()
        for binding in task["bindings"]:
            receipt = receipts[binding["receipt"]]
            if sha(receipt) != binding["sha256"]:
                raise ValueError("review_receipt_hash_conflict")
            actual = pointer(json.loads(receipt), binding["receipt_pointer"])
            displayed = pointer(task, binding["task_pointer"])
            if actual != displayed:
                raise ValueError("review_actual_content_conflict")
            if isinstance(actual, str) and actual.encode("utf8") != displayed.encode("utf8"):
                raise ValueError("review_output_bytes_conflict")
            bound.add(binding["task_pointer"])
        for field in ("raw_answer", "visible_answer"):
            if task[field] is not None and "/" + field not in bound:
                raise ValueError("review_answer_binding_required")
        if task["actual_generation_context"] and "/actual_generation_context" not in bound:
            raise ValueError("review_context_binding_required")
        if task["agent_trace"] and "/agent_trace" not in bound:
            raise ValueError("review_agent_trace_binding_required")
    return keys


def block(value):
    text = (
        value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
    )
    fence = "`" * max(3, 1 + max((len(m.group()) for m in re.finditer(r"`+", text)), default=0))
    return fence + "\n" + text + "\n" + fence + "\n"


def build(data, receipts):
    keys = check(data, receipts)
    parts = ["# Owner complete execution review\n\n", block(data["summary"])]
    titles = {
        "identity": "A. Identity",
        "actual_input": "B. Actual Input",
        "raw_answer": "C1. Raw Model Answer",
        "visible_answer": "C2. Actual User Answer",
        "actual_generation_context": "D. Actual Generation Context",
        "evaluation": "E. Evaluation",
        "agent_trace": "F. Actual Agent Trace",
        "before_after": "G. Before / After",
    }
    cards = []
    for task in data["tasks"]:
        parts.append("\n<!-- review-task:" + sha(task["key"].encode()) + " -->\n## " + task["key"] + "\n\n")
        sections = []
        for field, title in titles.items():
            value = task[field]
            parts.extend(["\n### " + title + "\n\n", block(value)])
            shown = (
                value
                if isinstance(value, str)
                else json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
            )
            content = "<pre>" + html.escape(shown) + "</pre>"
            sections.append(
                "<h3>" + html.escape(title) + "</h3>" + content
                if field in {"raw_answer", "visible_answer"}
                else "<details><summary>"
                + html.escape(title)
                + " · 完整内容</summary>"
                + content
                + "</details>"
            )
        anchor = "task-" + sha(task["key"].encode())[:16]
        question = task["actual_input"].get("question", task["actual_input"].get("goal"))
        cards.append(
            "<article data-task-key='"
            + html.escape(task["key"], quote=True)
            + "' id='"
            + anchor
            + "'><h2>"
            + html.escape(task["key"])
            + "</h2><p>状态："
            + html.escape(str(task["identity"].get("status")))
            + "</p>"
            + ("<pre>" + html.escape(question) + "</pre>" if question else "")
            + "".join(sections)
            + "</article>"
        )
    parts.append("\n## 完整收据与报告索引\n\n")
    parts.extend(f"- [{name}]({quote(name, safe='/')})\n" for name in sorted(receipts))
    receipt_links = (
        "<details><summary>完整收据与报告索引</summary><ul>"
        + "".join(
            "<li><a href='" + quote(name, safe="/") + "'>" + html.escape(name) + "</a></li>"
            for name in sorted(receipts)
        )
        + "</ul></details>"
    )
    data_bytes = canonical(data)
    body = (
        "<!doctype html><html lang='zh'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>Owner complete execution review</title><style>body{max-width:1100px;margin:32px auto;font:16px system-ui;padding:16px;color:#203b34}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f5f6;padding:16px;max-height:560px;overflow:auto}article{border-top:2px solid #aaa;margin-top:36px}a{margin-right:20px}details{margin:14px 0}summary{cursor:pointer;font-weight:600}li{margin:9px 0}</style>"
        "<h1>完整执行审核</h1><p>全部计划状态与原始内容；Human 标签未填写，Judge 未校准。</p>"
        "<nav><a href='OWNER_REVIEW_FULL_TEXT.md'>完整 Markdown</a><a href='review-data.json'>结构化 JSON</a><a href='review-manifest.json'>Manifest</a></nav>"
        "<h2>全部计划任务</h2><ol>"
        + "".join(
            "<li><a href='#task-"
            + sha(t["key"].encode())[:16]
            + "'>"
            + html.escape(t["key"])
            + "</a> · "
            + html.escape(str(t["identity"].get("status")))
            + "</li>"
            for t in data["tasks"]
        )
        + "</ol><details><summary>完整实验身份、预算与来源许可</summary><pre>"
        + html.escape(json.dumps(data["summary"], ensure_ascii=False, indent=2))
        + "</pre></details>"
        + receipt_links
        + "".join(cards)
        + "<script type='application/json' id='review-data'>"
        + data_bytes.decode("utf8").replace("<", "\\u003c")
        + "</script></html>"
    ).encode("utf8")
    outputs = {FILES[0]: body, FILES[1]: "".join(parts).encode("utf8"), FILES[2]: data_bytes, **receipts}
    manifest = dict(
        revision="portable-review-manifest-v1",
        task_keys=keys,
        full_text_untruncated=True,
        files={name: dict(bytes=len(value), sha256=sha(value)) for name, value in sorted(outputs.items())},
        sharing="Local authorized technical receipts; no credentials; preserve third-party notices",
        zip_self_hash="Excluded to avoid circular hashing; verify all included files against this manifest",
    )
    outputs[FILES[3]] = canonical(manifest)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, value in sorted(outputs.items()):
            item = zipfile.ZipInfo(name, date_time=(2026, 10, 11, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(item, value)
    outputs[FILES[4]] = buffer.getvalue()
    verify(outputs)
    return outputs


def verify(outputs):
    manifest, data = json.loads(outputs[FILES[3]]), json.loads(outputs[FILES[2]])
    receipts = {k: v for k, v in outputs.items() if k.startswith("receipts/")}
    keys = check(data, receipts)
    if manifest["task_keys"] != keys:
        raise ValueError("review_manifest_denominator")
    for name, expected in manifest["files"].items():
        if len(outputs[name]) != expected["bytes"] or sha(outputs[name]) != expected["sha256"]:
            raise ValueError("review_manifest_hash_conflict")
    html_text, md = outputs[FILES[0]].decode("utf8"), outputs[FILES[1]].decode("utf8")
    embedded = html_text.split("id='review-data'>", 1)[1].split("</script>", 1)[0]
    if json.loads(embedded) != data:
        raise ValueError("review_html_data_conflict")
    if html_text.count("<article data-task-key=") != len(keys) or any(
        md.count("<!-- review-task:" + sha(k.encode()) + " -->") != 1 for k in keys
    ):
        raise ValueError("review_format_denominator")
    for task in data["tasks"]:
        for field in ("raw_answer", "visible_answer"):
            if task[field] is not None and task[field] not in md:
                raise ValueError("review_markdown_output_missing")
    with zipfile.ZipFile(io.BytesIO(outputs[FILES[4]])) as archive:
        expected = set(outputs) - {FILES[4]}
        if set(archive.namelist()) != expected or any(archive.read(n) != outputs[n] for n in expected):
            raise ValueError("review_zip_content_conflict")
    return dict(tasks=len(keys), hashes_verified=len(manifest["files"]), portable=True, full_text=True)
