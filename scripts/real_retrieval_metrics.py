"""Scoring-only exact range projection and real-child ranking diagnostics."""

import math
from collections import defaultdict

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.precision_mapping import project_clause
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver
from citeweave.evaluation.support import contains, support_coverage


def range_union(atoms):
    result = defaultdict(list)
    for atom in atoms:
        result[(atom["source_id"], atom["block_id"])].append((atom["start_offset"], atom["end_offset"]))
    return result


def overlap(left, right):
    return (
        left["source_id"] == right["source_id"]
        and left["block_id"] == right["block_id"]
        and max(left["start_offset"], right["start_offset"]) < min(left["end_offset"], right["end_offset"])
    )


def map_gold(data, bindings, drafts, workspace, kb):
    resolver = EvidenceResolver(bindings, workspace_id=workspace, kb_id=kb)
    materials = {m.source.id: m for m in data.materials}
    binding_by_source = {b.source.id: b for b in bindings}
    originals = {digest(r): r for c in data.cases for g in c.groups for a in g.alternatives for r in a}
    children = {
        c["id"]: dict(
            source_id=s,
            version_id=c["version_id"],
            span_ids=c["span_ids"],
            text=c["retrieval_text"],
            parent_id=c["parent_node_id"],
            atoms=resolver.project(c["span_ids"]),
        )
        for s, draft in drafts.items()
        for c in draft["children"]
    }
    spans = {str(s.id): resolver.project([str(s.id)])[0] for b in bindings for s in b.spans}
    mapped = {}
    for key, original in originals.items():
        row = dict(original=original.model_dump(mode="json"), status="BLOCKED", pieces=[], child_ids=[])
        try:
            b = binding_by_source[original.source_id]
            material = materials[original.source_id]
            source_block = next(x for x in material.blocks if x.id == original.block_id)
            pieces = project_clause(
                original,
                source_block,
                b.blocks,
                source=b.source,
                parser_revision=b.parser_revision,
                canonical_sha256=b.canonical_sha256,
            )
            witnesses = [resolver.resolve(p).model_dump(mode="json") for p in pieces]
            literal = [p.model_dump(mode="json") for p in pieces]
            hits = [
                cid for cid, c in children.items() if any(overlap(a, p) for a in c["atoms"] for p in literal)
            ]
            indexed = range_union([a for cid in hits for a in children[cid]["atoms"]])
            complete = all(contains(indexed, p) for p in literal)
            row.update(
                status="VERIFIED" if complete else "BLOCKED_INDEX_MEMBERSHIP",
                pieces=literal,
                child_ids=hits,
                witnesses=witnesses,
                document_version_id=b.document_version_id,
                index=b.index_name,
                canonical=b.canonical_sha256,
                parser=b.parser_revision,
                reason=None if complete else "canonical_span_not_fully_in_retrieval_children",
            )
        except (ValueError, KeyError, StopIteration) as exc:
            row.update(reason=str(exc), error_class=type(exc).__name__)
        mapped[key] = row
    cases = {}
    for case in data.cases:
        ids = sorted({digest(r) for g in case.groups for a in g.alternatives for r in a})
        valid = all(mapped[i]["status"] == "VERIFIED" for i in ids)
        groups = [
            dict(
                group_id=g.group_id,
                alternatives=[
                    [p for r in alternative for p in mapped[digest(r)]["pieces"]]
                    for alternative in g.alternatives
                ],
            )
            for g in case.groups
        ]
        mapped_groups = {
            g.group_id
            for g in case.groups
            if any(all(mapped[digest(r)]["status"] == "VERIFIED" for r in alt) for alt in g.alternatives)
        }
        cases[case.task.id] = dict(
            range_ids=ids,
            status="VERIFIED" if valid else "BLOCKED",
            blocked_ranges=[i for i in ids if mapped[i]["status"] != "VERIFIED"],
            groups=groups,
            aspects=[a.model_dump(mode="json") for a in case.aspects],
            mapped_groups=sorted(mapped_groups),
            mapped_aspects=[a.aspect_id for a in case.aspects if set(a.required_groups) <= mapped_groups],
            valid_ranges=[i for i in ids if mapped[i]["status"] == "VERIFIED"],
            mapping_completeness="FULL"
            if valid
            else "PARTIAL"
            if any(mapped[i]["status"] == "VERIFIED" for i in ids)
            else "NONE",
        )
    return dict(
        revision="real-precision-mapping-v1",
        ranges=mapped,
        cases=cases,
        children=children,
        spans=spans,
        status_counts={
            s: sum(r["status"] == s for r in mapped.values()) for s in {r["status"] for r in mapped.values()}
        },
        semantic_status="PROVISIONAL_NOT_HUMAN_CERTIFIED",
        physical_authority="PG_READY_AND_QDRANT_PAYLOAD_READBACK",
    )


def rank_metrics(ranking, relevant):
    ranking = list(dict.fromkeys(ranking))
    result = {"relevant_children": len(relevant)}
    for k in (5, 10, 20):
        ranks = [i for i, c in enumerate(ranking[:k], 1) if c in relevant]
        ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
        result[f"recall@{k}"] = len(ranks) / len(relevant) if relevant else None
        if k in (10, 20):
            result[f"mrr@{k}"] = (1 / ranks[0] if ranks else 0.0) if relevant else None
            result[f"ndcg@{k}"] = sum(1 / math.log2(i + 1) for i in ranks) / ideal if ideal else None
    return result


