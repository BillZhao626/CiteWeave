"""One portable owner receipt: exact answers/inputs/contexts, no model calls."""

import argparse
import base64
import gzip
import json
import os
import re
import shutil
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from benchmarks import memory_study as base
from benchmarks.r1_retrieval_readout import position
from citeweave.settings import ROOT


def fenced(value, language=""):
    value = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
    longest = max((len(m.group()) for m in re.finditer(r"`+", value)), default=0)
    fence = "`" * max(3, longest + 1)
    return fence + language + "\n" + value + "\n" + fence + "\n"


HTML = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CiteWeave R1 · HOLD · 完整真实回执</title><style>
body{margin:0;background:#0d1422;color:#dce7f3;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif}header,main{max-width:1200px;margin:auto;padding:26px}h1,h2{color:#c6f5ee}a{color:#83ddd4}nav{display:flex;gap:22px;flex-wrap:wrap}.note{border-left:4px solid #d8aa62;padding:12px;background:#192234}select{width:100%;padding:12px;background:#1c2940;color:white;font:inherit}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#101c2c;padding:18px;border-radius:8px;line-height:1.7}details{border:1px solid #304158;padding:12px;margin:14px 0}summary{cursor:pointer;color:#91ddd5}table{width:100%;border-collapse:collapse}td,th{border:1px solid #3d5068;padding:9px;text-align:left}.muted{color:#9daec2}section{margin:25px 0}button{font:inherit;padding:8px;background:#22364b;color:white;border:1px solid #638897;cursor:pointer}</style>
<header><h1>CiteWeave R1 · HOLD</h1><p>两次有限改造结束。保留开发收益与全部失败；未晋级稳定默认，未启动 R2。</p><nav><a href="review.md">全文 Markdown</a><a href="review.json">结构化同回执 JSON</a><a href="hash-manifest.json">SHA-256 清单</a><a href="LICENSES.md">来源与许可</a></nav><p class="note">新账本 62/64；安全费用上界 ¥1.223244 / ¥2.50。所有未发布项保留在分母。评分者是实施助手，非独立人工或 Judge。</p></header>
<main><h2>冻结结果</h2><div id="metrics">正在本地解压完整回执；无需网络。也可直接阅读上方 Markdown。</div><p class="muted">必要证据组为预冻结词组联合诊断；不是全语料 relevance 标注。通用 MRR/nDCG、全原子无关比例未测。候选池不等于 Writer 输入。</p><h2>三组完整真实对照</h2><div id="pairs"></div><h2>全部实际问答与缺失</h2><select id="choose" aria-label="选择实际计划位置"></select><article id="content"></article><h2>所有计划命令及首次失败</h2><details><summary>展开完整计划状态</summary><pre id="commands"></pre></details><h2>真实浏览器验证</h2><pre id="browser"></pre></main>
<script id="receipt" type="application/gzip+base64">__DATA__</script><script type="module">
const compressed=Uint8Array.from(atob(document.getElementById('receipt').textContent.trim()),c=>c.charCodeAt(0));const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'));const d=JSON.parse(await new Response(stream).text());const rows=d.positions;const select=document.getElementById('choose');document.getElementById('metrics').replaceChildren();
function el(tag,text){const n=document.createElement(tag);n.textContent=text;return n}function block(parent,title,text){const s=el('section','');s.append(el('h3',title),el('pre',typeof text==='string'?text:JSON.stringify(text,null,2)));parent.append(s)}function detail(parent,title,text){const s=document.createElement('details');s.append(el('summary',title),el('pre',typeof text==='string'?text:JSON.stringify(text,null,2)));parent.append(s)}
const table=document.createElement('table');let tr=document.createElement('tr');['批次','Strict 基线→候选','必要方面','发布','Pack必要组'].forEach(x=>tr.append(el('th',x)));table.append(tr);for(const [name,c] of Object.entries(d.readout)){const m=Object.values(c.metrics),a=m[0],b=m[1];tr=document.createElement('tr');[name,a.strict+'/'+a.parents+' → '+b.strict+'/'+b.parents,a.aspects+'/'+a.aspect_total+' → '+b.aspects+'/'+b.aspect_total,a.published+'/'+a.parents+' → '+b.published+'/'+b.parents,a.source_groups.pack+'/'+a.source_group_denominators.pack+' → '+b.source_groups.pack+'/'+b.source_group_denominators.pack].forEach(x=>tr.append(el('td',x)));table.append(tr)}document.getElementById('metrics').append(table);
for(const pair of d.representative_pairs){const p=el('section','');p.append(el('h3',pair.label),el('p',pair.boundary));for(const key of pair.positions){const r=rows.find(r=>r.case+'/'+r.arm===key);block(p,key+' · '+r.status+' · 实际问题',r.criterion?.question||r.request.body.question);block(p,'完整实际回答',r.answer??'NOT_PUBLISHED');detail(p,'原判据与评分',r.assessment||'NOT_ASSESSED')}document.getElementById('pairs').append(p)}rows.forEach((r,i)=>{const o=el('option',r.case+' / '+r.arm+' · '+r.status);o.value=i;select.append(o)});function show(){const r=rows[+select.value],p=document.getElementById('content');p.replaceChildren();block(p,'实际问题',r.criterion?.question||r.request?.body?.question||'问题未进入持久运行；见计划命令。');block(p,'发布状态 / 评分',r.assessment||{status:r.status,assessment:'NOT_ASSESSED'});block(p,'已发布完整回答',r.answer===null?'NOT_PUBLISHED · 没有可计分的已发布回答':r.answer);for(const v of r.provider||[]){detail(p,'实际 '+v.purpose+' 请求 · '+v.request_sha256,v.request_wire);detail(p,'实际 '+v.purpose+' 原生输出（未发布草稿不得当作Final）',v.native_output===null?'NO_FINAL_TEXT_RECORDED':v.native_output)}for(const t of r.retrieval||[]){detail(p,'实际组装 EvidencePack · Writer 另见精确请求',t.pack.prompt_json);detail(p,'完整检索候选/排名（不代表全部进入Writer）',t)}detail(p,'实际持久 Trace / Context 回读',{trace:r.trace,context:r.context_readback});detail(p,'其余完整同回执数据',r)}select.onchange=show;show();document.getElementById('commands').textContent=JSON.stringify(d.commands,null,2);document.getElementById('browser').textContent=JSON.stringify(d.browser,null,2);
</script></html>"""


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []

    def handle_starttag(self, tag, attrs):
        self.values += [v for k, v in attrs if k in {"href", "src"} and v]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "prior-root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--resume-partial", action="store_true")
    args = parser.parse_args()
    root = args.root
    if args.resume_partial:
        # Resume only this sealed campaign's identifiable, pre-ZIP derived export.
        # Never delete a directory or accept an already finalized delivery.
        allowed = {"review.html", "review.md", "review.json", "LICENSES.md"} | {
            "sources/" + name + ".pdf" for name in ("asyncio-task", "restic", "pytest", "hyperfine")
        }
        if args.out.resolve() != (root / "delivery").resolve() or args.out.is_symlink():
            raise ValueError("r1_partial_export_path")
        members = {p.relative_to(args.out).as_posix() for p in args.out.rglob("*") if p.is_file()}
        old = base.read(args.out / "review.json")
        seal = base.read(root / "model-dispatch-sealed.json")
        if (
            not members <= allowed
            or old.get("revision") != "r1-owner-receipt-v1"
            or old.get("seal") != seal
            or old.get("confirmation_freeze") != base.read(root / "frozen-confirmation.json")
            or old.get("reserve_freeze") != base.read(root / "frozen-reserve.json")
        ):
            raise ValueError("r1_partial_export_identity")
        base.save(
            root / "delivery-partial-recovery.json",
            dict(
                identified_existing_members=sorted(members),
                same_sealed_campaign=True,
                original_runs_untouched=True,
                deletion_performed=False,
            ),
        )
    args.out.mkdir(parents=True, exist_ok=args.resume_partial)
    readout = base.read(root / "readout.json")
    rows = readout["initial"]["rows"] + readout["reserve"]["rows"]
    seen = {(r["case"], r["arm"]) for r in rows}
    for path in sorted((root / "positions").glob("*/*")):
        cid, arm = path.parent.name, path.name
        if (cid, arm) in seen:
            continue
        case = (
            base.read(path / "frozen-case.json")
            if (path / "frozen-case.json").exists()
            else dict(
                id=cid,
                question=base.read(path / "request.json")["body"]["question"]
                if (path / "request.json").exists()
                else "NOT_CAPTURED",
            )
        )
        r = position(root, case, arm)
        r.setdefault("criterion", case)
        if (path / "request.json").exists():
            r.setdefault("request", base.read(path / "request.json"))
        rows.append(r)
    commands = [
        dict(
            name=p.name,
            command=base.read(p),
            completion=p.with_suffix(".done").read_text(encoding="utf8")
            if p.with_suffix(".done").exists()
            else "NOT_EXECUTED",
            error=base.read(p.with_suffix(".error")) if p.with_suffix(".error").exists() else None,
        )
        for p in sorted((root / "commands").glob("*.json"))
    ]
    browser = dict(
        first=dict(
            run="cf92709d-3aff-438f-8657-25bbe8cd1ae8",
            status="UNKNOWN",
            native_draft_not_accepted=True,
            ui="REQUEST_RESULT_UNCONFIRMED",
            no_redispatch=True,
        ),
        second=dict(
            run="2a2da5a3-52b7-4d5f-b0a8-e4d2e27c6636",
            status="ACCEPTED",
            actual_new_input=True,
            original_pdf="hyperfine.pdf",
            physical_page=3,
            citation="E14",
            observed_quote="procedure where it runs the shell with an empty command (multiple times), to measure the startup time",
            zoom_125_observed=True,
            continuous_source_observed=True,
            context_inspector=dict(
                current_evidence=50,
                versions=1,
                citations=11,
                history=0,
                working_state=0,
                semantic_support_api="NOT_ASSESSED",
            ),
        ),
        publication_adapter_control=base.read(root / "publication-adapter-readonly-control.json"),
    )
    payload = dict(
        revision="r1-owner-receipt-v1",
        decision="HOLD",
        readout={
            "initial": dict(metrics=readout["initial"]["metrics"]),
            "reserve": dict(metrics=readout["reserve"]["metrics"]),
        },
        positions=rows,
        representative_pairs=[
            dict(
                label="ASY05：句尾与版本条件",
                positions=["ASY05/baseline-fixed-intent", "ASY05/sentence"],
                boundary="已曝光开发；固定真实 Interpreter 的两个新 Writer，旧必要方面2/3→3/3。",
            ),
            dict(
                label="RC02：错误肯定减少，必要禁止点仍缺失",
                positions=["RC02/baseline", "RC02/mechanism-2"],
                boundary="第一臂来自原冻结集，第二臂是曝光后的开发复验；不是冻结确认胜出。",
            ),
            dict(
                label="RC03：实用答案正确，局部引用仍不完整",
                positions=["RC03/baseline", "RC03/mechanism-1"],
                boundary="原冻结配对；必要方面均3/3，第三方面局部引用均仅部分支持。",
            ),
        ],
        commands=commands,
        browser=browser,
        seal=base.read(root / "model-dispatch-sealed.json"),
        assessments=base.read(root / "assessments.json"),
        identities=base.read(root / "analysis-identities.json"),
        confirmation_freeze=base.read(root / "frozen-confirmation.json"),
        reserve_freeze=base.read(root / "frozen-reserve.json"),
        candidate_git=subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        raw_policy="Exactly one authoritative local runs directory per Run; no historical Acceptance export. Raw compressed SSE stays at that authority; this package contains exact requests/final text, observed events, actual full contexts/ranks and durable traces. No Gold replaces absent output.",
    )
    data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    private = base.read(root / "configuration-private.json")
    secrets = [
        value
        for key, value in private.items()
        if any(marker in key.upper() for marker in ("TOKEN", "API_KEY", "PASSWORD", "POSTGRES"))
        and isinstance(value, str)
        and len(value) > 15
    ]
    if os.environ.get("DEEPSEEK_API_KEY"):
        secrets.append(os.environ["DEEPSEEK_API_KEY"])
    if any(secret in data for secret in secrets):
        raise ValueError("r1_export_credential_detected")
    (args.out / "review.json").write_text(data, encoding="utf8", newline="\n")
    compressed = base64.b64encode(gzip.compress(data.encode("utf8"), mtime=0)).decode("ascii")
    (args.out / "review.html").write_text(HTML.replace("__DATA__", compressed), encoding="utf8", newline="\n")
    md = [
        "# CiteWeave R1 — HOLD：完整真实问答与回执",
        "",
        "62/64 requests; safe upper bound CNY1.223244 /2.50. Two unused slots sealed. No R2.",
        "",
        "All answers below are actual; NOT_PUBLISHED is not replaced with Gold. Evaluator: implementation assistant, not independent Human/Judge.",
        "",
    ]
    by_key = {r["case"] + "/" + r["arm"]: r for r in rows}
    md += ["## 三组完整实际回答前后对照", ""]
    for pair in payload["representative_pairs"]:
        md += ["### " + pair["label"], "", pair["boundary"], ""]
        for key in pair["positions"]:
            r = by_key[key]
            md += [
                "#### " + key,
                "",
                r["criterion"]["question"],
                "",
                fenced(r["answer"] if r["answer"] is not None else "NOT_PUBLISHED"),
                fenced(r.get("assessment") or "NOT_ASSESSED", "json"),
            ]
    human_checks = []
    for index, r in enumerate(rows):
        question = r.get("criterion", {}).get("question") or r.get("request", {}).get("body", {}).get(
            "question", "NOT_CAPTURED"
        )
        md += [f"## {r['case']} / {r['arm']} · {r['status']}", "", question, "", "### 已发布完整回答", ""]
        answer = r.get("answer")
        rendered = answer if answer is not None else "NOT_PUBLISHED — no published answer."
        marker = f"<!-- ACTUAL_ANSWER_{index} -->"
        fragment = marker + "\n" + fenced(rendered)
        md.append(fragment)
        human_checks.append(fragment)
        md += ["### 评分与缺失", fenced(r.get("assessment") or "NOT_ASSESSED", "json")]
        for v in r.get("provider", []):
            md += [
                f"### 实际 {v['purpose']} 模型请求（SHA256 {v['request_sha256']}）",
                fenced(v["request_wire"], "json"),
                "### 实际原生输出（未发布不得计分）",
                fenced(v["native_output"] if v["native_output"] is not None else "NO_FINAL_TEXT_RECORDED"),
            ]
        for trace in r.get("retrieval", []):
            md += [
                "### 实际组装Pack（完整Writer输入仍以上述精确请求为准）",
                fenced(json.loads(trace["pack"]["prompt_json"]), "json"),
            ]
    md += [
        "## 全部计划命令与首次失败",
        fenced(commands, "json"),
        "## 完整结构化同回执",
        "<!-- BEGIN_MACHINE_RECEIPT -->",
        fenced(data, "json"),
        "<!-- END_MACHINE_RECEIPT -->",
    ]
    markdown = "\n".join(md) + "\n"
    (args.out / "review.md").write_text(markdown, encoding="utf8", newline="\n")
    (args.out / "sources").mkdir(exist_ok=args.resume_partial)
    notices = [
        "# Authorized source notices",
        "All four existing projections are licensed and version pinned; no private corpus is exported.",
    ]
    for name in ("asyncio-task", "restic", "pytest", "hyperfine"):
        source = args.prior_root / ".runtime/evidence-corpus-20261212" / f"{name}.pdf"
        shutil.copyfile(source, args.out / "sources" / source.name)
        textfile = (root / f"source-{name}.txt").read_text(encoding="utf8")
        boundary = {
            "asyncio-task": "Python 3.13.7 — asyncio 2",
            "restic": "restic v0.17.3\n2",
            "pytest": "pytest 8.4.1\n2",
            "hyperfine": "hyperfine v1.19.0\n2",
        }[name]
        notices += [
            "",
            f"## {name}",
            textfile.split(boundary)[0],
            f"[Pinned projection](sources/{source.name})",
            f"SHA256 `{base.sha(source.read_bytes())}`",
        ]
    (args.out / "LICENSES.md").write_text("\n".join(notices) + "\n", encoding="utf8")
    # Cross-format identity and actual wire/answer byte hashes, not just file presence.
    embedded = re.search(
        r'<script id="receipt" type="application/gzip\+base64">([\s\S]*?)</script>',
        (args.out / "review.html").read_text(encoding="utf8"),
    ).group(1)
    decoded = gzip.decompress(base64.b64decode(embedded)).decode("utf8")
    if (
        decoded != data
        or json.loads(decoded) != payload
        or any(fragment not in markdown for fragment in human_checks)
    ):
        raise ValueError("r1_cross_format_identity")
    match = re.search(
        r"<!-- BEGIN_MACHINE_RECEIPT -->\n`+json\n([\s\S]*?)\n`+\n\n<!-- END_MACHINE_RECEIPT -->", markdown
    )
    if not match or json.loads(match.group(1)) != payload:
        raise ValueError("r1_markdown_receipt_identity")
    wires = 0
    for r in rows:
        if r.get("answer") is not None and base.sha(r["answer"].encode()) != r["answer_sha256"]:
            raise ValueError("r1_answer_hash")
        for v in r.get("provider", []):
            if base.sha(v["request_wire"].encode()) != v["request_sha256"]:
                raise ValueError("r1_wire_hash")
            wires += 1
    links = Links()
    links.feed((args.out / "review.html").read_text(encoding="utf8"))
    manifest = {
        str(p.relative_to(args.out)).replace("\\", "/"): base.sha(p.read_bytes())
        for p in args.out.rglob("*")
        if p.is_file()
    }
    base.save(args.out / "hash-manifest.json", manifest)
    for link in links.values:
        parsed = urlsplit(link)
        if parsed.scheme or not parsed.path:
            continue
        if not (args.out / unquote(parsed.path)).is_file():
            raise ValueError("r1_nonportable_html_link")
    archive = args.out / "CiteWeave-R1-Retrieval-20261213.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in [*manifest, "hash-manifest.json"]:
            bundle.write(args.out / name, name)
    with zipfile.ZipFile(archive) as bundle:
        if bundle.testzip() or any(
            base.sha(bundle.read(name)) != digest for name, digest in manifest.items()
        ):
            raise ValueError("r1_portable_zip_hash")
    proof = dict(
        positions=len(rows),
        planned_commands=len(commands),
        verified_wire_records=wires,
        actual_unique_runs=len({r["outcome"]["run_id"] for r in rows if r.get("outcome")}),
        cross_format_identity=True,
        all_portable_links=True,
        zip_crc_and_sha256=True,
        zip_sha256=base.sha(archive.read_bytes()),
        zip_bytes=archive.stat().st_size,
        no_historical_acceptance_export=True,
        credential_scan_passed=True,
    )
    base.save(root / "delivery-verification.json", proof)
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
