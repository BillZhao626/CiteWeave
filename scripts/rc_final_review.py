"""Full and Lite same-execution reviews; prior paid receipts are never rewritten."""

import copy
import json
import re
import zipfile

from rc_finalization import OLD, RUN, Store, load, sha, verify_history

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.portable_review import FILES, build, verify
from citeweave.settings import ROOT


def metadata_provenance(field, value, version, results, cited_quote):
    observed = [
        r["data"].get(field)
        for r in results
        if r["tool"] == "get_document_metadata"
        and r["status"] == "OK"
        and r["data"].get("document_version_id") == version
    ]
    return dict(
        field=field,
        value=value,
        document_version_id=version,
        context_metadata_verified=value in observed,
        cited_quote=cited_quote,
        cited_text_support="NOT_ASSESSED_BY_METADATA_MATCH",
        human_verdict=None,
        method="DEVELOPMENT_PROVENANCE_RULE_NOT_SEMANTIC_SCORE",
    )


def package(name, lite):
    output = RUN / name
    if output.exists():
        raise ValueError("fresh_final_review_required")
    old = OLD / "view-03"
    original = load(old / FILES[2])
    tasks = copy.deepcopy(original["tasks"])
    tasks.sort(key=lambda t: (t["visible_answer"] is None, t["key"]))
    receipts = {}
    for task in tasks:
        names = {task["identity"]["receipt"], *(b["receipt"] for b in task["bindings"])}
        for receipt in names:
            receipts[receipt] = (old / receipt).read_bytes()
    relation = dict(
        original_review_data_sha256=sha(old / FILES[2]),
        original_manifest_sha256=sha(old / FILES[3]),
        original_zip_sha256=sha(old / FILES[4]),
        execution_identities=[t["identity"] for t in tasks],
        original_package="rc-20261012/view-03/owner-review-package.zip retained immutable locally",
        lite="Exact six slots, all actual inputs/finals/contexts/tool traces. Only bulky ancillary engineering diagnostics omitted.",
        historical_verification=verify_history(),
    )
    receipts["receipts/original-full-manifest.json"] = (old / FILES[3]).read_bytes()
    receipts["receipts/same-execution-relation.json"] = canonical(relation)
    accepted = next(t for t in tasks if t["visible_answer"])
    raw = load(OLD / "actual-repair-two-source/agent-repair-two-source.json")["view"]
    metadata = [e["result"] for e in raw["trace"] if e["kind"] == "tool_result"]
    facts = [
        metadata_provenance(
            "pages",
            3,
            raw["request"]["scope"]["version_ids"][0],
            metadata,
            next(c["span"]["quote"] for c in raw["citations"] if c["label"] == "E1"),
        )
    ]
    receipts["receipts/citation-metadata-development.json"] = canonical(facts)
    checklist = [
        "# Owner Review Lite — 可见答案优先",
        "",
        "PRODUCT_SCOPE_APPROVED；以下答案Human审核仍PENDING。无需重新批准普通工程。",
        "本轮Provider/Judge调用0；复核的是既有RC实际执行。",
        "",
        "## 实际可见答案（逐字原样）",
        "",
        accepted["visible_answer"],
        "",
        "## 对应必要证据与边界",
        "",
        "RFC2119 MUST/REQUIRED/SHALL 强度：E2+E3正文；原始offset/page/quote核验与实际上下文见同包任务。",
        "版本与总页数来自实际metadata工具；[E1]正文不直接表达pages=3。不能把metadata匹配当作cited-span支持。",
        "该问题是否可接受需实际Owner答案审核；本材料不代填标签。",
        "",
        "## 所有六槽状态",
        "",
        *[
            f"- {t['key']}: {t['identity']['status']}；visible final {'AVAILABLE' if t['visible_answer'] else 'MISSING'}"
            for t in tasks
        ],
        "",
        "失败草稿完整保留在全文/JSON/Trace，未改成最终答案。两个NOT_RUN不计通过。",
        "",
        "## 审核清单（未填写）",
        "",
        "- [ ] Normative strength、必要条件与机构/版本适用正确。",
        "- [ ] Exact quote、offset、物理页码与来源授权正确。",
        "- [ ] 每项事实区分actual context支持与cited-span支持。",
        "- [ ] 不把协议通过、局部回答或合成Provider回归当通用质量证明。",
        "- [ ] Human reviewer/time/independence/exposure/verdict真实填写；当前均PENDING。",
        "",
        "原完整包哈希和实际execution identity见same-execution-relation.json。原完整取证包仍保留；Lite不包含完整集成/性能raw诊断。",
    ]
    receipts["receipts/OWNER_CHECKLIST.md"] = ("\n".join(checklist) + "\n").encode("utf8")
    for doc in (
        "V03_BOUNDED_RC_CONTRACT.md",
        "V03_RC_RELEASE_NOTES.md",
        "V03_RC_FINALIZATION.md",
        "V04_M0_M1_HANDOFF.md",
        "V03_RC_FINAL_STATE.json",
    ):
        receipts["receipts/docs/" + doc] = (ROOT / "docs" / doc).read_bytes()
    if not lite:
        for pattern in (
            "*.json",
            "*.log",
            "ci-*/*.json",
            "ci-*/*.log",
            "ci-*/*/*.xml",
            "ci-*/*/result.json",
            "ci-*/*/resource-final.json",
            "ci-*/*/*.json",
            "ci-*/*/*/*.json",
            "m1-baseline/*.json",
            "m1-services/resource-*.json",
            "m1-services/model-health.json",
            "build/*.json",
            "build-final/*.json",
            "smoke-01/*.json",
        ):
            for path in sorted(RUN.glob(pattern)):
                if path.is_file() and not any(
                    v in path.name for v in ("private", "test-admin", "model.stdout", "model.stderr")
                ):
                    receipts["receipts/new/" + path.relative_to(RUN).as_posix()] = path.read_bytes()
        gates = ROOT / ".runtime/evaluation/e3/rc-finalization-gates-02"
        for path in gates.glob("*"):
            if path.is_file():
                receipts["receipts/new/final-gates/" + path.name] = path.read_bytes()
        for path in (RUN / "m1-services").glob("*.json"):
            if not any(x in path.name for x in ("private", "admin")):
                receipts["receipts/new/m1-services/" + path.name] = path.read_bytes()
    pending = [key for key in receipts if key.startswith("receipts/docs/") and key.endswith(".md")]
    while pending:
        key = pending.pop()
        path = ROOT / key.removeprefix("receipts/")
        for link in re.findall(r"\]\(([^)]+)\)", receipts[key].decode("utf8")):
            if "://" not in link and not link.startswith("#"):
                target = (path.parent / link.split("#")[0]).resolve()
                assert target.is_relative_to(ROOT) and target.is_file()
                relative = target.relative_to(ROOT).as_posix()
                assert relative.startswith(("docs/", "contracts/"))
                receipt = "receipts/" + relative
                if receipt not in receipts:
                    receipts[receipt] = target.read_bytes()
                    if receipt.endswith(".md"):
                        pending.append(receipt)
    summary = dict(
        kind="REVIEW_LITE" if lite else "FULL_FINALIZATION",
        product_scope="PRODUCT_SCOPE_APPROVED",
        release="RELEASE_NOT_AUTHORIZED",
        original_actual_metrics=original["summary"]["actual_metrics"],
        human_labels=0,
        judge_calls=0,
        new_paid_calls=0,
        task_denominator=6,
        same_execution_relation=relation,
        owner_checklist="receipts/OWNER_CHECKLIST.md",
        finalization=load(ROOT / "docs/V03_RC_FINAL_STATE.json"),
        missing="Human answer review/Judge calibration PENDING; remote CI NOT_VERIFIED",
    )
    data = dict(
        revision="portable-owner-review-v1",
        tasks=tasks,
        planned_task_keys=[t["key"] for t in tasks],
        summary=summary,
    )
    outputs = build(data, receipts)
    assert outputs == build(data, receipts)
    for file, payload in outputs.items():
        path = output / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    result = verify(outputs)
    Store(output).write(
        "verification", dict(**result, bytes_zip=len(outputs[FILES[4]]), same_executions=True)
    )
    extracted = RUN / (name + "-extracted")
    assert not extracted.exists()
    with zipfile.ZipFile(output / FILES[4]) as archive:
        archive.extractall(extracted)
    assert all((extracted / n).read_bytes() == b for n, b in outputs.items() if n != FILES[4])
    print(name, json.dumps(result), len(outputs[FILES[4]]), flush=True)


if __name__ == "__main__":
    import sys

    suffix = sys.argv[1] if len(sys.argv) > 1 else ""
    if suffix and suffix != "-02":
        raise ValueError("bounded_review_revision_required")
    package("review-full" + suffix, False)
    package("review-lite" + suffix, True)
