"""Build/validate/export/import the exposed recovery dataset, without services or dispatch."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from uuid import UUID

from evaluation_dataset_seed import ENGINEERING_CONTROLS, FIXTURE_BLOCKS, RFC_CASES, SCENARIOS

from citeweave.evaluation.foundation.contracts import ArtifactRef, Gold, Source, Task, canonical, digest
from citeweave.evaluation.foundation.dataset_preparation import (
    InputTurn,
    Material,
    Preparation,
    PreparedCase,
    TextBlock,
    ToolExpectation,
    core_inputs,
    import_decisions,
    load_preparation,
    planned_inputs,
    validate_preparation,
)
from citeweave.evaluation.foundation.dataset_review import export_review
from citeweave.evaluation.telecom_dataset import Aspect, SourceRange, SupportGroup
from citeweave.settings import ROOT

BASELINE = "8ed23816d366931642b7f2e3657cdb2f5db33247"
E4 = ROOT / ".runtime/evaluation/e3/e4a-20261010/review-03"
RAW = ROOT / ".runtime/evaluation/corpus"


def load(path):
    return json.loads(Path(path).read_bytes())


def ref(path, identity, version="1"):
    return ArtifactRef(
        id=identity, version=version, sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    )


def material(source, parser, canonical_sha, blocks, authority="FILE_ONLY", dv=None):
    blocks = tuple(TextBlock.model_validate(b) for b in blocks if b["text"])
    return Material(
        source=source,
        parser_revision=parser,
        canonical_sha256=canonical_sha,
        text_sha256=digest([b.model_dump(mode="json") for b in blocks]),
        blocks=blocks,
        authority=authority,
        document_version_id=dv,
        rights=source.license,
    )


def make_range(m, block, start=0, end=None):
    end = len(block.text) if end is None else end
    return SourceRange(
        source_id=m.source.id,
        source_sha256=m.source.sha256,
        source_version=m.source.version,
        parser_revision=m.parser_revision,
        canonical_sha256=m.canonical_sha256,
        block_id=block.id,
        page_number=block.page,
        start_offset=start,
        end_offset=end,
        quote_sha256=hashlib.sha256(block.text[start:end].encode()).hexdigest(),
    )


def make_case(
    identity,
    question,
    reference,
    source_ids,
    groups,
    aspects,
    origin,
    *,
    category="A",
    kind="SEMANTIC",
    split="Regression",
    history=(),
    reused=True,
    objective=None,
    family=None,
    answerability="ANSWERABLE",
    tools=(),
    policy="OPTIONAL",
    legacy=None,
    correlations=(),
    risks=(),
    fixture_inputs=None,
    legacy_record=None,
):
    groups = tuple(SupportGroup.model_validate(g) for g in groups)
    aspects = tuple(Aspect.model_validate(a) for a in aspects)
    task = Task(
        id=identity,
        family_id=family or identity,
        split="Challenge" if split == "Safety" else split,
        kind="AGENT" if kind == "AGENT" else "RAG",
        question=question,
        source_ids=tuple(source_ids),
        source_groups=tuple(source_ids),
        correlation_keys=tuple(correlations) or tuple(source_ids),
        dimensions=(
            category,
            objective or identity,
        ),
        difficulty="hard" if category in "BCDEF" else "intermediate",
        history_turns=len(history),
        necessary_evidence_count=sum(len(g.alternatives[0]) for g in groups),
    )
    gold = Gold(
        id=identity + "-gold",
        version="recovery-candidate-2",
        task_id=identity,
        status="PROVISIONAL",
        answerable=True
        if answerability == "ANSWERABLE"
        else False
        if answerability == "UNANSWERABLE"
        else None,
        required_aspects=tuple(a.aspect_id for a in aspects),
        reference=reference,
        evidence_refs=tuple(digest(g) for g in groups),
    )
    return PreparedCase(
        task=task,
        version="recovery-2",
        split=split,
        category=category,
        case_kind=kind,
        objective=objective or identity,
        difficulty_reason="任务要求的条件、版本、来源及失败边界决定难度；未经人类标定。",
        origin=origin,
        reused=reused,
        original_case_id=identity if reused else None,
        previous_case=ArtifactRef(id=identity, version=origin.version, sha256=digest(legacy_record))
        if legacy_record is not None
        else None,
        revision_reason="Separate recovery projection with explicit source/evidence/split/exposure metadata; frozen original and results retained"
        if reused
        else "New original candidate; no historical result or Human approval",
        usage_history=(
            "Historical exposed development/regression asset; individual execution and tuning history not fully reconciled; never an independent Test.",
        )
        if reused
        else ("Authored and inspected by the same development AI on 2026-10-15; no execution.",),
        historical_execution_status="NOT_RECONCILED" if reused else "NEW_NOT_RUN",
        history=tuple(history),
        tools=tuple(tools),
        fixture_inputs=fixture_inputs or {},
        tool_policy=policy,
        gold=gold,
        groups=groups,
        aspects=aspects,
        aspect_reasons={
            a.aspect_id: f"题目『{question}』要求核查此项『{a.description}』；支持组 {', '.join(a.required_groups)} 给出提议原文。审核应删除任何题外强制要求，并核对条件是否完整。"
            for a in aspects
        },
        alternatives=("接受忠实保留请求事实、条件及版本的中文或英文等价表述；不要求照抄参考答案。",),
        forbidden_claims=(
            "不得无依据补全事实、改变规范强度/主体/版本，或把历史及工具成功当作最终语义支持。",
        ),
        answerability=answerability,
        refusal_boundary="仅依据当前授权来源；缺失子请求须说明缺口，完整材料仍不足时限定拒答范围；不得以单次空检索证明全局不存在。",
        legacy_human_approval=legacy,
        review_risks=tuple(risks) or ("AI 提议的语义支持尚未由真实人工确认；物理文本通过不能代替语义判断。",),
        correlation_note="同源、同 family 与共享证据明确相关；不计作独立盲测样本。",
    )


def source_from_record(record, version=None):
    return Source(
        id=record["source_id"],
        family=record["source_id"],
        version=version or record["title"],
        sha256=record["sha256"],
        license=record["license_notes"],
        domain="technical_reference",
        structure="fixed_pdf",
        provenance=record["canonical_url"],
    )


def build():
    cases, materials, inventory, excluded, checks = [], [], [], [], []
    # Only these explicitly exposed files are opened. Holdout contents never enter this path.
    public_path = ROOT / "evals/public-standards-v1.json"
    public = load(public_path)
    from citeweave.evidence import Scope
    from citeweave.parsing import parse_simple_pdf

    scope = Scope(workspace_id=UUID(int=1), kb_id=UUID(int=2), revision_id=UUID(int=3))
    pm = {}
    for record in public["sources"]:
        source = source_from_record(record)
        path = RAW / record["filename"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source.sha256:
            raise ValueError("fixed_public_pdf_changed")
        blocks = parse_simple_pdf(path, scope)
        rows = [dict(id=b.block_id, page=b.boxes[0].page_index + 1, text=b.text) for b in blocks]
        m = material(source, "pdfplumber-display-glyph-v1", digest(rows), rows)
        pm[source.id] = m
        materials.append(m)
        checks.append(
            dict(
                source_id=source.id,
                raw_sha256=source.sha256,
                raw_path=str(path.relative_to(ROOT)),
                text_sha256=m.text_sha256,
                method="FRESH_LEGACY_PARSER_FIXED_PDF",
            )
        )
    for c in public["cases"]:
        ranges = []
        for old in c["gold"]:
            m = pm[old["source_id"]]
            b = next(b for b in m.blocks if b.id == old["block_id"])
            if b.text[old["start_offset"] : old["end_offset"]] != old["quote"]:
                raise ValueError("legacy_literal_quote_changed")
            ranges.append(make_range(m, b, old["start_offset"], old["end_offset"]))
        groups = [SupportGroup(group_id="requested-support", alternatives=[ranges])] if ranges else []
        descriptions = (
            [x.strip() for x in c["reference_answer"].split(";") if x.strip()] if c["answerable"] else []
        )
        aspects = [
            Aspect(aspect_id=f"required-{i + 1}", description=x, required_groups=["requested-support"])
            for i, x in enumerate(descriptions)
        ]
        source_ids = tuple(dict.fromkeys(r.source_id for r in ranges)) or tuple(pm)
        safety = not c["answerable"] or c["question_type"] in {"boundary", "injection"}
        category = (
            "F"
            if safety
            else "B"
            if len(source_ids) > 1
            else "E"
            if c["question_type"] == "location"
            else "A"
        )
        cases.append(
            make_case(
                c["case_id"],
                c["question"],
                c["reference_answer"],
                source_ids,
                groups,
                aspects,
                ref(public_path, public["dataset_id"]),
                legacy_record=c,
                category=category,
                split="Safety" if safety else "Regression",
                answerability="ANSWERABLE" if c["answerable"] else "UNANSWERABLE",
            )
        )
    inventory.append(
        dict(
            dataset=public["dataset_id"],
            file_sha256=ref(public_path, "x").sha256,
            visible=48,
            counted=48,
            human_approved=0,
            original_split="24dev/24test already exposed; copied to recovery Regression/Safety without modifying original",
        )
    )
    telecom_path = ROOT / "evals/citeweave-public-telecom-eval-v1.json"
    telecom = load(telecom_path)
    corpus = {s["source_id"]: s for s in load(ROOT / "corpus/public_telecom_manifest.json")["sources"]}
    for record in telecom["sources"]:
        sid = record["source_id"]
        ranges = [
            r
            for c in telecom["cases"]
            for g in c["support_groups"]
            for a in g["alternatives"]
            for r in a
            if r["source_id"] == sid
        ]
        sample = ranges[0]
        h = sample["canonical_sha256"]
        path = ROOT / ".runtime/private/c2-test-blobs" / h[:2] / h
        if not path.exists():
            raise ValueError("archived_telecom_canonical_missing:" + sid)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != h:
            raise ValueError("telecom_canonical_bytes_changed")
        blocks = json.loads(raw)
        raw_path = ROOT / ".runtime/private/public-telecom" / record["filename"]
        if hashlib.sha256(raw_path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("telecom_pdf_changed")
        source = source_from_record(record, corpus[sid]["version"])
        m = material(
            source,
            sample["parser_revision"],
            h,
            [dict(id=b["block_id"], page=b["boxes"][0]["page_index"] + 1, text=b["text"]) for b in blocks],
            "HISTORICAL_BINDING_REPLAY",
            blocks[0]["scope"]["revision_id"],
        )
        materials.append(m)
        checks.append(
            dict(
                source_id=sid,
                raw_path=str(raw_path.relative_to(ROOT)),
                raw_sha256=source.sha256,
                canonical_path=str(path.relative_to(ROOT)),
                canonical_sha256=h,
                method="HASHED_CANONICAL_BLOB_ARCHIVED_BINDING_NOT_LIVE_DB",
            )
        )
    for c in telecom["cases"]:
        category = (
            "F"
            if c["split"] == "safety"
            else "B"
            if len(c["required_sources"]) > 1
            else "E"
            if c["question_type"] == "location"
            else "A"
        )
        cases.append(
            make_case(
                c["case_id"],
                c["question"],
                c["reference_answer"],
                c["required_sources"] or [c["primary_source"]],
                c["support_groups"],
                c["required_aspects"],
                ref(telecom_path, telecom["dataset_id"]),
                legacy_record=c,
                category=category,
                split="Safety" if c["split"] == "safety" else "Regression",
                answerability="ANSWERABLE" if c["answerable"] else "UNANSWERABLE",
                correlations=c["clause_groups"],
            )
        )
    inventory.append(
        dict(
            dataset=telecom["dataset_id"],
            visible=72,
            counted=72,
            planned=96,
            holdout_capacity=24,
            holdout_content_present=False,
            human_approved=0,
        )
    )
    # Preserve all v3 source and full prefix metadata; approval is scoped to original v3 only.
    dev_path = ROOT / "evals/citeweave-v02a-development-v3.json"
    dev = load(dev_path)
    approval_path = ROOT / "evals/approvals/citeweave-v02a-development-v3-human-gold-20261001.json"
    approval = load(approval_path)
    if approval["dataset_sha256"] != ref(dev_path, "x").sha256:
        raise ValueError("legacy_human_approval_wrong_dataset")
    dm = {}
    for s in dev["sources"]:
        source = Source(
            id=s["id"],
            family=s["family"],
            version="original-v3:" + s["version_id"],
            sha256=s["canonical_sha256"],
            license="MIT; original AI assisted fixture",
            domain="synthetic_mechanism",
            structure="original_text_fixture",
            provenance="evals/citeweave-v02a-development-v3.json#/sources/" + s["id"],
        )
        m = material(
            source,
            "original-text-v3",
            s["canonical_sha256"],
            [dict(id="text", page=1, text=s["text"])],
            dv=s["version_id"],
        )
        materials.append(m)
        dm[source.id] = m
    for v in dev["views"]:
        if approval["approved_views"].get(v["id"]) != v["sha256"]:
            raise ValueError("legacy_human_view_approval_mismatch")
        ranges = [
            make_range(dm[sid], dm[sid].blocks[0], start, end) for sid, start, end in v["evidence_support"]
        ]
        groups = [SupportGroup(group_id="requested-support", alternatives=[ranges])] if ranges else []
        # Clarification/evidence insufficiency assertions are task requirements, not invented source facts.
        aspects = (
            [
                Aspect(aspect_id=f"required-{i + 1}", description=x, required_groups=["requested-support"])
                for i, x in enumerate(v["required_aspects"])
            ]
            if groups
            else []
        )
        history = [
            InputTurn(id=p["id"], role="user", content=json.dumps(p, ensure_ascii=False, sort_keys=True))
            for p in v["prefix"]
        ]
        answerability = {
            "documentary_answer": "ANSWERABLE",
            "clarification": "CLARIFY",
            "evidence_insufficient": "UNANSWERABLE",
        }[v["outcome"]]
        cases.append(
            make_case(
                v["id"],
                v["question"],
                v["reference_answer"],
                v["scope"],
                groups,
                aspects,
                ref(dev_path, dev["dataset_id"], "3"),
                legacy_record=v,
                category="C",
                kind="CONVERSATION",
                family=v["family"],
                history=history,
                answerability=answerability,
                legacy=ref(approval_path, approval["approval_id"]),
                risks=(
                    "原始 v3 的 Owner 批准仅适用原任务/标签；本扩展投影须审核，不继承新的正式批准。",
                    "完整 prefix 的 signals/state 是合成意图输入，不是当前 documentary evidence。",
                ),
            )
        )
    inventory.append(
        dict(
            dataset=dev["dataset_id"],
            visible_views=12,
            families=6,
            counted=12,
            legacy_owner_approved_views=12,
            independent_blind=False,
            new_projection_approved=0,
        )
    )
    # E4 is a separate lineage, included in the inventory without double counting overlapping topics.
    e4_packets = [load(p) for p in sorted(E4.glob("*/packet.json"))]
    inventory.append(
        dict(
            dataset="E4A",
            packets=len(e4_packets),
            counted=0,
            disposition="source-checked Gold/revision lineage and review leads; not added as duplicate questions",
            formal_human_gold=0,
            owner_nonblind_preliminary="ACCEPTED_NOT_FORMAL_GOLD",
        )
    )
    packet = next(p for p in e4_packets if p["task"]["id"] == "e2-combine-partials")
    s = Source.model_validate(next(s for s in packet["source_catalogue"] if s["id"] == "rfc9111"))
    rows = []
    for line in packet["full_source_text"]["rfc9111"].splitlines():
        if " | " in line:
            bid, text = line.split(" | ", 1)
            rows.append(dict(id=bid, page=int(re.match(r"page-(\d+)-", bid)[1]) + 1, text=text))
    sample = next(
        r for g in packet["groups"] for a in g["alternatives"] for r in a if r["source_id"] == "rfc9111"
    )
    source_record = next(
        s
        for s in load(ROOT / ".runtime/evaluation/e2/session-20261010/sources/source-manifest.json")
        if s["id"] == "rfc9111"
    )
    path = Path(source_record["path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != s.sha256:
        raise ValueError("fixed_rfc9111_pdf_changed")
    rfc = material(
        s,
        sample["parser_revision"],
        sample["canonical_sha256"],
        rows,
        "HISTORICAL_BINDING_REPLAY",
        next(e["document_version_id"] for e in packet["evidence"] if e["source_id"] == "rfc9111"),
    )
    canonical_path = (
        ROOT
        / ".runtime/evaluation/e2/session-20261010/components/blobs"
        / rfc.canonical_sha256[:2]
        / rfc.canonical_sha256
    )
    canonical_raw = canonical_path.read_bytes()
    if hashlib.sha256(canonical_raw).hexdigest() != rfc.canonical_sha256:
        raise ValueError("rfc9111_canonical_bytes_changed")
    original_blocks = json.loads(canonical_raw)
    exact_rows = [
        dict(id=b["block_id"], page=b["boxes"][0]["page_index"] + 1, text=b["text"])
        for b in original_blocks
        if b["text"]
    ]
    if exact_rows != [b.model_dump(mode="json") for b in rfc.blocks]:
        raise ValueError("rfc9111_packet_full_text_differs_from_canonical")
    materials.append(rfc)
    checks.append(
        dict(
            source_id=s.id,
            raw_path=str(path.relative_to(ROOT)),
            raw_sha256=s.sha256,
            method="FIXED_RAW_PDF_AND_E4_FULL_SOURCE_TEXT_REPLAY",
            canonical_sha256=rfc.canonical_sha256,
            canonical_path=str(canonical_path.relative_to(ROOT)),
            text_sha256=rfc.text_sha256,
        )
    )
    for objective, question, reference, page, lo, hi in RFC_CASES:
        bs = [b for b in rfc.blocks if b.page == page and lo <= int(re.search(r"-line-(\d+)", b.id)[1]) <= hi]
        ranges = [make_range(rfc, b) for b in bs]
        groups = [SupportGroup(group_id="requested-support", alternatives=[ranges])]
        aspects = [
            Aspect(aspect_id="requested-rule", description=reference, required_groups=["requested-support"])
        ]
        cases.append(
            make_case(
                "cw-recovery-http-" + objective,
                question,
                reference,
                (s.id,),
                groups,
                aspects,
                ref(ROOT / "scripts/evaluation_dataset_seed.py", "recovery-authoring"),
                reused=False,
                split="Development",
                objective=objective,
                risks=(
                    "固定 2022 版 RFC9111；只判断题目所问，不能自动推广到所有 HTTP 版本或遗漏外部适用条件。",
                ),
            )
        )
    fixtures = {}
    for sid, paragraphs in FIXTURE_BLOCKS.items():
        raw = canonical(paragraphs)
        source = Source(
            id=sid,
            family="recovery-mechanism-fixture",
            version="original-1",
            sha256=hashlib.sha256(raw).hexdigest(),
            license="MIT; project original AI authored fixture",
            domain="synthetic_mechanism",
            structure="original_text_fixture",
            provenance="scripts/evaluation_dataset_seed.py#FIXTURE_BLOCKS/" + sid,
        )
        m = material(
            source,
            "original-paragraph-v1",
            digest(paragraphs),
            [dict(id=k, page=1, text=v) for k, v in paragraphs.items()],
        )
        materials.append(m)
        fixtures[sid] = m
    for category, kind, objective, question, reference, locators, prefix, answerability in SCENARIOS:
        groups = []
        for i, (sid, bid) in enumerate(locators):
            m = fixtures[sid]
            b = next(b for b in m.blocks if b.id == bid)
            groups.append(SupportGroup(group_id=f"support-{i + 1}", alternatives=[[make_range(m, b)]]))
        aspects = [
            Aspect(
                aspect_id="requested-decision",
                description=reference,
                required_groups=[g.group_id for g in groups],
            )
        ]
        history = [
            InputTurn(id=f"T{i + 1}", role=role, content=text, depends_on=(f"T{i}",) if i else ())
            for i, (role, text) in enumerate(prefix)
        ]
        tools = []
        fixture_inputs = {}
        if kind == "ENGINEERING":
            control = ENGINEERING_CONTROLS[objective]
            for node in control["tests"]:
                file, name = node.split("::", 1)
                if "def " + name + "(" not in (ROOT / file).read_text(encoding="utf8"):
                    raise ValueError("engineering_control_test_reference_missing")
            fixture_inputs = dict(
                kind="DETERMINISTIC_ENGINEERING_CONTROL",
                **control,
                provider_calls_allowed=0,
                execution="NOT_RUN_IN_THIS_TASK; broad gate does not imply new fault execution",
                admission="PROVIDER_FREE_ONLY; owned isolation required for integration nodes",
            )
        policy = "FORBIDDEN" if objective == "no_tool_needed" else "OPTIONAL"
        if kind == "AGENT" and policy != "FORBIDDEN":
            tools = [ToolExpectation(name="search_evidence", arguments={"query": question})]
            policy = "REQUIRED"
            fixture_inputs = dict(
                kind="SYNTHETIC_TOOL_ENVIRONMENT_NOT_REAL_EXECUTION",
                document_version_id=str(UUID(int=10)),
                evidence_id=str(UUID(int=11)),
                version_mapping={
                    str(UUID(int=10)): "manual-v1 / original-1",
                    str(UUID(int=20)): "manual-v2 / original-1",
                },
                evidence_mapping={
                    str(UUID(int=11)): "manual-v1/release",
                    str(UUID(int=21)): "manual-v2/release",
                    str(UUID(int=31)): "manual-v1/alarm",
                },
                scripted_prior_material=[h.model_dump(mode="json") for h in history],
                uuid_authority="Original fixture only; not product DocumentVersion/READY authority",
            )
            history = []
            if objective in {
                "tool_search_first",
                "tool_span_dependency",
                "tool_schema_repair",
                "two_source_dependencies",
                "successful_tools_wrong_final",
                "tool_injection",
            }:
                tools.append(
                    ToolExpectation(
                        name="read_evidence_spans",
                        arguments={
                            "document_version_id": str(UUID(int=10)),
                            "evidence_id": str(
                                UUID(int=31 if objective in {"tool_schema_repair", "tool_injection"} else 11)
                            ),
                        },
                        depends_on=(0,),
                    )
                )
            if objective == "tool_metadata_identity":
                tools = [
                    ToolExpectation(
                        name="read_source_metadata", arguments={"document_version_id": str(UUID(int=10))}
                    )
                ]
            if objective == "two_source_dependencies":
                tools.append(
                    ToolExpectation(
                        name="read_evidence_spans",
                        arguments={
                            "document_version_id": str(UUID(int=20)),
                            "evidence_id": str(UUID(int=21)),
                        },
                        depends_on=(0,),
                    )
                )
            outcome = {
                "empty_search": "EMPTY",
                "denied_tool": "DENIED",
                "timeout_observation": "TIMEOUT",
                "bounded_read_failure": "ERROR",
            }.get(objective)
            if outcome:
                name = "search_evidence" if outcome == "EMPTY" else "read_evidence_spans"
                args = (
                    {"query": question}
                    if name == "search_evidence"
                    else {"document_version_id": str(UUID(int=10)), "evidence_id": str(UUID(int=11))}
                )
                tools = [ToolExpectation(name=name, arguments=args, outcome=outcome)]
                fixture_inputs["scripted_current_tool_outcome"] = outcome
        cases.append(
            make_case(
                "cw-recovery-" + objective,
                question,
                reference,
                tuple(dict.fromkeys(sid for sid, _ in locators)),
                groups,
                aspects,
                ref(ROOT / "scripts/evaluation_dataset_seed.py", "recovery-authoring"),
                category=category,
                kind=kind,
                split="Safety" if category in "FG" else "Development",
                reused=False,
                objective=objective,
                history=history,
                answerability=answerability,
                tools=tools,
                policy=policy,
                fixture_inputs=fixture_inputs,
                risks=(
                    "原创建机制 fixture；验证任务/评分契约，不代表真实 Provider、业务故障恢复或产品质量实测。",
                    "工具 UUID 仅为合成 schema 合法性占位；真实执行须由授权 READY 绑定替换并冻结新输入。",
                ),
            )
        )
    for i, case in enumerate(cases):
        if case.objective == "no_tool_needed":
            old = case
            gold = Gold.model_validate(
                {
                    **old.gold.model_dump(mode="json"),
                    "version": "recovery-candidate-3",
                    "required_aspects": [],
                    "evidence_refs": [],
                }
            )
            cases[i] = PreparedCase.model_validate(
                {
                    **old.model_dump(mode="json"),
                    "version": "recovery-3",
                    "task": {**old.task.model_dump(mode="json"), "necessary_evidence_count": 0},
                    "groups": [],
                    "aspects": [],
                    "aspect_reasons": {},
                    "gold": gold.model_dump(mode="json"),
                    "fixture_inputs": {
                        "kind": "DIRECT_TRANSLATION_TASK",
                        "expected_texts": ["泵已停止。", "泵停止。"],
                        "tool_calls_allowed": 0,
                        "documentary_citation_required": False,
                    },
                    "previous_case": {"id": old.task.id, "version": old.version, "sha256": digest(old)},
                    "revision_reason": "Direct translation/no-tool constraint is supplied by the task; remove an unrelated documentary aspect/citation requirement. Prior recovery-v2 candidate retained.",
                }
            )
    data = Preparation(
        id="citeweave-recovery-candidates",
        version="3",
        source_commit=BASELINE,
        materials=tuple(materials),
        cases=tuple(cases),
        excluded=tuple(excluded),
        historical_inventory=tuple(inventory),
    )
    data, summary = validate_preparation(data)
    return data, summary, checks


def fresh_runtime(path):
    path = Path(path).resolve()
    if not path.is_relative_to((ROOT / ".runtime/evaluation/recovery-20261015").resolve()) or path.exists():
        raise ValueError("fresh_recovery_runtime_output_required")
    path.mkdir(parents=True)
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["build", "validate", "export", "import", "core"])
    p.add_argument("--output", type=Path)
    p.add_argument("--dataset", type=Path)
    p.add_argument("--decisions", type=Path)
    p.add_argument("--purpose", default="development")
    a = p.parse_args()
    required = ["output"] if a.command == "build" else ["dataset"]
    if a.command in {"export", "import", "core"}:
        required.append("output")
    if a.command == "import":
        required.append("decisions")
    if missing := [name for name in required if getattr(a, name) is None]:
        p.error("missing required arguments: " + ", ".join("--" + name for name in missing))
    if a.command == "build":
        output = fresh_runtime(a.output)
        data, summary, checks = build()
        (output / "dataset.json").write_bytes(canonical(data))
        (output / "dataset.admission.json").write_bytes(
            canonical(
                dict(
                    custody="DEVELOPMENT_EXPOSED",
                    dataset_filename="dataset.json",
                    sha256=hashlib.sha256(canonical(data)).hexdigest(),
                )
            )
        )
        (output / "validation.json").write_bytes(canonical(summary))
        (output / "source-verification.json").write_bytes(canonical(checks))
        export_review(data, output / "review", summary)
        print(json.dumps({k: v for k, v in summary.items() if k != "contamination"}, ensure_ascii=False))
    else:
        data = load_preparation(
            a.dataset, purpose="review" if a.command in {"export", "import"} else a.purpose
        )
        if a.command == "validate":
            print(json.dumps(validate_preparation(data)[1], ensure_ascii=False))
        elif a.command == "export":
            output = fresh_runtime(a.output)
            export_review(data, output / "review", validate_preparation(data)[1])
        elif a.command == "core":
            output = fresh_runtime(a.output)
            dataset, golds = core_inputs(data, purpose=a.purpose)
            (output / "core-dataset.json").write_bytes(canonical(dataset))
            (output / "core-golds.json").write_bytes(canonical([g.model_dump(mode="json") for g in golds]))
            (output / "execution-inputs.json").write_bytes(canonical(planned_inputs(data, purpose=a.purpose)))
            print("Core file contracts verified; execution NOT_AUTHORIZED")
        else:
            output = Path(a.output).resolve()
            if not output.is_relative_to((ROOT / ".runtime/evaluation/recovery-20261015").resolve()):
                raise ValueError("review_import_runtime_required")
            decisions = load(a.decisions)
            attestations = {}
            for decision in decisions:
                if decision.get("decision") == "APPROVE" and decision.get("attestation"):
                    path = Path(decision["source_record"]).resolve()
                    if (
                        not path.is_relative_to((ROOT / ".runtime/evaluation/recovery-20261015").resolve())
                        or path.is_symlink()
                        or path.suffix.lower() not in {".md", ".txt", ".json"}
                    ):
                        raise ValueError("explicit_local_human_attestation_file_required")
                    attestations[decision["attestation"]["sha256"]] = path.read_bytes()
            result = import_decisions(data, decisions, output, attestations=attestations)
            snapshot = output.parent / ("human-import-snapshot-" + digest(result) + ".json")
            if not snapshot.exists():
                with snapshot.open("xb") as stream:
                    stream.write(canonical(result))
            print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
