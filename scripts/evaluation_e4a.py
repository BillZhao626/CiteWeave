"""Prepare source-checked E4-A candidates using frozen Core contracts; never dispatch.

Local source material is deliberately excluded from Git. Fresh ignored outputs only.
AI semantic observations are proposals, never Human decisions or answer scores.
"""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from html import escape
from pathlib import Path
from types import SimpleNamespace

import pdfplumber
from pydantic_core import to_jsonable_python

from citeweave.document_profiles import canonical_blocks_hash
from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.coverage import coverage_report
from citeweave.evaluation.foundation.e2_regrading import E2Archive
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.gold_workflow import (
    REQUIRED_CHECKS,
    ReviewDecision,
    ReviewPacket,
    build_packet,
    render_packet,
)
from citeweave.evaluation.foundation.hybrid import (
    SEMANTIC_CRITERIA,
    ReviewImport,
    ReviewPlan,
    blind_judge_request,
)
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot
from citeweave.evaluation.telecom_dataset import Aspect, SourceRange, SupportGroup
from citeweave.settings import ROOT

FROZEN = ROOT / ".runtime/evaluation/e3/final-audit-20261010/freeze-run-02"
ARCHIVE = ROOT / ".runtime/evaluation/e2/session-20261010"
CHECKS = ROOT / "docs/EVALUATION_E4A_CANDIDATE_CHECKS.json"
STYLE = "body{font:17px/1.6 system-ui;max-width:1080px;margin:32px auto;padding:20px}pre{white-space:pre-wrap;background:#f4f5f7;padding:16px}textarea{display:block;width:95%;min-height:100px}td,th{border:1px solid #bbb;padding:8px}table{border-collapse:collapse}a{color:#164f99}"


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    path.write_bytes(canonical(to_jsonable_python(value)))


def page(title, body):
    return f"<!doctype html><html lang='zh'><meta charset='utf-8'><title>{escape(title)}</title><style>{STYLE}</style><h1>{escape(title)}</h1>{body}</html>"


def source_range(binding, block):
    return SourceRange(
        source_id=binding.source.id,
        source_sha256=binding.source.sha256,
        source_version=binding.source.version,
        parser_revision=binding.parser_revision,
        canonical_sha256=binding.canonical_sha256,
        block_id=block.block_id,
        start_offset=0,
        end_offset=len(block.text),
        quote_sha256=hashlib.sha256(block.text.encode("utf8")).hexdigest(),
        page_number=block.boxes[0].page_index + 1,
    )


def revise(old, check, resolver):
    """Revise only explicitly identified defects, retaining historical Task identity."""
    if not check["revision"]:
        return old
    groups = list(old.groups)
    aspects = [
        a.model_copy(update={"description": check.get("aspect_updates", {}).get(a.aspect_id, a.description)})
        for a in old.aspects
    ]
    if check.get("add_aspect"):
        aspects.append(Aspect.model_validate(check["add_aspect"]))
    if check.get("drop_heading"):
        groups = [
            SupportGroup(
                group_id=g.group_id,
                alternatives=[
                    [r for r in alt if r.block_id != "page-8-line-25-part-0"] for alt in g.alternatives
                ],
            )
            for g in groups
        ]
    if check.get("replace_nist_attribution"):
        binding = resolver.by_source["nist800145"]
        ids = {f"page-0-line-{i}-part-0" for i in (1, 2, 3, 4)}
        group = SupportGroup(
            group_id="nist-title-organization",
            alternatives=[[source_range(binding, b) for b in binding.blocks if b.block_id in ids]],
        )
        groups = [g for g in groups if g.group_id not in {"counts", "nist-author"}] + [group]
        aspects = [
            a.model_copy(update={"required_groups": [group.group_id]}) if a.aspect_id == "nist" else a
            for a in aspects
        ]
    reference = "; ".join(a.description for a in aspects)
    if check.get("replace_nist_attribution"):
        reference += "; Neither scoped source identifies a recommended GPU vendor; answer the attributions and explicitly decline that unsupported subrequest."
    gold = old.proposed_gold.model_copy(
        update={
            "version": "2-e4a-proposal",
            "reference": reference,
            "required_aspects": tuple(a.aspect_id for a in aspects),
            "evidence_refs": tuple(digest(g) for g in groups),
        }
    )
    return build_packet(
        resolver=resolver,
        task=old.task,
        dataset=old.dataset,
        gold=gold,
        groups=tuple(groups),
        aspects=tuple(aspects),
        rubric=old.rubric,
        instructions=old.instructions,
        author_id="AI_E4A_CANDIDATE",
        answerability=old.answerability,
        scope_limitations=old.scope_limitations,
        packet_id="e4a-" + old.task.id,
        previous_gold=artifact_ref(old.proposed_gold),
        revision_reason=check["revision"],
    )