def score_execution(record, mapping):
    row = record["input"]
    cid = row["case_id"]
    result = dict(
        case_id=cid,
        execution_class=row["execution_class"],
        status=record["status"],
        scoring_status="NOT_SCORED",
        gold_status="PROVISIONAL_NOT_HUMAN_CERTIFIED",
        elapsed_ms=record.get("elapsed_ms"),
    )
    case = mapping["cases"][cid]
    if record["status"] != "COMPLETED" or case["status"] != "VERIFIED":
        result.update(mapping_status=case["status"], blocked_ranges=case["blocked_ranges"])
        return result
    relevant = set(i for rid in case["range_ids"] for i in mapping["ranges"][rid]["child_ids"])
    stages = {s["stage"]: s for s in record["trace"]["stages"] if s["stage"] != "generation_context"}
    summaries = {}
    for name, stage in stages.items():
        atoms = [mapping["spans"][i] for i in stage["evidence_ids"]]
        union = range_union(atoms)
        completed = [
            rid
            for rid in case["range_ids"]
            if all(contains(union, p) for p in mapping["ranges"][rid]["pieces"])
        ]
        coverage = support_coverage(
            atoms, case["groups"], case["aspects"], row["model_input"]["scope_source_ids"]
        )
        aspect_ids = [
            a["aspect_id"] for a in case["aspects"] if set(a["required_groups"]) <= set(coverage["groups"])
        ]
        rank_groups = defaultdict(list)
        if name in {"dense", "bm25"}:
            for binding in record["snapshot"]["bindings"]:
                rank_groups[binding["index_name"]] = []
        for c in stage["candidates"]:
            rank_groups[c["rank_scope"]].append(c)
        ranking = {}
        for scope, candidates in rank_groups.items():
            ordered = [c["candidate_id"] for c in sorted(candidates, key=lambda c: c["rank"])]
            if name in {"dense", "bm25"}:
                # Branch scores are collection-local; never invent a cross-index order.
                versions = {
                    b["version_id"] for b in record["snapshot"]["bindings"] if b["index_name"] == scope
                }
                rel = {r for r in relevant if mapping["children"][r]["version_id"] in versions}
            else:
                rel = relevant
            if name != "pack":
                ranking[scope] = rank_metrics(ordered, rel)
        summaries[name] = dict(
            complete=stage["complete"],
            range_ids=completed,
            range_count=len(completed),
            range_denominator=len(case["range_ids"]),
            range_coverage=len(completed) / len(case["range_ids"]),
            aspect_ids=aspect_ids,
            aspect_count=len(aspect_ids),
            aspect_denominator=len(case["aspects"]),
            group_denominator=len(case["groups"]),
            coverage=coverage,
            rankings=ranking,
        )
        if name in {"rrf", "rrf_pool", "bge"}:
            ordered = sorted(stage["candidates"], key=lambda c: c["rank"])
            summaries[name]["coverage_at_k"] = {
                str(k): support_coverage(
                    [mapping["spans"][eid] for c in ordered[:k] for eid in c["evidence_ids"]],
                    case["groups"],
                    case["aspects"],
                    [],
                )
                for k in (5, 10, 20)
            }
    losses = []
    for left, right, category in [
        ("rrf", "rrf_pool", "RRF_TRUNCATION"),
        ("rrf_pool", "bge", "RERANKER_DROP"),
        ("bge", "pack", "PACK_DROP"),
    ]:
        missing = sorted(set(summaries[left]["range_ids"]) - set(summaries[right]["range_ids"]))
        if missing:
            losses.append(dict(category=category, upstream=left, downstream=right, ranges=missing))
    for name, category in [("dense", "DENSE_MISS"), ("bm25", "BM25_MISS")]:
        missing = sorted(set(case["range_ids"]) - set(summaries[name]["range_ids"]))
        if missing:
            losses.append(dict(category=category, stage=name, ranges=missing))
    changes = []
    for c in record["candidates"]:
        if c["candidate_id"] in relevant and c.get("bge"):
            changes.append(
                dict(
                    child=c["candidate_id"],
                    rrf_rank=c["rrf_rank"],
                    bge_rank=c["bge"]["output_rank"],
                    delta=c["bge"]["output_rank"] - c["rrf_rank"],
                )
            )
    cutoff_changes = {}
    for k in (5, 10, 20):
        before = {c["candidate_id"] for c in stages["rrf_pool"]["candidates"] if c["rank"] <= k} & relevant
        after = {c["candidate_id"] for c in stages["bge"]["candidates"] if c["rank"] <= k} & relevant
        cutoff_changes[str(k)] = dict(
            lost_children=sorted(before - after), added_children=sorted(after - before)
        )
    result.update(
        scoring_status="SCORED_PROVISIONAL",
        stages=summaries,
        losses=losses,
        gold_rank_changes=changes,
        rerank_cutoff_changes=cutoff_changes,
        rrf_lost_ranges=sorted(set(summaries["rrf"]["range_ids"]) - set(summaries["rrf_pool"]["range_ids"])),
        relevant_children=sorted(relevant),
        pack_complete=summaries["pack"]["range_count"] == len(case["range_ids"]),
        pack_support_complete=summaries["pack"]["aspect_count"] == len(case["aspects"]),
        metric_definition="Binary exact-span-overlap relevance per unique actual retrieval child; Recall denominator all indexed relevant children, no duplicate credit; branch ranking per collection, fused/BGE global; AND/OR literal support separately",
    )
    return result
