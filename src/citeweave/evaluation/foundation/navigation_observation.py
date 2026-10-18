"""Exact per-route ranks; do not reinterpret scoped recall as global legacy RRF."""

import math

from citeweave.evaluation.foundation.component_observation import (
    CandidateObservation,
    ComponentStage,
    observe_components,
)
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

    if len(retriever.route_observations) != len(retriever.selection.routes):
        raise ValueError("navigation_observation_route_count")
    for n, (obs, route) in enumerate(
        zip(retriever.route_observations, retriever.selection.routes, strict=True), 1
    ):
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
        if obs["rrf_pool"] != ids[:20]:
            raise ValueError("navigation_observation_pool")
        append(qid + ":pool", ids[:20], dict(fused), cutoff=20)
        edges.append((qid + ":rrf", qid + ":pool", "FILTER"))
        response = obs["bge"]
        if ids[:20]:
            if not response or len(response["scores"]) != len(ids[:20]):
                raise ValueError("navigation_observation_bge_missing")
            scores = dict(zip(ids[:20], response["scores"], strict=True))
            ranked = sorted(ids[:20], key=lambda i: (-scores[i], i))
            if obs["bge_order"] != ranked or any(not math.isfinite(s) for s in scores.values()):
                raise ValueError("navigation_observation_bge_order")
        else:
            ranked = []
            scores = {}
        rankings.append(ranked)
        append(qid + ":bge", ranked, scores, cutoff=20)
        edges.extend(
            ((qid + ":pool", qid + ":bge", "FILTER"), (qid + ":bge", "route_interleave", "RANK_INTERLEAVE"))
        )
    if retriever.selection_order != interleave(rankings):
        raise ValueError("navigation_observation_interleave")
    append("route_interleave", retriever.selection_order, cutoff=60)
    stages.extend(s for s in base.stages if s.stage in {"pack", "generation_context"})
    edges.extend((("route_interleave", "pack", "EXPANSION"), ("pack", "generation_context", "FILTER")))
    return base.model_copy(
        update=dict(revision="evaluation-navigation-components-v1", stages=tuple(stages), edges=tuple(edges))
    )