def blind_html(packet):
    # Do not reuse highlighted proposal ranges/instructions/answerability in a blind view.
    # Only complete authorized scope, neutral task metadata, and independent annotation.
    body = f"<p>Packet SHA256: {digest(packet)}</p><h2>问题</h2><p>{escape(packet.task.question)}</p><p>Task: {escape(packet.task.id)} / family {escape(packet.task.family_id)} / history turns {packet.task.history_turns}</p>"
    body += "<p>先独立阅读原文，记录问题意图、可回答性、必要方面、完整事实条件、AND/OR支持、局部回答与拒答。此视图不包含AI提议或其他审核者结论。完成并保存独立笔记后，才能进入候选比较阶段。先前接触过提议或错误分析者必须如实声明曝光。</p>"
    for source in packet.source_catalogue:
        body += f"<h2>{escape(source.id)} · {escape(source.version)}</h2><p>SHA256 {source.sha256}<br>{escape(source.license)}<br>{escape(source.provenance)}</p><pre>{escape(packet.full_source_text[source.id])}</pre>"
    for key, label in (
        ("intent", "问题意图与scope"),
        ("answerability", "可回答性与条件"),
        ("aspects", "原子必要方面及原文定位"),
        ("groups", "AND共同证据 / OR替代证据"),
        ("refusal", "部分回答、拒答和反例"),
        ("exposure", "真实曝光与独立性说明"),
    ):
        body += f"<label>{label}<textarea id='{key}'></textarea></label>"
    body += "<p>身份与时间请填写真实信息；保存笔记不等于Gold批准。</p><label>审核者<textarea id='reviewer'></textarea></label><label>实际时间<textarea id='time'></textarea></label><button id='download'>下载独立笔记</button>"
    body += (
        "<script>document.getElementById('download').onclick=()=>{const d={kind:'INDEPENDENT_SOURCE_NOTES_NOT_APPROVAL',packet_sha256:'"
        + digest(packet)
        + "'};for(const t of document.querySelectorAll('textarea'))d[t.id]=t.value;const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));a.download='independent-notes.json';a.click();URL.revokeObjectURL(a.href);};</script>"
    )
    return page("独立Gold原文审核", body)


def decision_template(packet):
    return dict(
        revision="human-gold-decision-v1",
        packet_sha256=digest(packet),
        gold_sha256=digest(packet.proposed_gold),
        rubric_sha256=packet.rubric.sha256,
        reviewer_id="",
        method="HUMAN",
        decision="UNCERTAIN",
        checked_items=[],
        rationale="",
        timestamp="",
        minutes=None,
        independent_blind=False,
        adjudicates=[],
    )


def blind_plan(plan):
    """Version the local review material when withholding the AI answerability hint."""
    data = plan.model_dump(mode="json")
    data["version"] = str(int(plan.version) + 1)
    data["judge_input"]["answerability_proposal"] = "WITHHELD_FOR_INDEPENDENT_REVIEW"
    return ReviewPlan.model_validate(data)


def answer_form(plan):
    return dict(
        id="",
        version="1",
        timestamp="",
        independent_blind=False,
        adjudicates=[],
        reviewer=dict(id="", role="HUMAN", owner_attestation=dict(id="", version="", sha256="")),
        grade=dict(
            revision="evaluation-structured-grade-v1",
            plan_sha256=digest(plan),
            labels={
                name: [dict(item_id=i, verdict="PENDING", reference="") for i in items]
                for name, items in plan.units.items()
            },
        ),
    )


