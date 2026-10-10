"""Supplemental finite-range diagnostics; historical scored metrics stay unchanged."""

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.support import covered_groups


def diagnostic_stage_report(trace, resolver, groups, aspects, *, gold_ref):
    ids = {g.group_id for g in groups}
    if (
        len(ids) != len(groups)
        or len({a.aspect_id for a in aspects}) != len(aspects)
        or any(not set(a.required_groups) <= ids for a in aspects)
    ):
        raise ValueError("range_support_group_mismatch")
    originals = {digest(r): r for g in groups for alt in g.alternatives for r in alt}
    for r in originals.values():
        resolver.resolve(r)
    stages = {s.stage: (s.evidence_ids, s.complete) for s in trace.stages}
    if len(stages) != len(trace.stages) or not {"dense", "bm25"} <= stages.keys():
        raise ValueError("stage_catalogue_incomplete")
    stages["union"] = (
        tuple(dict.fromkeys((*stages["dense"][0], *stages["bm25"][0]))),
        stages["dense"][1] and stages["bm25"][1],
    )
    result, coverage = {}, {}
    for name, (members, complete) in stages.items():
        projection = resolver.project(members)
        covered = covered_groups(projection, [g.model_dump() for g in groups])
        coverage[name] = covered
        fractions = []
        for identity, r in originals.items():
            intervals = sorted(
                (max(p["start_offset"], r.start_offset), min(p["end_offset"], r.end_offset))
                for p in projection
                if p["source_id"] == r.source_id
                and p["block_id"] == r.block_id
                and max(p["start_offset"], r.start_offset) < min(p["end_offset"], r.end_offset)
            )
            cursor, count = r.start_offset, 0
            for left, right in intervals:
                count += max(0, right - max(cursor, left))
                cursor = max(cursor, right)
            denominator = r.end_offset - r.start_offset
            fractions.append(
                dict(
                    range_sha256=identity,
                    covered_chars=count if complete else None,
                    required_chars=denominator,
                    fraction=count / denominator if complete else None,
                )
            )
        result[name] = dict(
            status="PROVISIONAL_DIAGNOSTIC" if complete else "UNKNOWN",
            covered_groups=sorted(covered) if complete else None,
            required_group_count=len(ids),
            necessary_group_recall=len(covered) / len(ids) if complete and ids else None,
            covered_aspects=[a.aspect_id for a in aspects if set(a.required_groups) <= covered]
            if complete
            else None,
            required_aspect_count=len(aspects),
            range_char_coverage=fractions,
        )
    edges, findings = [], []
    if stages["union"][1]:
        missing = sorted(ids - coverage["union"])
        if missing:
            findings.append(dict(category="RETRIEVAL_MISS", groups=missing, stage="union"))
    else:
        findings.append(dict(category="TRACE_INCOMPLETE", stage="union", groups=None))
    edges_plan = (
        ("union", "rrf", "MERGED_IDENTITY"),
        ("rrf", "rrf_pool", "FILTER"),
        ("rrf_pool", "bge", "FILTER"),
        ("bge", "pack", "EXPANSION"),
        ("pack", "generation_context", "FILTER"),
    )
    for left, right, kind in edges_plan:
        if left not in stages or right not in stages:
            raise ValueError("stage_catalogue_incomplete")
        known = stages[left][1] and stages[right][1]
        upstream, downstream = coverage[left], coverage[right]
        lost = sorted(upstream - downstream) if known else None
        edges.append(
            dict(
                upstream=left,
                downstream=right,
                relationship=kind,
                status="PROVISIONAL_DIAGNOSTIC" if known else "UNKNOWN",
                retained_groups=len(upstream & downstream) if known else None,
                denominator=len(upstream) if known else None,
                retention=len(upstream & downstream) / len(upstream) if known and upstream else None,
                lost_groups=lost,
                added_groups=sorted(downstream - upstream) if known else None,
            )
        )
        if lost:
            findings.append(
                dict(
                    category={"rrf_pool": "RRF_CUTOFF", "bge": "RERANKER_LOSS", "pack": "PACK_LOSS"}.get(
                        right, "STAGE_LOSS"
                    ),
                    groups=lost,
                    stage=right,
                )
            )
    return dict(
        revision="provisional-range-diagnostics-v1",
        gold_status="PROVISIONAL",
        gold_ref=gold_ref,
        trace_ref=trace.trace_ref,
        stages=result,
        edges=edges,
        findings=findings,
        semantic_generation="NOT_ASSESSED",
        causal=False,
        limitation="Declared finite ranges only; neither Human Gold nor semantic sufficiency/answer quality.",
    )
