"""Controlled materializations over real exact ranges; no product policy tuning."""

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.support import covered_groups
from citeweave.evidence import digest as text_digest


def range_controls(resolver, groups):
    """Known geometry expectations, not human statements of semantic sufficiency."""
    payload = [g.model_dump() for g in groups]
    members = tuple(resolver.by_span)
    baseline = covered_groups(resolver.project(members), payload)
    rows = []
    for group in groups:
        for alternative in group.alternatives:
            for r in alternative:
                resolver.resolve(r)
    if groups:
        target = groups[0]
        removed = {
            w.span_id for alt in target.alternatives for r in alt for w in resolver.resolve(r).witnesses
        }
        remaining = tuple(i for i in members if i not in removed)
        after = covered_groups(resolver.project(remaining), payload)
        if target.group_id in after:
            raise ValueError("unique_evidence_deletion_control_failed")
        rows.append(
            dict(
                id="delete_necessary_witnesses",
                target_group=target.group_id,
                removed_span_ids=sorted(removed),
                before=sorted(baseline),
                after=sorted(after),
                status="RULE_TESTED",
                semantic_necessity="HUMAN_PENDING",
            )
        )
        r = target.alternatives[0][0]
        # Same exact text may be represented as one range OR two jointly covering
        # ranges. These are metric inputs, not newly persisted product spans/Gold.
        midpoint = r.start_offset + (r.end_offset - r.start_offset) // 2
        full = dict(
            source_id=r.source_id, block_id=r.block_id, start_offset=r.start_offset, end_offset=r.end_offset
        )
        left = {**full, "end_offset": min(r.end_offset, midpoint + 1)}
        right = {**full, "start_offset": midpoint}
        block = next(b for b in resolver.by_source[r.source_id].blocks if b.block_id == r.block_id)
        splits = [
            r.model_copy(
                update=dict(
                    start_offset=start, end_offset=end, quote_sha256=text_digest(block.text[start:end])
                )
            )
            for start, end in ((r.start_offset, midpoint), (midpoint, r.end_offset))
        ]
        for part in splits:
            resolver.resolve(part)
        catalogue = [
            dict(group_id="alternative", alternatives=[[r.model_dump()], [v.model_dump() for v in splits]])
        ]
        assert covered_groups([left, right], catalogue) == {"alternative"}
        rows.append(
            dict(
                id="positive_joint_range_and_or",
                source_range_sha256=digest(r),
                alternative_ranges=[v.model_dump(mode="json") for v in splits],
                status="RULE_TESTED",
                overlap_union_coverage=True,
                representation="CONTROLLED_INTERVAL_INPUTS_NOT_PRODUCT_INDEX_WRITES",
                semantic_sufficiency="HUMAN_PENDING",
            )
        )
        wrong = r.model_copy(update={"source_version": "wrong-edition-control"})
        try:
            resolver.resolve(wrong)
        except ValueError as exc:
            assert str(exc) == "source_range_version_mismatch"
        else:
            raise ValueError("wrong_edition_control_accepted")
        rows.append(dict(id="wrong_edition", status="RULE_TESTED", expected="source_range_version_mismatch"))
    return dict(
        revision="e1b-exact-range-controls-v1",
        controls=rows,
        gold_status="PROVISIONAL",
        product_execution="REAL_SOURCE_WITH_CONTROLLED_METRIC_INPUTS",
        semantic_validity="UNVERIFIED",
    )


def measured_noise(candidates, resolver, groups):
    ranges = [r for g in groups for alt in g.alternatives for r in alt]
    eligible = []
    for c in candidates:
        projection = resolver.project(c.evidence_ids)
        overlaps = any(
            p["source_id"] == r.source_id
            and p["block_id"] == r.block_id
            and max(p["start_offset"], r.start_offset) < min(p["end_offset"], r.end_offset)
            for p in projection
            for r in ranges
        )
        dense = [v for v in c.retrieval if v.branch == "dense"]
        if not overlaps and dense:
            eligible.append((dense[0].raw_score, c, dense[0]))
    if not eligible:
        return dict(status="UNAVAILABLE", reason="no_observed_dense_candidate_outside_declared_ranges")
    score, candidate, hit = max(eligible, key=lambda row: (row[0], row[1].candidate_id))
    return dict(
        status="OBSERVED_DENSE_COSINE",
        candidate_id=candidate.candidate_id,
        evidence_ids=candidate.evidence_ids,
        rank=hit.rank,
        score=score,
        score_scope=hit.score_scope,
        selection="highest_dense_cosine_among_candidates_with_no_declared_range_overlap",
        irrelevant_semantics="HUMAN_PENDING",
        high_similarity_threshold="NOT_PREDECLARED_NO_HIGH_SIMILARITY_CLAIM",
    )