def candidate_workspace(snapshot, packets):
    """Expose proposed current Gold separately from unchanged historical score Gold."""
    values = {p.task.id: p for p in packets}
    data = snapshot.model_dump(mode="json")
    data["version"] = str(int(snapshot.version) + 1)
    for row in data["tasks"]:
        if row["id"] in values:
            row["gold"] = artifact_ref(values[row["id"]].proposed_gold).model_dump(mode="json")
            row["gold_status"] = "PROVISIONAL"
    return WorkspaceSnapshot.model_validate(data)


def components(dataset):
    """Mirror documented conservative lineage edges; report actual membership, not independence."""
    sources = {s.id: s for s in dataset.sources}
    groups = []
    for task in dataset.tasks:
        tokens = {"family:" + task.family_id}
        tokens.update("source:" + s for s in task.source_ids)
        tokens.update("lineage:" + sources[s].family for s in task.source_ids)
        tokens.update("sha:" + sources[s].sha256 for s in task.source_ids)
        tokens.update("publisher:" + s for s in task.source_groups)
        tokens.update("correlation:" + s for s in task.correlation_keys)
        matches = [g for g in groups if g[0] & tokens]
        ids = {task.id}
        for g in matches:
            tokens |= g[0]
            ids |= g[1]
            groups.remove(g)
        groups.append((tokens, ids))
    return [
        dict(
            id="component-" + str(i + 1),
            task_ids=sorted(ids),
            sources=sorted(t.removeprefix("source:") for t in tokens if t.startswith("source:")),
            tokens=sorted(tokens),
        )
        for i, (tokens, ids) in enumerate(sorted(groups, key=lambda g: sorted(g[1])))
    ]


