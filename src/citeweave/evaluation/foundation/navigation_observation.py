"""Exact per-route ranks; do not reinterpret scoped recall as global legacy RRF."""

import math

from citeweave.evaluation.foundation.component_observation import (
    CandidateObservation,
    ComponentStage,
    observe_components,
)
from citeweave.evaluation.foundation.contracts import digest
from citeweave.navigation_retrieval import interleave
from citeweave.retrieval import fuse_rrf


def observe_navigation(retriever, resolver, **kwargs):
    # Reuse immutable scope, physical quote and exact generation-Pack validation.
    # Empty legacy candidate stages are discarded, never exported as observations.
    base = observe_components(retriever.snapshot, [], retriever.pack, resolver, **kwargs)
    rows = {c.candidate_id: c.model_dump(mode="json") for c in retriever.candidates}
    if len(rows) != len(retriever.candidates):
        raise ValueError("navigation_duplicate_candidate")
    bindings = {b.version_id: b for b in retriever.snapshot.bindings}
    for row in rows.values():
        binding = bindings.get(row["version_id"])
        if (
            not binding
            or row["document_id"] != binding.document_id
            or row["artifact_id"] != binding.artifact_id
        ):
            raise ValueError("navigation_observation_scope")
        if not row["evidence_ids"] or any(
            resolver.key(i).document_version_id != binding.version_id for i in row["evidence_ids"]
        ):
            raise ValueError("navigation_observation_membership")
    stages, edges, rankings = [], [], []
    complete = kwargs.get("successful_retrieval", False)

    def append(name, ids, scores=None, *, cutoff=None, available=True):
        if len(set(ids)) != len(ids) or any(i not in rows for i in ids):
            raise ValueError("navigation_observation_candidate")
        evidence = tuple(dict.fromkeys(e for i in ids for e in rows[i]["evidence_ids"]))
        resolver.project(evidence)
        stages.append(
            ComponentStage(
                stage=name,
                candidates=tuple(
                    CandidateObservation(
                        candidate_id=i,
                        evidence_ids=tuple(rows[i]["evidence_ids"]),
                        rank=n,
                        score=scores[i] if scores else None,
                        rank_scope=name,
                    )
                    for n, i in enumerate(ids, 1)
                ),
                evidence_ids=evidence,
                complete=complete and available,
                cutoff=cutoff,
                reason=None if complete and available else "navigation_observation_unavailable",
            )
        )

    selection = retriever.selection
    if len(retriever.route_observations) != len(selection.routes):
        raise ValueError("navigation_observation_route_count")
    canonical_anchors = {}
    if getattr(retriever, "version_blend", False):
        for obs in retriever.route_observations:
            for unit in obs.get("unit_pool", []):
                canonical_anchors.setdefault(unit["unit_id"], unit["anchor_child_id"])
    for n, (obs, route) in enumerate(zip(retriever.route_observations, selection.routes, strict=True), 1):
        qid = f"Q{n}"
        if obs["route_id"] != qid or obs["query"] != route.query or obs["alias"] != route.alias:
            raise ValueError("navigation_observation_route_identity")
        orders = []
        if [b["branch"] for b in obs["branches"]] != ["dense", "bm25"]:
            raise ValueError("navigation_observation_branch_count")
        for branch in obs["branches"]:
            hits = branch["hits"]
            if (
                len(hits) > 40
                or [h["rank"] for h in hits] != list(range(1, len(hits) + 1))
                or any(h["id"] not in obs["allowed_ids"] or not math.isfinite(h["score"]) for h in hits)
            ):
                raise ValueError("navigation_observation_branch_rank")
            ids = [h["id"] for h in hits]
            orders.append(ids)
            name = qid + ":" + branch["branch"]
            append(name, ids, {h["id"]: h["score"] for h in hits}, cutoff=40)
            edges.append((name, qid + ":rrf", "BRANCH_MERGE"))
        fused = fuse_rrf(orders)
        ids = [i for i, _ in fused]
        append(qid + ":rrf", ids, dict(fused))
        blended = getattr(retriever, "version_blend", False)
        if blended:
            locator = next(n for n in selection.catalogue.nodes if n.alias == route.alias)
            binding = retriever.snapshot.bindings[locator.source_index]
            if (
                obs.get("recall_scope_profile") != "node_same_version_blend_v1"
                or obs.get("source_version_id") != binding.version_id
                or obs["index"] != binding.index_name
                or obs.get("node_rrf_order") != ids
            ):
                raise ValueError("navigation_observation_version_scope")
            version_branches = obs.get("version_branches", [])
            if [b["branch"] for b in version_branches] != ["dense", "bm25"]:
                raise ValueError("navigation_observation_version_branch_count")
            version_orders = []
            for branch, original in zip(version_branches, obs["branches"], strict=True):
                hits = branch["hits"]
                if (
                    branch["query_vector"] != original["query_vector"]
                    or len(hits) > 40
                    or len({h["id"] for h in hits}) != len(hits)
                    or [h["rank"] for h in hits] != list(range(1, len(hits) + 1))
                    or any(
                        rows.get(h["id"], {}).get("version_id") != binding.version_id
                        or not math.isfinite(h["score"])
                        for h in hits
                    )
                ):
                    raise ValueError("navigation_observation_version_branch_identity")
                version_ids = [h["id"] for h in hits]
                version_orders.append(version_ids)
                name = qid + ":version_" + branch["branch"]
                append(name, version_ids, {h["id"]: h["score"] for h in hits}, cutoff=40)
                edges.append((name, qid + ":version_rrf", "BRANCH_MERGE"))
            version_fused = fuse_rrf(version_orders)
            version_ids = [i for i, _ in version_fused]
            combined = interleave([ids, version_ids])
            if obs.get("version_rrf_order") != version_ids or obs.get("scope_interleave_order") != combined:
                raise ValueError("navigation_observation_scope_interleave")
            append(qid + ":version_rrf", version_ids, dict(version_fused))
            append(qid + ":scope_interleave", combined)
            edges.extend(
                (
                    (qid + ":rrf", qid + ":scope_interleave", "RANK_INTERLEAVE"),
                    (qid + ":version_rrf", qid + ":scope_interleave", "RANK_INTERLEAVE"),
                    (qid + ":scope_interleave", qid + ":pool", "FILTER"),
                )
            )
            ids = combined
        elif "version_branches" in obs or "recall_scope_profile" in obs:
            raise ValueError("navigation_observation_unexpected_version_scope")
        if obs["rrf_pool"] != ids[:20]:
            raise ValueError("navigation_observation_pool")
        append(qid + ":pool", ids[:20], None if blended else dict(fused), cutoff=20)
        if not blended:
            edges.append((qid + ":rrf", qid + ":pool", "FILTER"))
        rank_pool = ids[:20]
        if retriever.unit_profile:
            units = obs["unit_pool"]
            rank_pool = [u["unit_id"] for u in units]
            if len(rank_pool) > 20 or len(set(rank_pool)) != len(rank_pool):
                raise ValueError("navigation_observation_unit_bound")
            for unit in units:
                anchor = unit["anchor_child_id"]
                member = rows.get(unit["unit_id"])
                selection_anchor = canonical_anchors.get(unit["unit_id"], anchor)
                if (
                    anchor not in ids[:20]
                    or member is None
                    or member.get("anchor_child_id") != selection_anchor
                    or (blended and unit.get("canonical_anchor_child_id") != selection_anchor)
                    or not set(unit["evidence_ids"]).intersection(rows[selection_anchor]["evidence_ids"])
                    or member["parent_id"] != unit["parent_id"]
                    or member["evidence_ids"] != unit["evidence_ids"]
                    or not set(unit["evidence_ids"]).intersection(rows[anchor]["evidence_ids"])
                    or unit["unit_id"]
                    != "unit-" + digest(dict(parent=unit["parent_id"], evidence=unit["evidence_ids"]))
                    or unit["text"] != "\n".join(resolver.by_span[e][1].quote for e in unit["evidence_ids"])
                    or any(
                        unit["physical_pages_by_evidence"][e]
                        != sorted({b.page_index for b in resolver.by_span[e][1].boxes})
                        for e in unit["evidence_ids"]
                    )
                ):
                    raise ValueError("navigation_observation_unit_identity")
            append(qid + ":units", rank_pool, cutoff=20)
            edges.append((qid + ":pool", qid + ":units", "EXPANSION"))
        response = obs["bge"]
        if rank_pool:
            if not response or len(response["scores"]) != len(rank_pool):
                raise ValueError("navigation_observation_bge_missing")
            if retriever.unit_profile and response["body_tokens"] != obs["unit_body_tokens"]:
                raise ValueError("navigation_observation_unit_token_accounting")
            scores = dict(zip(rank_pool, response["scores"], strict=True))
            ranked = sorted(rank_pool, key=lambda i: (-scores[i], i))
            if obs["bge_order"] != ranked or any(not math.isfinite(s) for s in scores.values()):
                raise ValueError("navigation_observation_bge_order")
        else:
            ranked = []
            scores = {}
        rankings.append(ranked)
        append(qid + ":bge", ranked, scores, cutoff=20)
        edges.extend(
            (
                (qid + (":units" if retriever.unit_profile else ":pool"), qid + ":bge", "FILTER"),
                (qid + ":bge", "route_interleave", "RANK_INTERLEAVE"),
            )
        )
    expected_order = interleave(rankings)
    if getattr(retriever, "route_coverage", False):
        from citeweave.navigation_coverage import locator_responsibility_order

        units = {}
        for observation in retriever.route_observations:
            for unit in observation.get("unit_pool", []):
                units.setdefault(unit["unit_id"], unit)
        expected_order, responsibility = locator_responsibility_order(
            rankings, retriever.route_observations, units
        )
        actual = retriever.locator_responsibility
        if (
            not actual
            or actual["original_order"] != responsibility["original_order"]
            or [{k: r[k] for k in ("route_id", "alias", "unit_id")} for r in actual["obligations"]]
            != responsibility["obligations"]
        ):
            raise ValueError("navigation_observation_locator_responsibility")
    if retriever.selection_order != expected_order:
        raise ValueError("navigation_observation_interleave")
    append("route_interleave", retriever.selection_order, cutoff=60)
    stages.extend(s for s in base.stages if s.stage in {"pack", "generation_context"})
    edges.extend((("route_interleave", "pack", "EXPANSION"), ("pack", "generation_context", "FILTER")))
    return base.model_copy(
        update=dict(
            revision="evaluation-navigation-components-v3"
            if getattr(retriever, "version_blend", False)
            else "evaluation-navigation-components-v2"
            if retriever.unit_profile
            else "evaluation-navigation-components-v1",
            stages=tuple(stages),
            edges=tuple(edges),
        )
    )
