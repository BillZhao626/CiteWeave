"""Narrow, append-only revision of the 33 frozen v5 primary candidates."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median

from primary_domain_alignment import case_policy, export_core, save_dataset, write
from primary_evidence_precision_seed import CHANGES, CLAUSES, DISPUTES, LINKS, OPTIONAL, OPTIONAL_NOTES

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.corpus_alignment import ScopeManifest, scope_inventory, validate_scopes
from citeweave.evaluation.foundation.dataset_preparation import (
    Preparation,
    load_preparation,
    validate_preparation,
)
from citeweave.evaluation.foundation.dataset_review import export_review
from citeweave.evaluation.foundation.evidence_precision import locate_clause, validate_precision
from citeweave.settings import ROOT

BASE = ROOT / ".runtime/evaluation/recovery-20261015/corpus-alignment-20261015/final-candidate-v5-r3"
BASE_SHA = "508ef4e1e7e19202e5925be52a2e284d477ac4bb2506bbba55399e3f10e2404f"
PRIMARY_SHA = "5a9ac4dc5d98a991df228c98ea1d17883be58ecbbfced861501c95a8afff7dc8"


def file_inventory(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def execution_class(case):
    return (
        "SOURCE_VERSION_GOVERNANCE"
        if case.objective == "tcp-version-source-identity"
        else "AGENT_TOOL_TASK"
        if case.case_kind == "AGENT"
        else "MULTI_TURN_RETRIEVAL"
        if case.case_kind == "CONVERSATION"
        else "SINGLE_TURN_RETRIEVAL"
    )


def revise(data):
    materials = {m.source.family: m for m in data.materials if m.source.id.startswith("primary-")}
    spans = {key: locate_clause(materials[s], p, a, z) for key, (s, p, a, z) in CLAUSES.items()}
    raw = data.model_dump(mode="json")
    rows, diffs, audits = [], [], []
    for old, case in zip(data.cases, raw["cases"], strict=True):
        topic = old.objective
        if old.task.id != "cw-primary-" + topic:
            continue
        edits = CHANGES.get(topic, {})
        descriptions = {a.aspect_id: a.description for a in old.aspects}
        descriptions.update(edits)
        case["aspects"] = [
            dict(aspect_id=k, description=descriptions[k], required_groups=["precise-" + k])
            for k in LINKS[topic]
            if descriptions[k] is not None
        ]
        case["groups"] = []
        for aspect, keys in LINKS[topic].items():
            alternatives = keys if isinstance(keys[0], list) else [keys]
            case["groups"].append(
                dict(
                    group_id="precise-" + aspect,
                    alternatives=[
                        [spans[k].model_dump(mode="json") for k in alternative]
                        for alternative in alternatives
                    ],
                )
            )
        case["version"] = "primary-precision-2"
        case["previous_case"] = dict(id=old.task.id, version=old.version, sha256=digest(old))
        case["revision_reason"] = (
            "Targeted necessary-aspect audit and exact-clause proposal; immutable v5 whole-page Gold retained in version-diff; HUMAN_REVIEW_PENDING"
        )
        case["gold"].update(
            version="primary-precision-gold-2",
            required_aspects=[a["aspect_id"] for a in case["aspects"]],
            reference=" ".join(a["description"] for a in case["aspects"]),
            evidence_refs=[digest(g) for g in case["groups"]],
        )
        case["aspect_reasons"] = {
            a[
                "aspect_id"
            ]: "原问题要求的最少结论；精确组内各条款为AND，组内备选为OR。物理定位已核验，语义与最小充分性仍待Human确认。"
            for a in case["aspects"]
        }
        if topic in OPTIONAL_NOTES:
            case["alternatives"].append(OPTIONAL_NOTES[topic])
        case["review_risks"] = [
            "AI_SOURCE_CHECKED / HUMAN_REVIEW_PENDING；精确原文物理有效不等于语义支持或检索命中。",
            DISPUTES.get(
                topic, "请核对主体、前提、否定、规范强度、例外、版本及跨条款依赖；未发现新增特定语义冲突。"
            ),
        ]
        if topic == "quic-pto-calculation":
            case["difficulty_reason"] = "区分公式代入与握手确认后的包号空间生命周期；退避不是本题必答。"
        case["task"]["necessary_evidence_count"] = len(case["groups"])
        needed_sources = {r["source_id"] for g in case["groups"] for a in g["alternatives"] for r in a}
        sources = [s for s in old.task.source_ids if s in needed_sources] + sorted(
            needed_sources - set(old.task.source_ids)
        )
        # Additional PTO lifecycle clauses use an already admitted PDF, never a new corpus source.
        case["task"].update(source_ids=sources, source_groups=sources, correlation_keys=sources)
        new_ranges = {digest(r): r for g in case["groups"] for a in g["alternatives"] for r in a}
        optional = {digest(spans[k]): spans[k].model_dump(mode="json") for k in OPTIONAL.get(topic, [])}
        legacy = []
        for group in old.groups:
            for alternative in group.alternatives:
                for parent in alternative:
                    children = [
                        dict(kind=kind, span_sha256=key)
                        for kind, ranges in (("NECESSARY", new_ranges), ("OPTIONAL", optional))
                        for key, child in ranges.items()
                        if child["source_id"] == parent.source_id and child["block_id"] == parent.block_id
                    ]
                    legacy.append(
                        dict(
                            original_group_id=group.group_id,
                            original_range=parent.model_dump(mode="json"),
                            children=children,
                            disposition="PRECISE_NECESSARY"
                            if any(c["kind"] == "NECESSARY" for c in children)
                            else "READING_CONTEXT_AND_OPTIONAL_ONLY",
                        )
                    )
        rows.append(
            dict(
                case_id=old.task.id,
                old_case_sha256=digest(old),
                new_case_sha256=digest(case),
                legacy_occurrences=legacy,
                optional_ranges=list(optional.values()),
                aspect_groups={a["aspect_id"]: a["required_groups"] for a in case["aspects"]},
            )
        )
        diffs.append(
            dict(
                case_id=old.task.id,
                old_case=old.model_dump(mode="json"),
                old_case_sha256=digest(old),
                new_case=case,
                new_case_sha256=digest(case),
                old_gold_sha256=digest(old.gold),
                new_gold_sha256=digest(case["gold"]),
                semantic_changes=edits,
                optional_note=OPTIONAL_NOTES.get(topic),
                execution_class=execution_class(old),
            )
        )
        audits.append(
            dict(
                case_id=old.task.id,
                execution_class=execution_class(old),
                result="NECESSARY_ASPECTS_REVISED" if edits else "NO_NECESSITY_CHANGE",
                changed_aspects=edits,
                optional_note=OPTIONAL_NOTES.get(topic),
                source_check="AI_SOURCE_CHECKED",
                semantic_status="NEEDS_HUMAN_REVIEW",
                dispute=DISPUTES.get(topic, "未发现新增特定语义冲突；请确认最小充分性与规范条件。"),
            )
        )
    raw["version"] = "6"
    revised, _ = validate_preparation(raw)
    receipt = dict(
        revision="primary-evidence-precision-v1",
        baseline_sha256=digest(data),
        dataset_sha256=digest(revised),
        cases=rows,
    )
    validate_precision(data, revised, receipt)
    return revised, receipt, diffs, audits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--mapping", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(
        (ROOT / ".runtime/evaluation/recovery-20261015").resolve()
    ):
        raise ValueError("fresh_owned_precision_output_required")
    frozen = file_inventory(BASE)
    original = load_preparation(BASE / "dataset.json", purpose="review")
    if digest(original) != BASE_SHA:
        raise ValueError("frozen_v5_identity_changed")
    primary_original = load_preparation(BASE / "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json", purpose="review")
    if digest(primary_original) != PRIMARY_SHA:
        raise ValueError("frozen_primary_identity_changed")
    revised, receipt, differences, audit = revise(original)
    raw = revised.model_dump(mode="json")
    raw["source_commit"] = args.commit
    revised = Preparation.model_validate(raw)
    receipt["dataset_sha256"] = digest(revised)
    validate_precision(original, revised, receipt)
    primary_raw = primary_original.model_dump(mode="json")
    primary_raw.update(
        version="2",
        source_commit=args.commit,
        cases=[c.model_dump(mode="json") for c in revised.cases if c.task.id.startswith("cw-primary-")],
    )
    primary, _ = validate_preparation(primary_raw)
    if len(primary.cases) != 33 or len(receipt["cases"]) != 33:
        raise ValueError("exact_33_case_scope_required")
    primary_receipt = {
        **receipt,
        "baseline_sha256": digest(primary_original),
        "dataset_sha256": digest(primary),
    }
    validate_precision(primary_original, primary, primary_receipt)
    old_policies = {p["case"]["id"]: p for p in json.loads((BASE / "gold-policies.json").read_bytes())}
    policies = {
        c.task.id: case_policy(
            c,
            old_policies[c.task.id]["capability"],
            "只评价原问题的最少必答结论；等价表达可接受；题外说明为可选。",
            old_policies[c.task.id],
        ).model_dump(mode="json")
        for c in revised.cases
    }
    scope_raw = json.loads((BASE / "scope-manifest.json").read_bytes())
    scope_raw["revision"] = "evaluation-scope-manifest-v2"
    scope_raw["dataset_sha256"] = digest(revised)
    cases = {c.task.id: c for c in revised.cases}
    for binding in scope_raw["bindings"]:
        case = cases[binding["case"]["id"]]
        binding["case"] = ArtifactRef(id=case.task.id, version=case.version, sha256=digest(case)).model_dump(
            mode="json"
        )
        if case.objective == "tcp-version-source-identity":
            binding.update(
                scope="SOURCE_VERSION_GOVERNANCE",
                reason="来源与版本治理专项；从主答案质量均分与分母排除，独立报告。",
            )
    scopes = validate_scopes(revised, scope_raw)
    primary_scopes = validate_scopes(
        primary,
        ScopeManifest(
            revision="evaluation-scope-manifest-v2",
            dataset_sha256=digest(primary),
            bindings=tuple(b for b in scopes.bindings if b.case.id.startswith("cw-primary-")),
        ),
    )
    necessary = [r for c in primary.cases for g in c.groups for a in g.alternatives for r in a]
    unique = {digest(r): r for r in necessary}
    mapping = json.loads(args.mapping.read_bytes())
    if mapping["product_parser_sha256"] != digest(
        (ROOT / "src/citeweave/parsing.py").read_text(encoding="utf8")
    ):
        raise ValueError("native_parser_changed_since_rehearsal")
    mapping["product_parser_hash_method"] = (
        "Evaluation Core digest of UTF-8 source text artifact; byte file hash also in build-source-manifest.json"
    )
    attachments = {}
    for source in mapping["sources"]:
        if "snapshot_filename" not in source:
            continue
        name = source["snapshot_filename"]
        if Path(name).name != name:
            raise ValueError("native_snapshot_path_mismatch")
        snapshot = (args.mapping.parent / name).read_bytes()
        if hashlib.sha256(snapshot).hexdigest() != source["snapshot_sha256"]:
            raise ValueError("native_snapshot_hash_mismatch")
        source["snapshot_filename"] = "mapping-native/" + name
        attachments["mapping-native/" + name] = snapshot
    mapped_rows = {r["original_range_sha256"]: r for r in mapping["rows"]}
    if set(mapped_rows) != set(unique) or any(
        mapped_rows[k]["original"] != span.model_dump(mode="json") for k, span in unique.items()
    ):
        raise ValueError("native_mapping_gold_identity_mismatch")
    mapping_cases = []
    for case in primary.cases:
        keys = {digest(r) for g in case.groups for a in g.alternatives for r in a}
        blocked = sorted(k for k in keys if mapped_rows[k]["status"] != "OFFLINE_NATIVE_PROJECTION_VERIFIED")
        mapping_cases.append(
            dict(
                case_id=case.task.id,
                execution_class=execution_class(case),
                mapping_status="BLOCKED" if blocked else "OFFLINE_PROJECTABLE_DURABLE_PENDING",
                blocked_ranges=blocked,
            )
        )
    mapping_status = (
        "BLOCKED" if any(c["blocked_ranges"] for c in mapping_cases) else "RETRIEVAL_BASELINE_DATA_READY"
    )
    lengths = sorted(r.end_offset - r.start_offset for r in unique.values())
    legacy = [r for c in receipt["cases"] for r in c["legacy_occurrences"]]
    summary = dict(
        cases_revised=33,
        semantic_cases_revised=len(CHANGES),
        necessity_unchanged=33 - len(CHANGES),
        original_whole_page_occurrences=len(legacy),
        legacy_dispositions=dict(Counter(r["disposition"] for r in legacy)),
        necessary_aspects=sum(len(c.aspects) for c in primary.cases),
        aspect_mapping_coverage="ALL",
        precise_range_occurrences=len(necessary),
        precise_unique_ranges=len(unique),
        precise_length_codepoints=dict(
            min=min(lengths),
            median=median(lengths),
            p90=lengths[int((len(lengths) - 1) * 0.9)],
            max=max(lengths),
            total=sum(lengths),
            all_lengths=lengths,
        ),
        whole_page_primary_labels=0,
        locator_blocked=0,
        human_review_pending=33,
        specific_dispute_cases=sorted("cw-primary-" + t for t in DISPUTES),
        execution_classes=dict(Counter(execution_class(c) for c in primary.cases)),
        actual_runs=0,
        formal_human_approvals=0,
        judge_calls=0,
        original_other_cases_unchanged=182,
        retrieval_baseline_status=mapping_status,
        native_projection_counts=mapping["counts"],
        native_mapping_cases=dict(Counter(c["mapping_status"] for c in mapping_cases)),
        native_product_mapping="Offline projection only; actual DocumentVersion/READY/Chunk/Qdrant identity pending",
    )
    checklist = []
    for case in primary.cases:
        evidence = []
        mats = {m.source.id: m for m in primary.materials}
        for group in case.groups:
            alternatives = []
            for alternative in group.alternatives:
                alternatives.append(
                    [
                        dict(
                            range=r.model_dump(mode="json"),
                            quote=next(b.text for b in mats[r.source_id].blocks if b.id == r.block_id)[
                                r.start_offset : r.end_offset
                            ],
                        )
                        for r in alternative
                    ]
                )
            evidence.append(dict(group_id=group.group_id, alternatives=alternatives))
        checklist.append(
            dict(
                case_id=case.task.id,
                case_sha256=digest(case),
                question=case.task.question,
                required=[a.description for a in case.aspects],
                evidence=evidence,
                advice="建议按最少必答项审核，接受等价表述；"
                + OPTIONAL_NOTES.get(case.objective, "未发现题外强制项。")
                + " AI预审不构成批准。",
                dispute=DISPUTES.get(case.objective, "未发现新增特定冲突；请逐项确认原文条件与最小充分性。"),
            )
        )
    request = args.request.read_text(encoding="utf8")
    plan = dict(
        dataset_sha256=digest(primary),
        owner_request_source=dict(
            filename="owner-request-original.txt",
            text=request,
            sha256=hashlib.sha256(request.encode("utf8")).hexdigest(),
        ),
        owner_decisions=[],
        introduction="本轮仅审33题精确条款与必要方面；全部仍待Human，未重新审182题。主答案质量32题，来源与版本治理1题单列。",
        priority_groups=[dict(title="33题精确Gold候选", case_ids=[c.task.id for c in primary.cases])],
        case_notes={c.task.id: next(r for r in audit if r["case_id"] == c.task.id) for c in primary.cases},
        scope_inventory=scope_inventory(primary, primary_scopes),
        precision_review=dict(
            audit=primary_receipt,
            version_diff=differences,
            targeted_audit=audit,
            summary=summary,
            checklist=checklist,
            scope_manifest=primary_scopes.model_dump(mode="json"),
            mapping_report=mapping,
            mapping_cases=mapping_cases,
        ),
    )
    save_dataset(revised, output)
    save_dataset(primary, output / "PRIMARY_DOMAIN_DATASET_VNEXT")
    for target, data, manifest in (
        (output, revised, scopes),
        (output / "PRIMARY_DOMAIN_DATASET_VNEXT", primary, primary_scopes),
    ):
        write(target / "scope-manifest.json", manifest)
        write(target / "scope-inventory.json", scope_inventory(data, manifest))
        export_core(data, policies, target)
    write(output / "gold-policies.json", list(policies.values()))
    write(output / "precision-audit.json", receipt)
    write(output / "precision-summary.json", summary)
    code_paths = [
        "scripts/primary_evidence_precision.py",
        "scripts/primary_evidence_precision_seed.py",
        "scripts/primary_retrieval_mapping.py",
        "src/citeweave/evaluation/foundation/evidence_precision.py",
        "src/citeweave/evaluation/foundation/precision_mapping.py",
        "src/citeweave/evaluation/foundation/precision_review.py",
        "src/citeweave/evaluation/foundation/dataset_review.py",
        "src/citeweave/evaluation/foundation/corpus_alignment.py",
        "src/citeweave/parsing.py",
        "src/citeweave/evidence.py",
        "src/citeweave/evaluation/foundation/real_evidence.py",
    ]
    write(
        output / "build-source-manifest.json",
        dict(
            source_commit=args.commit,
            byte_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in code_paths},
        ),
    )
    write(output / "product-mapping-report.json", mapping)
    write(output / "execution-classification.json", mapping_cases)
    # Model input whitelist is inherited from the existing Core. Gold and native
    # projections remain scoring-side files, never query/Generation inputs.
    from citeweave.evaluation.foundation.dataset_preparation import planned_inputs

    baseline_inputs = [
        dict(
            case_id=r["case_id"],
            execution_class=execution_class(next(c for c in primary.cases if c.task.id == r["case_id"])),
            model_input=r["model_input"],
            status="NOT_RUN",
            provider_authorization="NONE",
        )
        for r in planned_inputs(primary)
    ]
    write(output / "retrieval-baseline-inputs.json", baseline_inputs)
    write(
        output / "retrieval-baseline-labels.json",
        [
            dict(
                case_id=c.task.id,
                gold_status="PROVISIONAL",
                groups=[g.model_dump(mode="json") for g in c.groups],
                aspects=[a.model_dump(mode="json") for a in c.aspects],
            )
            for c in primary.cases
        ],
    )
    write(
        output / "retrieval-baseline-entry.json",
        dict(
            status=mapping_status,
            dataset_sha256=digest(primary),
            inputs=dict(
                path="retrieval-baseline-inputs.json", sha256=digest(baseline_inputs), contains_gold=False
            ),
            labels_path="retrieval-baseline-labels.json",
            classification_path="execution-classification.json",
            product_mapping_path="product-mapping-report.json",
            execution_grant="NONE",
            prerequisites=[
                "Human source-first necessary-aspect and parser-projection review",
                "Resolve native parser failures without silently changing fixed source/Gold",
                "Distinct owned ingestion authority and immutable READY/PUBLISHED PG readback",
                "Verify actual Chunk/EvidenceSpan membership and Qdrant collection/payload/embedding identities",
                "Bind selected cases/models/config/prompt/tools/finite limits/deadline/stop rules and source/input/trace hashes",
                "Keep Gold out of retrieval/Generation prompt and leave independent Test unopened",
            ],
        ),
    )
    write(output / "source-verification.json", json.loads((BASE / "source-verification.json").read_bytes()))
    write(
        output / "PRIMARY_DOMAIN_DATASET_VNEXT/source-verification.json",
        json.loads((BASE / "source-verification.json").read_bytes()),
    )
    for name, content in attachments.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    review = export_review(
        primary,
        output / "PRIMARY_DOMAIN_DATASET_VNEXT/HUMAN_REVIEW_PACK_VNEXT",
        review_plan=plan,
        attachments=attachments,
    )
    write(output / "review-verification.json", review)
    if file_inventory(BASE) != frozen:
        raise ValueError("v5_historical_files_changed")
    write(
        output / "preservation.json",
        dict(
            baseline_root=str(BASE.relative_to(ROOT)), files=frozen, unchanged=True, other_cases_unchanged=182
        ),
    )
    print(
        json.dumps(
            dict(
                dataset_sha256=digest(revised), primary_sha256=digest(primary), summary=summary, review=review
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