def prepare(output):
    output = output.resolve()
    if output.exists() or not output.is_relative_to((ROOT / ".runtime/evaluation/e3").resolve()):
        raise ValueError("fresh_ignored_e3_output_required")
    output.mkdir(parents=True)
    archive = E2Archive(ARCHIVE)
    manifest = archive.manifest
    bindings = {b["source"]["id"]: ProductEvidenceBinding.model_validate(b) for b in manifest["bindings"]}
    source_files = {s["id"]: s for s in load(ARCHIVE / "sources/source-manifest.json")}
    checks = load(CHECKS)["rows"]
    rows, ranges, source_checks = [], {}, {}
    for check in checks:
        identity = check["task_id"]
        old = ReviewPacket.model_validate(load(FROZEN / f"gold-candidate-{identity}.json"))
        scoped = [bindings[s] for s in old.task.source_ids]
        resolver = EvidenceResolver(scoped, workspace_id=scoped[0].workspace_id, kb_id=scoped[0].kb_id)
        packet = revise(old, check, resolver)
        assert packet.task == archive.tasks[identity]
        for binding in scoped:
            if binding.source.id not in source_checks:
                path = Path(source_files[binding.source.id]["path"]).resolve()
                if not path.is_relative_to((ROOT / ".runtime/evaluation").resolve()) or path.is_symlink():
                    raise ValueError("authorized_local_source_required")
                assert hashlib.sha256(path.read_bytes()).hexdigest() == binding.source.sha256
                assert canonical_blocks_hash(binding.blocks) == binding.canonical_sha256
                blob = Path(manifest["blob_root"]) / binding.canonical_sha256[:2] / binding.canonical_sha256
                assert hashlib.sha256(blob.read_bytes()).hexdigest() == binding.canonical_sha256
                assert json.loads(blob.read_bytes()) == [b.model_dump(mode="json") for b in binding.blocks]
                with pdfplumber.open(path) as pdf:
                    pages = len(pdf.pages)
                source_checks[binding.source.id] = dict(
                    path=str(path),
                    source_sha256=binding.source.sha256,
                    canonical_sha256=binding.canonical_sha256,
                    physical_pages=pages,
                    authority="HISTORICAL_PG_READBACK_REPLAY_NOT_CURRENT_DB",
                    parser=binding.parser_revision,
                )
        for group in (*old.groups, *packet.groups):
            for alt in group.alternatives:
                for r in alt:
                    resolved = resolver.resolve(r)
                    ranges[digest(r)] = dict(
                        range=r.model_dump(mode="json"),
                        witnesses=[w.model_dump(mode="json") for w in resolved.witnesses],
                    )
        directory = output / identity
        directory.mkdir()
        write(directory / "packet.json", packet)
        write(
            directory / "previous-packet-ref.json",
            dict(packet_sha256=digest(old), gold=artifact_ref(old.proposed_gold)),
        )
        write(
            directory / "quality-check.json",
            dict(
                **check,
                packet_sha256=digest(packet),
                gold=artifact_ref(packet.proposed_gold),
                status="SOURCE_CHECKED_AI_CANDIDATE",
                human_status="AWAITING_HUMAN_REVIEW",
            ),
        )
        (directory / "blind.html").write_text(blind_html(packet), encoding="utf8")
        proposal = (
            render_packet(packet)
            + "<h2>AI Source / Question / Gold / Adversarial checks</h2><pre>"
            + escape(json.dumps(check, ensure_ascii=False, indent=2))
            + "</pre><p><a href='decision-form.html'>填写正式审核决定草稿</a> · <a href='decision-template.json'>空白JSON模板</a></p>"
        )
        (directory / "proposal.html").write_text(proposal, encoding="utf8")
        form = decision_template(packet)
        write(directory / "decision-template.json", form)
        form_body = (
            "<p>只有真实人类可填写。此处不自动批准；Owner必须验证身份、实际曝光、独立笔记及审核工作。两份决定分别保管，使用既有CLI导入。已看过AI分析的Owner不得自称完全独立盲审。</p><textarea id='decision' style='min-height:540px'>"
            + escape(json.dumps(form, ensure_ascii=False, indent=2))
            + "</textarea><p>APPROVE须实际完成全部检查："
            + escape(", ".join(REQUIRED_CHECKS))
            + "</p><button id='save'>下载决定JSON（单个对象，导入前组合为两人数组）</button><script>document.getElementById('save').onclick=()=>{try{const d=JSON.parse(document.getElementById('decision').value);if(!d.reviewer_id||!d.timestamp||!d.rationale)throw Error('请填写真实审核者、时间和理由');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));a.download='decision.json';a.click();URL.revokeObjectURL(a.href);}catch(e){alert(e.message)}};</script>"
        )
        (directory / "decision-form.html").write_text(page("Human Gold决定草稿", form_body), encoding="utf8")
        rows.append(
            dict(
                task_id=identity,
                task_sha256=digest(packet.task),
                previous_gold=artifact_ref(old.proposed_gold),
                gold=artifact_ref(packet.proposed_gold),
                packet_sha256=digest(packet),
                revised=packet.proposed_gold != old.proposed_gold,
                answerability=packet.answerability,
                aspects=len(packet.aspects),
                source_ids=packet.task.source_ids,
                source_groups=packet.task.source_groups,
                dimensions=packet.task.dimensions,
                family=packet.task.family_id,
                status="SOURCE_CHECKED_AI_CANDIDATE",
                human="AWAITING_HUMAN_REVIEW",
                execution=archive.observation(identity).execution_status,
                actual_answer_available=identity == "e2-normative-must",
                compatibility="NEW_GOLD_REQUIRES_NEW_SCORE_NO_LABEL_REUSE"
                if check["revision"]
                else "GOLD_IDENTITY_UNCHANGED",
            )
        )
    # A single actual Accepted answer has a bound plan; all other candidates remain Gold-only.
    for name in (
        "rubric-core.json",
        "protocol-e4.json",
        "review-plan-actual.json",
        "human-form-actual.json",
        "input-e2-normative-must.json",
        "score-e2-normative-must-2.json",
        "workspace.json",
        "regression-e2-history.json",
    ):
        shutil.copyfile(FROZEN / name, output / name)
    original_plan = ReviewPlan.model_validate(load(output / "review-plan-actual.json"))
    write(output / "review-plan-previous-ref.json", artifact_ref(original_plan))
    plan = blind_plan(original_plan)
    write(output / "review-plan-actual.json", plan)
    write(output / "human-form-actual.json", answer_form(plan))
    from citeweave.evaluation.foundation.contracts import Rubric

    request = blind_judge_request(plan, Rubric.model_validate(load(output / "rubric-core.json")))
    write(output / "judge-request-blind.json", request)
    write(
        output / "atomic-claims.json",
        dict(
            task_id=plan.judge_input.task.id,
            claims=plan.judge_input.planned_claims,
            dependence_groups={
                "normative_definition": ["c1", "c2", "c3"],
                "evidence_caveat": ["c4", "c5", "c6"],
            },
            independent_answers=1,
            labels="NONE",
            segmentation="AI_PROPOSAL_AWAITING_HUMAN",
        ),
    )
    write(output / "semantic-criteria.json", SEMANTIC_CRITERIA)
    write(output / "schema-gold-decision.json", ReviewDecision.model_json_schema())
    write(output / "schema-human-import.json", ReviewImport.model_json_schema())
    write(
        output / "reviewers-template.json",
        [dict(id="", role="HUMAN", owner_attestation=dict(id="", version="", sha256="")) for _ in range(2)],
    )
    graph = components(archive.dataset)
    coverage = coverage_report([SimpleNamespace(dataset=archive.dataset, gold=tuple(archive.gold.values()))])
    assert (
        len(graph)
        == coverage["source_connected_clusters"]
        == manifest["benchmark_summary"]["source_connected_components"]
        == 2
    )
    membership = {i: g["id"] for g in graph for i in g["task_ids"]}
    for row in rows:
        row["component"] = membership[row["task_id"]]
    source_usage = Counter(s for r in rows for s in r["source_ids"])
    by_capability = {}
    for tag in sorted({t for row in rows for t in row["dimensions"]}):
        selected = [r for r in rows if tag in r["dimensions"]]
        by_capability[tag] = dict(
            candidate_tasks=len(selected),
            actual_answers=sum(r["actual_answer_available"] for r in selected),
            components=sorted({r["component"] for r in selected}),
            source_ids=sorted({s for r in selected for s in r["source_ids"]}),
            human_labels=0,
            judge_pairs=0,
        )
    summary = dict(
        revision="e4a-preparation-v1",
        rows=rows,
        source_checks=source_checks,
        unique_ranges_verified=len(ranges),
        range_checks=list(ranges.values()),
        original_plan=dict(
            families=60,
            tasks=68,
            necessary_aspects=sum(len(v) for v in manifest["aspects"].values()),
            accepted=1,
            unknown=1,
            not_run=66,
            provider_physical_calls=3,
        ),
        selected=dict(
            tasks=len(rows),
            revised=sum(r["revised"] for r in rows),
            aspects=sum(r["aspects"] for r in rows),
            source_usage=dict(source_usage),
            families=len({r["family"] for r in rows}),
            components=len({r["component"] for r in rows}),
        ),
        components=graph,
        capabilities=by_capability,
        actual=dict(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            eligible_pairs=0,
            accepted_answers_available=1,
            history_faults_available=1,
        ),
        scientific="PENDING_NOT_CERTIFIED",
        protocol_sha256=digest(load(output / "protocol-e4.json")),
    )
    write(output / "preparation.json", summary)
    proposed_workspace = candidate_workspace(
        WorkspaceSnapshot.model_validate(load(output / "workspace.json")),
        [ReviewPacket.model_validate(load(output / r["task_id"] / "packet.json")) for r in rows],
    )
    write(output / "candidate-workspace.json", proposed_workspace)
    write(
        output / "candidate-workspace-parent.json",
        dict(
            previous_workspace_sha256=digest(load(output / "workspace.json")),
            score_change="NONE",
            current_gold="E4A_PROPOSALS_NOT_APPROVED",
        ),
    )
    for document, name in (
        ("EVALUATION_E4A_REVIEW_OPERATIONS.md", "IMPORT_INSTRUCTIONS.md"),
        ("EVALUATION_E4A_JUDGE_PROTOCOL.md", "JUDGE_PROTOCOL.md"),
    ):
        shutil.copyfile(ROOT / "docs" / document, output / name)
    write(
        output / "source-component-allocation.json",
        dict(
            components=graph,
            assignment="UNASSIGNED_OWNER_DECISION_REQUIRED",
            independent_validation="NOT_AVAILABLE_CURRENT_CORPUS_CANNOT_SATISFY_THREE_COMPONENT_MINIMUM",
            candidate_membership={r["task_id"]: r["component"] for r in rows},
        ),
    )
    cells = "".join(
        f"<tr><td>{escape(r['task_id'])}</td><td>{r['execution']} / {r['answerability']}</td><td>{r['gold'].version if hasattr(r['gold'], 'version') else r['gold']['version']}</td><td>{escape(r['component'])}</td><td><a href='{r['task_id']}/blind.html'>独立原文盲审</a></td><td><a href='{r['task_id']}/proposal.html'>AI候选提案</a> · <a href='{r['task_id']}/decision-form.html'>决定表</a></td></tr>"
        for r in rows
    )
    index = (
        "<p>E3已受限冻结。9项SOURCE_CHECKED_AI_CANDIDATE；真实Human Gold=0、答案评分=0、Judge=0。先独立原文笔记，再比较提案。Owner已接触AI分析，其本人阅读不能算独立盲审。请将blind包分别交给两位未曝光的人类；不要把此Owner索引或proposal先交给盲审者。</p><p><a href='IMPORT_INSTRUCTIONS.md'>导入与仲裁说明</a> · <a href='reviewers-template.json'>真实审核者模板</a> · <a href='preparation.json'>身份/核验/覆盖清单</a> · <a href='protocol-e4.json'>保留校准协议</a></p><table><tr><th>Task</th><th>执行/可答性提案</th><th>Gold版本</th><th>来源组件</th><th>第一阶段</th><th>独立笔记保存后</th></tr>"
        + cells
        + "</table><h2>真实答案审核（独立于Gold批准）</h2><p>只有e2-normative-must有实际Accepted输出：<a href='answer-review-blind.html'>答案盲审</a> · <a href='human-form-actual.json'>待绑定新版Plan的空表</a> · <a href='judge-request-blind.json'>盲Judge请求（未派发）</a>。多轮UNKNOWN仅供故障复核：<a href='regression-e2-history.json'>历史provenance回放材料</a>。</p><p>旧六claim来自一个回答；不能算六个独立案例。其余8项没有Accepted输出，不建立虚构答案评分。</p>"
    )
    (output / "owner-review.html").write_text(
        page("CiteWeave E4-A · Owner Review Index", index), encoding="utf8"
    )
    answer = (
        "<p>只按rubric核对原子单位；不显示AI或Human目标标签。Gold批准、答案评分、Judge校准分别进行。</p><pre>"
        + escape(json.dumps(request, ensure_ascii=False, indent=2))
        + "</pre>"
    )
    (output / "answer-review-blind.html").write_text(
        page("真实Accepted答案 · 语义盲审", answer), encoding="utf8"
    )
    print(
        json.dumps(
            {
                "output": str(output),
                "candidates": len(rows),
                "revised": summary["selected"]["revised"],
                "ranges": len(ranges),
                "source_components": len(graph),
                "human": 0,
                "judge": 0,
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--forms-plan", type=Path, help="Export empty forms for an existing newly bound plan")
    args = parser.parse_args()
    if args.forms_plan:
        output = args.output.resolve()
        if output.exists() or not output.is_relative_to((ROOT / ".runtime/evaluation/e3").resolve()):
            raise ValueError("fresh_ignored_e3_output_required")
        plan = ReviewPlan.model_validate(load(args.forms_plan))
        output.mkdir(parents=True)
        for name in ("review1", "review2", "adjudication"):
            write(output / (name + ".json"), answer_form(plan))
        print(json.dumps(dict(output=str(output), plan_sha256=digest(plan), actual_labels=0)))
    else:
        prepare(args.output)


if __name__ == "__main__":
    main()
