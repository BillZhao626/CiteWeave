"""Apply two exact Owner decisions and build exposed technical development data.

Reuses Preparation, GoldPolicy, Core exports, review/import and report slicing.
No provider dispatch, Test reader, service startup or business writes.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from evaluation_dataset_recovery import make_case, make_range, material
from evaluation_policy_revision import changes
from primary_domain_seed import CANDIDATES

from citeweave.evaluation.foundation.contracts import ArtifactRef, Source, canonical, digest
from citeweave.evaluation.foundation.corpus_alignment import (
    ScopeBinding,
    ScopeManifest,
    scope_inventory,
    validate_review_plan,
    validate_scopes,
)
from citeweave.evaluation.foundation.dataset_preparation import (
    InputTurn,
    Preparation,
    core_inputs,
    load_preparation,
    planned_inputs,
    validate_preparation,
)
from citeweave.evaluation.foundation.dataset_review import export_review, verify_review
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.gold_policy import (
    AspectObligation,
    GoldPolicy,
    ToolLifecycle,
    policy_rubric,
    validate_policy,
)
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup
from citeweave.settings import ROOT

BASE = ROOT / ".runtime/evaluation/recovery-20261015/corpus-alignment-20261015"
OLD = ROOT / ".runtime/evaluation/recovery-20261015/policy-revision-20261015/final-candidate-v4-r2"
OLD_SHA = "14bb13cc98ae1f4ccf84b7bf04d8eaf46d444ed5b38a52c19b0331c4a607cc87"
FINAL_IDS = ("cw-recovery-conditional_migration", "cw-recovery-two_source_dependencies")


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical(value))


def final_decisions(original, request_sha):
    raw = original.model_dump(mode="json")
    rows = {c["task"]["id"]: c for c in raw["cases"]}
    decisions = []
    for identity in FINAL_IDS:
        old = next(c for c in original.cases if c.task.id == identity)
        case = rows[identity]
        old_groups = {g.group_id: g for g in old.groups}
        # Gold evidence changes at the group binding layer; immutable source spans remain exact.
        old_source = next(g for g in old.groups if g.alternatives[0][0].source_id == "manual-v1")
        new_source = next(g for g in old.groups if g.alternatives[0][0].source_id == "manual-v2")
        case["groups"] = [
            dict(
                group_id="revision-1-checks", alternatives=old_source.model_dump(mode="json")["alternatives"]
            ),
            dict(
                group_id="revision-2-retention-permit-scope",
                alternatives=new_source.model_dump(mode="json")["alternatives"],
            ),
        ]
        both = ["revision-1-checks", "revision-2-retention-permit-scope"]
        if identity.endswith("conditional_migration"):
            entries = [
                ("current-denial", "当前不能释放：已知未停泵，这一未满足条件已足以否定。", both),
            ]
            reference = (
                "不能释放。Revision 2适用于已明确迁移的该设备，保留停泵和确认零压两项检查，"
                "另须已记录隔离许可。本题已记录许可，但明确未停泵，仅此已足以否定释放。"
                "题目未提供是否已确认零压，不能将它判定为已满足或未满足。"
            )
            optional = [
                "最小充分正确答案为‘不能，尚未停泵。’；不要求为否定判断复述全部条件。",
                "零压、许可及Revision 2适用范围保留为来源约束；若展开条件须准确，但不另设题外必答片段。",
                "不得额外要求讨论旧版记录检查动作是否被继承。",
            ]
            forbidden = [
                "不得因许可已记录就允许释放。",
                "不得把零压未知判成已满足或未满足。",
                "不得因未讨论旧记录继承而扣分。",
            ]
            result = "OWNER_FINAL_DECISION_APPLIED_CURRENT_DENIAL_SUFFICIENT"
        else:
            entries = [
                ("pump-stopped", "Revision 1要求停泵，Revision 2明确保留该检查。", both),
                ("zero-pressure", "Revision 1要求确认零压，Revision 2明确保留该检查。", both),
                (
                    "historical-recording",
                    "Revision 1明确要求释放前记录两项检查，这是旧版历史事实。",
                    ["revision-1-checks"],
                ),
                ("new-permit", "Revision 2新增已记录的隔离许可。", ["revision-2-retention-permit-scope"]),
                ("migration-scope", "Revision 2仅对明确迁移的设备覆盖Revision 1；新许可不替代两检查。", both),
                (
                    "recording-ambiguity",
                    "列全部条件时须披露：retains both checks未明确说明是否完整继承旧版记录动作；不能断言必然继承，也不能断言已取消。",
                    both,
                ),
            ]
            reference = " ".join(e[1] for e in entries)
            optional = [
                "可用等价文字说明记录动作的原文歧义，不要求固定术语。",
                "不得把新版必然继承记录动作设为无争议硬评分条件。",
            ]
            forbidden = [
                "不得把新版记录动作必然继承当作确定事实。",
                "不得反向声称新版已经取消记录要求。",
                "不得把新许可替代停泵或零压检查。",
            ]
            result = "OWNER_FINAL_DECISION_APPLIED_HISTORICAL_RECORDING_WITH_EXPLICIT_AMBIGUITY"
        case["aspects"] = [dict(aspect_id=k, description=text, required_groups=g) for k, text, g in entries]
        case["version"] = "owner-final-5"
        case["previous_case"] = dict(id=identity, version=old.version, sha256=digest(old))
        case["revision_reason"] = (
            "Actual Owner final semantic decision in current request; original v4 retained; request SHA "
            + request_sha
        )
        case["gold"].update(
            version="owner-final-gold-5",
            reference=reference,
            required_aspects=[k for k, _, _ in entries],
            evidence_refs=[digest(g) for g in case["groups"]],
        )
        case["aspect_reasons"] = {
            k: "Owner本轮明确裁决；仅按原问题要求评价：" + text for k, text, _ in entries
        }
        case["alternatives"] += optional
        case["forbidden_claims"] += forbidden
        case["review_risks"] = [
            "Owner已对本题语义边界作最终决定；未声明外部签名、个人身份、精确决定时间或独立专家审批。",
            "Core正式APPROVE导入所需完整核查声明未提供；本sidecar记录真实裁决，不能扩展批准范围。",
        ]
        case["refusal_boundary"] = (
            "停泵未满足足以否定；零压状态未知。"
            if identity.endswith("conditional_migration")
            else "记录继承歧义必须披露；不能以歧义否认其他明确条件。"
        )
        if {digest(r) for g in old_groups.values() for a in g.alternatives for r in a} != {
            digest(r) for g in case["groups"] for a in g["alternatives"] for r in a
        }:
            raise ValueError("owner_revision_cannot_mutate_source_spans")
        decisions.append(
            dict(
                case_id=identity,
                decision=result,
                source_request_sha256=request_sha,
                source="owner-request-original.txt, sections II.1 / II.2; actual current user attachment",
                reviewer_identity=None,
                external_signature=None,
                decision_timestamp=None,
                independent_expert_approval=False,
                old_case_sha256=digest(old),
                old_gold=old.gold.model_dump(mode="json"),
                new_gold=case["gold"],
                original_question=old.task.question,
                original_history=[h.model_dump(mode="json") for h in old.history],
                new_case_sha256=digest(case),
                differences=changes(old.model_dump(mode="json"), case),
                formal_core_approval_imported=False,
            )
        )
    raw["version"] = "5"
    return validate_preparation(raw)[0], decisions


def build_primary(parsed, commit):
    records = load(parsed / "sources.json")
    acquired = load(parsed.parent / "acquisition-01/acquisition.json")
    present = {r["source_id"] for r in records}
    records += [r for r in acquired if r["source_id"] not in present]
    if len(records) != 11:
        raise ValueError("official_source_inventory_incomplete")
    materials = []
    for row in records:
        if row["admission"] != "ADMITTED_WITH_ATTRIBUTION":
            continue
        blocks = load(parsed / (row["source_id"] + ".pages.json"))
        if (
            digest(blocks) != row["canonical_sha256"]
            or hashlib.sha256((ROOT / row["raw_local_path"]).read_bytes()).hexdigest() != row["sha256"]
        ):
            raise ValueError("parsed_official_bytes_changed")
        source = Source(
            id="primary-" + row["source_id"],
            family=row["source_id"],
            version=row["version"],
            sha256=row["sha256"],
            license="IETF Trust Legal Provisions 3.c: unmodified attributed source portions; all original notices retained; original Chinese commentary separate from the standard"
            if row["source_id"].startswith("rfc")
            else row["rights"],
            domain="internet_protocols",
            structure="fixed_pdf",
            provenance=row["url"],
        )
        materials.append(material(source, row["parser"], row["canonical_sha256"], blocks))
    by_id = {m.source.id.removeprefix("primary-"): m for m in materials}
    origin = ArtifactRef(
        id="primary-domain-original-chinese-authoring",
        version="1",
        sha256=hashlib.sha256((ROOT / "scripts/primary_domain_seed.py").read_bytes()).hexdigest(),
    )
    cases, checks = [], []
    for spec in CANDIDATES:
        groups = []
        for i, (sid, page) in enumerate(spec["evidence"]):
            m = by_id[sid]
            block = next(b for b in m.blocks if b.page == page)
            # Full physical page is the quote boundary; page context includes modal words,
            # exceptions, tables and notes instead of guessed paragraph reconstruction.
            span = make_range(m, block)
            groups.append(SupportGroup(group_id=f"source-page-{i + 1}", alternatives=[[span]]))
            checks.append(
                dict(
                    case_id="cw-primary-" + spec["topic"],
                    source_id=m.source.id,
                    physical_pdf_page=page,
                    span=span.model_dump(mode="json"),
                    physical_status="VERIFIED_FIXED_COORDINATE_EXTRACT",
                    semantic_status="AI_SOURCE_CHECKED_HUMAN_PENDING",
                    precision="FULL_PAGE_RANGE; precise offsets are in this canonical page, not product READY offsets",
                )
            )
        aspects = [
            Aspect(aspect_id=k, description=text, required_groups=[f"source-page-{i + 1}" for i in required])
            for k, text, required in spec["aspects"]
        ]
        history = [
            InputTurn(id=f"T{i + 1}", role=role, content=text, depends_on=(f"T{i}",) if i else ())
            for i, (role, text) in enumerate(spec["history"])
        ]
        tools = (
            [dict(name="search_evidence", arguments={"query": spec["question"]})]
            if spec["kind"] == "AGENT"
            else []
        )
        case = make_case(
            "cw-primary-" + spec["topic"],
            spec["question"],
            " ".join(a.description for a in aspects),
            tuple(dict.fromkeys("primary-" + sid for sid, _ in spec["evidence"])),
            groups,
            aspects,
            origin,
            category="D"
            if spec["kind"] == "AGENT"
            else "C"
            if history
            else "B"
            if spec["dependency"].startswith("CROSS_DOCUMENT")
            else "A",
            kind=spec["kind"],
            split="Development",
            reused=False,
            history=history,
            objective=spec["topic"],
            answerability=spec["answerability"],
            tools=tools,
            policy="REQUIRED" if tools else "OPTIONAL",
            fixture_inputs={
                "kind": "REAL_DOCUMENT_TASK_PLANNING_ONLY",
                "ready_binding": "ABSENT_NOT_AUTHORIZED",
                "span_id_policy": "Use only IDs from actual authorized search; no placeholder DocumentVersion UUIDs",
                "actual_tool_trace": None,
            }
            if tools
            else {},
            risks=(
                "AI起草并逐页读源核对；尚未由真实Human逐题批准。",
                spec["reason"],
                "完整页证据范围可能较宽；检索粒度和公式/表格语义需在真实解析/索引阶段单独检验。",
            ),
        )
        raw = case.model_dump(mode="json")
        raw.update(
            version="primary-development-1",
            difficulty_reason=spec["reason"],
            refusal_boundary=spec["boundary"],
            forbidden_claims=[spec["forbidden"]],
            revision_reason="New exposed technical development candidate; no prior candidate; AI_DRAFT / AI_SOURCE_CHECKED / HUMAN_PENDING",
        )
        raw["gold"]["version"] = "primary-proposed-gold-1"
        cases.append(raw)
    data = Preparation.model_validate(
        dict(
            id="citeweave-primary-domain-development",
            version="1",
            source_commit=commit,
            materials=materials,
            cases=cases,
            historical_inventory=[
                dict(status="NEW_EXPOSED_DEVELOPMENT_NOT_TEST", authoring=origin.model_dump(mode="json"))
            ],
            excluded=[
                dict(source_id=r["source_id"], reason=r["admission"])
                for r in records
                if r["admission"].startswith("BLOCKED")
            ],
        )
    )
    return validate_preparation(data)[0], checks


def case_policy(case, capability, reason, old_policy=None):
    if old_policy is not None and old_policy["case"]["sha256"] == digest(case):
        return validate_policy(case, GoldPolicy.model_validate(old_policy))
    raw = (
        old_policy
        if old_policy is not None
        else GoldPolicy(
            case=ArtifactRef(id=case.task.id, version=case.version, sha256=digest(case)),
            gold=artifact_ref(case.gold),
            rubric=artifact_ref(policy_rubric()),
            obligations=(),
            capability=capability,
            dependency_reason=reason,
            tool_lifecycle=ToolLifecycle(pre_call=case.tool_policy) if case.case_kind == "AGENT" else None,
        ).model_dump(mode="json")
    )
    raw.update(
        case=dict(id=case.task.id, version=case.version, sha256=digest(case)),
        gold=artifact_ref(case.gold).model_dump(mode="json"),
        obligations=[
            AspectObligation(
                aspect_id=a.aspect_id, question_anchor=case.task.question, scope_reason=reason
            ).model_dump(mode="json")
            for a in case.aspects
        ],
        optional_details=list(case.alternatives),
        dependency_reason=reason,
    )
    return validate_policy(case, GoldPolicy.model_validate(raw))


def save_dataset(data, target):
    write(target / "dataset.json", data)
    write(
        target / "dataset.admission.json",
        dict(custody="DEVELOPMENT_EXPOSED", dataset_filename="dataset.json", sha256=digest(data)),
    )
    write(target / "validation.json", validate_preparation(data)[1])


def export_core(data, contracts, output):
    for purpose in ("development", "regression", "safety", "engineering"):
        selected = [
            c
            for c in data.cases
            if c.split
            == {
                "development": "Development",
                "regression": "Regression",
                "safety": "Safety",
                "engineering": "Safety",
            }[purpose]
            and (c.case_kind == "ENGINEERING") == (purpose == "engineering")
        ]
        if not selected:
            continue
        core, golds = core_inputs(data, purpose=purpose)
        target = output / ("core-" + purpose)
        write(target / "core-dataset.json", core)
        write(target / "core-golds.json", [g.model_dump(mode="json") for g in golds])
        write(target / "execution-inputs.json", planned_inputs(data, purpose=purpose))
        write(target / "gold-policies.json", [contracts[c.task.id] for c in selected])
        write(target / "rubric.json", policy_rubric())


def audit_sources(data):
    real = {m.source.id for m in data.materials if m.source.domain != "synthetic_mechanism"}
    development = [c for c in data.cases if c.split == "Development"]
    real_cases = [c for c in data.cases if set(c.task.source_ids) <= real and c.task.source_ids]
    dev_real = [c for c in development if c in real_cases]
    return dict(
        material_records=len(data.materials),
        real_material_records=len(real),
        real_unique_raw_sha256=len({m.source.sha256 for m in data.materials if m.source.id in real}),
        synthetic_material_records=len(data.materials) - len(real),
        views=len(data.cases),
        real_document_views=len(real_cases),
        synthetic_views=len(data.cases) - len(real_cases),
        development_views=len(development),
        development_real_views=len(dev_real),
        development_real_ratio=len(dev_real) / len(development) if development else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--parsed", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(BASE.resolve()):
        raise ValueError("fresh_owned_alignment_output_required")
    if hashlib.sha256((OLD / "dataset.json").read_bytes()).hexdigest() != OLD_SHA:
        raise ValueError("frozen_v4_dataset_changed")
    original = load_preparation(OLD / "dataset.json", purpose="review")
    # Verify the frozen review package as a historical identity check, not a repeat semantic audit.
    old_review = verify_review(OLD / "review")
    request_bytes = args.request.read_bytes()
    request_sha = hashlib.sha256(request_bytes).hexdigest()
    revised, decisions = final_decisions(original, request_sha)
    primary, checks = build_primary(args.parsed, args.commit)
    raw = revised.model_dump(mode="json")
    raw.update(
        source_commit=args.commit,
        materials=[*raw["materials"], *primary.model_dump(mode="json")["materials"]],
        cases=[*raw["cases"], *primary.model_dump(mode="json")["cases"]],
    )
    combined, summary = validate_preparation(raw)
    prior_policies = {p["case"]["id"]: p for p in load(OLD / "policy-review.json")["contracts"]}
    old_notes = {r["case_id"]: r for r in load(OLD / "policy-review.json")["rows"]}
    seed = {"cw-primary-" + s["topic"]: s for s in CANDIDATES}
    policies, bindings, case_notes = {}, [], {}
    for case in combined.cases:
        new = case.task.id in seed
        synthetic = case.task.id not in seed and any(
            m.source.domain == "synthetic_mechanism"
            for m in combined.materials
            if m.source.id in case.task.source_ids
        )
        scope = (
            "PRIMARY_DOMAIN_QUALITY" if new else "MECHANISM_REGRESSION" if synthetic else "EXPOSED_REGRESSION"
        )
        reason = (
            seed[case.task.id]["reason"]
            if new
            else "Original synthetic mechanism preserved separately"
            if synthetic
            else "Existing exposed official-document regression; original identity retained, never independent Test"
        )
        capability = (
            "AGENT_TASK"
            if case.case_kind == "AGENT"
            else "CONVERSATION_STATE"
            if case.history
            else "JOINT_REASONING"
            if new and seed[case.task.id]["dependency"].startswith("CROSS_DOCUMENT")
            else "MULTI_DOCUMENT_EXTRACTION"
            if new and len(case.task.source_ids) > 1
            else "FACT_EXTRACTION"
        )
        policies[case.task.id] = case_policy(
            case, capability, reason, prior_policies.get(case.task.id)
        ).model_dump(mode="json")
        bindings.append(
            ScopeBinding(
                case=ArtifactRef(id=case.task.id, version=case.version, sha256=digest(case)),
                scope=scope,
                reason=reason,
                provenance="ORIGINAL_SYNTHETIC_MECHANISM" if synthetic else "OFFICIAL_TECHNICAL_DOCUMENT",
            )
        )
        decision = next((d for d in decisions if d["case_id"] == case.task.id), None)
        case_notes[case.task.id] = dict(
            scope=scope,
            owner_final_decision=decision,
            previous_version="NONE_NEW_CANDIDATE"
            if new
            else "UNCHANGED_V4"
            if not decision
            else decision["old_case_sha256"],
            ai_review="AI_DRAFT / AI_SOURCE_CHECKED / HUMAN_PENDING"
            if new
            else "No new semantic re-audit; prior audit retained"
            if not decision
            else "Exact current Owner semantic boundary applied; formal Core approval not fabricated",
            inference_type=seed[case.task.id]["dependency"]
            if new
            else prior_policies[case.task.id]["capability"],
            actual_status="NOT_RUN",
            actual_input=None,
            actual_answer=None,
            actual_context=None,
            actual_tool_trace=None,
        )
    scopes = validate_scopes(
        combined, ScopeManifest(dataset_sha256=digest(combined), bindings=tuple(bindings))
    )
    inventory = scope_inventory(combined, scopes)
    groups = [
        dict(title="1. 两项最终Owner裁决与实际差异", case_ids=list(FINAL_IDS)),
        dict(title="2. 新增真实通信技术主开发候选", case_ids=[c.task.id for c in primary.cases]),
        dict(title="3. 已曝光通信高风险Gold（此前变更记录）", case_ids=[]),
        dict(title="4. 关键多轮、Agent及安全机制", case_ids=[]),
        dict(title="5. 其余历史曝光回归（99项NO_CHANGE无需重新全审）", case_ids=[]),
    ]
    assigned = set(FINAL_IDS) | set(seed)
    family_target = {}
    for case in combined.cases:
        if case.task.id in assigned:
            continue
        record = old_notes[case.task.id]
        target = (
            2
            if record["telecom"] and record["gold_changed"]
            else 3
            if case.case_kind in {"CONVERSATION", "AGENT"}
            else 4
        )
        family_target[case.task.family_id] = min(target, family_target.get(case.task.family_id, 4))
    for case in combined.cases:
        if case.task.id not in assigned:
            groups[family_target[case.task.family_id]]["case_ids"].append(case.task.id)
    parsed_sources = load(args.parsed / "sources.json")
    acquired_sources = load(args.parsed.parent / "acquisition-01/acquisition.json")
    source_map = {r["source_id"]: r for r in acquired_sources}
    source_map.update({r["source_id"]: r for r in parsed_sources})
    parser_failures = load(args.parsed / "parse-failures.json")
    plan = dict(
        revision="corpus-alignment-review-plan-v1",
        dataset_sha256=digest(combined),
        owner_decisions=decisions,
        owner_request_source=dict(
            filename="owner-request-original.txt", sha256=request_sha, text=request_bytes.decode("utf8")
        ),
        priority_groups=groups,
        case_notes=case_notes,
        scope_inventory=inventory,
        source_acquisition_and_rights=list(source_map.values()),
        parser_failures=parser_failures,
        representative_distribution=dict(
            before=audit_sources(original), after=audit_sources(combined), primary=audit_sources(primary)
        ),
        next_execution=dict(
            status="NOT_AUTHORIZED",
            human_gold="NEW_PRIMARY_PENDING",
            model="NOT_FROZEN",
            ready_index="ABSENT",
            budget="UNSET",
            independent_test="UNOPENED_NOT_NEEDED_FOR_EXPOSED_DEVELOPMENT",
        ),
        source_rights="Only previously admitted or explicitly licensed commentary sources exported; restricted ETSI/ITU PDF text excluded",
        human_status=f"Two actual Owner semantic decisions recorded; {len(primary.cases)} new AI Gold pending; no invented formal import/independent approval",
        provider_calls=0,
    )
    validate_review_plan(combined, plan)
    output.mkdir(parents=True)
    (output / "owner-request-original.txt").write_bytes(request_bytes)
    save_dataset(combined, output)
    save_dataset(primary, output / "PRIMARY_DOMAIN_DATASET_VNEXT")
    write(output / "owner-final-decisions.json", decisions)
    write(output / "scope-manifest.json", scopes)
    write(output / "scope-inventory.json", inventory)
    primary_ids = {c.task.id for c in primary.cases}
    primary_scopes = validate_scopes(
        primary,
        ScopeManifest(
            dataset_sha256=digest(primary),
            bindings=tuple(b for b in scopes.bindings if b.case.id in primary_ids),
        ),
    )
    write(output / "PRIMARY_DOMAIN_DATASET_VNEXT/scope-manifest.json", primary_scopes)
    write(
        output / "PRIMARY_DOMAIN_DATASET_VNEXT/scope-inventory.json", scope_inventory(primary, primary_scopes)
    )
    write(output / "gold-policies.json", list(policies.values()))
    write(output / "primary-evidence-source-checks.json", checks)
    write(output / "source-catalogue.json", list(source_map.values()))
    write(output / "parse-failures.json", parser_failures)
    write(
        output / "source-verification.json",
        [
            *load(OLD / "source-verification.json"),
            *[
                dict(
                    source_id="primary-" + r["source_id"],
                    raw_path=r["raw_local_path"],
                    raw_sha256=r["sha256"],
                    method="OFFICIAL_FIXED_PDF_COORDINATE_EXTRACTION",
                    canonical_sha256=r["canonical_sha256"],
                )
                for r in parsed_sources
                if r["admission"] == "ADMITTED_WITH_ATTRIBUTION"
            ],
        ],
    )
    write(
        output / "representative-corpus-audit.json",
        dict(
            before=audit_sources(original),
            after=audit_sources(combined),
            primary=audit_sources(primary),
            primary_kinds=dict(Counter(c.case_kind for c in primary.cases)),
            primary_answerability=dict(Counter(c.answerability for c in primary.cases)),
            primary_dependency=dict(Counter(s["dependency"] for s in CANDIDATES)),
        ),
    )
    export_core(primary, policies, output / "PRIMARY_DOMAIN_DATASET_VNEXT")
    export_core(combined, policies, output)
    review_receipt = export_review(combined, output / "HUMAN_REVIEW_PACK_VNEXT", review_plan=plan)
    write(output / "review-verification.json", review_receipt)
    if original.materials != revised.materials or any(
        a != b for a, b in zip(original.cases, revised.cases, strict=True) if a.task.id not in FINAL_IDS
    ):
        raise ValueError("unrelated_v4_case_or_material_changed")
    write(
        output / "preservation.json",
        dict(
            original_dataset_sha256=OLD_SHA,
            original_review=old_review,
            final_original_review=verify_review(OLD / "review"),
            unchanged_cases=180,
            original_materials_unchanged=True,
            original_source_spans_unchanged=True,
            protected_content_read=0,
            historical_paid_receipts="NOT_READ_NOT_REWRITTEN",
            provider_calls=0,
        ),
    )
    print(
        json.dumps(
            dict(
                views=len(combined.cases),
                new_primary=len(primary.cases),
                owner_semantic_decisions=2,
                new_human_gold_pending=len(primary.cases),
                review=review_receipt,
                scopes=inventory["scopes"],
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
