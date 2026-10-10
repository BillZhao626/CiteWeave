"""Projection of existing structural candidates/Pack, with parallel branch ranks.

No retrieval strategy, model, prompt, or product state is changed. Missing BGE or
generation observations stay unavailable; a final Pack cannot reconstruct them.
"""

import json
import time

from pydantic import Field

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, digest
from citeweave.evaluation.foundation.range_metrics import RANGE_METRICS, RangeMetricInput, range_metric
from citeweave.evaluation.support import covered_groups, support_coverage
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup
from citeweave.query_evidence import EvidencePack, StructuralCandidate, StructuralSnapshot


class CandidateObservation(Contract):
    candidate_id: str
    evidence_ids: tuple[str, ...]
    rank: int = Field(ge=1)
    score: float | None
    rank_scope: str


class ComponentStage(Contract):
    stage: str
    candidates: tuple[CandidateObservation, ...]
    evidence_ids: tuple[str, ...]
    complete: bool
    cutoff: int | None = None
    elapsed_ms: float | None = Field(default=None, ge=0)
    reason: str | None = None
    model_queue_ms: float | None = Field(default=None, ge=0)
    model_inference_ms: float | None = Field(default=None, ge=0)


class ComponentTrace(Contract):
    revision: str = "evaluation-components-v1"
    snapshot_sha256: str
    pack_sha256: str
    configuration: ArtifactRef
    trace_ref: str
    stages: tuple[ComponentStage, ...]
    retrieval_elapsed_ms: float | None = Field(default=None, ge=0)
    generation_messages_sha256: str | None = None
    pack_decisions: tuple[dict, ...] = ()
    edges: tuple[tuple[str, str, str], ...] = (
        ("dense", "rrf", "BRANCH_MERGE"),
        ("bm25", "rrf", "BRANCH_MERGE"),
        ("rrf", "rrf_pool", "FILTER"),
        ("rrf_pool", "bge", "FILTER"),
        ("bge", "pack", "EXPANSION"),
        ("pack", "generation_context", "FILTER"),
    )


def observe_components(
    snapshot,
    candidates,
    pack,
    resolver,
    *,
    configuration,
    trace_ref,
    generation_messages=None,
    successful_retrieval=False,
):
    snapshot = StructuralSnapshot.model_validate(snapshot.model_dump(mode="json"))
    rows = tuple(
        StructuralCandidate.model_validate(c.model_dump(mode="json") if hasattr(c, "model_dump") else c)
        for c in candidates
    )
    pack = EvidencePack.model_validate(pack.model_dump(mode="json"))
    if snapshot.workspace_id != resolver.workspace_id or snapshot.kb_id != resolver.kb_id:
        raise ValueError("observation_scope_mismatch")
    bindings = {b.document_version_id: b for b in resolver.bindings}
    if set(bindings) != {b.version_id for b in snapshot.bindings}:
        raise ValueError("observation_version_mismatch")
    for binding in snapshot.bindings:
        expected = bindings[binding.version_id]
        if (
            binding.index_name != expected.index_name
            or binding.document_id != expected.document_id
            or binding.source_sha256 != expected.source.sha256
            or binding.canonical_sha != expected.canonical_sha256
        ):
            raise ValueError("observation_index_drift")
        if expected.structural_metadata and any(
            getattr(binding, key) != value for key, value in expected.structural_metadata.items()
        ):
            raise ValueError("observation_structural_identity_drift")
    if len({c.candidate_id for c in rows}) != len(rows):
        raise ValueError("duplicate_observation_candidate")
    for candidate in rows:
        if (
            candidate.version_id not in bindings
            or candidate.document_id != bindings[candidate.version_id].document_id
        ):
            raise ValueError("candidate_scope_mismatch")
        if not candidate.evidence_ids:
            raise ValueError("candidate_membership_missing")
        for identity in candidate.evidence_ids:
            if resolver.key(identity).document_version_id != candidate.version_id:
                raise ValueError("candidate_evidence_version_mismatch")
    stages = []

    def append(name, observations, complete=True, cutoff=None, reason=None):
        ids = tuple(dict.fromkeys(i for c in observations for i in c.evidence_ids))
        resolver.project(ids)
        stages.append(
            ComponentStage(
                stage=name,
                candidates=tuple(observations),
                evidence_ids=ids,
                complete=complete,
                cutoff=cutoff,
                reason=reason,
            )
        )

    for branch in ("dense", "bm25"):
        observations = []
        for c in rows:
            for hit in c.retrieval:
                if hit.branch == branch:
                    if hit.rank < 1 or hit.rank > 40 or hit.score_scope != bindings[c.version_id].index_name:
                        raise ValueError("branch_rank_or_index_mismatch")
                    observations.append(
                        CandidateObservation(
                            candidate_id=c.candidate_id,
                            evidence_ids=tuple(c.evidence_ids),
                            rank=hit.rank,
                            score=hit.raw_score,
                            rank_scope=hit.score_scope,
                        )
                    )
        keys = [(c.rank_scope, c.rank) for c in observations]
        if len(set(keys)) != len(keys):
            raise ValueError("ambiguous_branch_rank")
        append(
            branch,
            sorted(observations, key=lambda c: (c.rank_scope, c.rank)),
            cutoff=40,
            complete=successful_retrieval,
            reason=None if successful_retrieval else "retrieval_completeness_unattested",
        )
    rrf = sorted(rows, key=lambda c: c.rrf_rank)
    if [c.rrf_rank for c in rrf] != list(range(1, len(rrf) + 1)):
        raise ValueError("rrf_rank_incomplete")
    pool = [c for c in rrf if c.pool_reason != "outside_pool"]
    pool_limit = 60 if any(c.pool_reason == "bounded_pool" for c in pool) else 20
    if pool != rrf[: min(len(rrf), pool_limit)]:
        raise ValueError("rerank_pool_membership_mismatch")
    for name, selected, cutoff in (("rrf", rrf, None), ("rrf_pool", pool, pool_limit)):
        append(
            name,
            [
                CandidateObservation(
                    candidate_id=c.candidate_id,
                    evidence_ids=tuple(c.evidence_ids),
                    rank=c.rrf_rank,
                    score=c.rrf_score,
                    rank_scope="fused",
                )
                for c in selected
            ],
            cutoff=cutoff,
            complete=successful_retrieval,
        )
    reranked = sorted((c for c in pool if c.bge and c.bge.output_rank), key=lambda c: c.bge.output_rank)
    complete = successful_retrieval and len(reranked) == len(pool) and pack.degraded is None
    if complete and [c.bge.output_rank for c in reranked] != list(range(1, len(reranked) + 1)):
        raise ValueError("bge_rank_incomplete")
    append(
        "bge",
        [
            CandidateObservation(
                candidate_id=c.candidate_id,
                evidence_ids=tuple(c.evidence_ids),
                rank=c.bge.output_rank,
                score=c.bge.score,
                rank_scope="bge",
            )
            for c in reranked
        ],
        complete=complete,
        cutoff=pool_limit,
        reason=None if complete else "reranker_observation_unavailable",
    )
    timings = {(c.bge.queue_ms, c.bge.inference_ms) for c in reranked}
    if len(timings) > 1:
        raise ValueError("reranker_batch_timing_mismatch")
    if timings:
        queue, inference = next(iter(timings))
        stages[-1] = stages[-1].model_copy(update={"model_queue_ms": queue, "model_inference_ms": inference})
    prompt = json.loads(pack.prompt_json)
    # Product Pack serializes the precise Evidence list; do not infer it from citations.
    prompt_labels = [p["label"] for p in prompt["evidence"]]
    ids = [s.evidence_id for s in pack.spans]
    if prompt_labels != [s.label for s in pack.spans] or len(set(ids)) != len(ids):
        raise ValueError("pack_prompt_membership_mismatch")
    source_labels = {s["source"]: s["version"] for s in prompt["sources"]}
    for span in pack.spans:
        key = resolver.key(span.evidence_id)
        if (
            key.document_version_id != span.version_id
            or bindings[span.version_id].document_id != span.document_id
        ):
            raise ValueError("pack_evidence_version_mismatch")
        _, physical = resolver.by_span[span.evidence_id]
        entry = next(p for p in prompt["evidence"] if p["label"] == span.label)
        if entry["text"] != physical.quote or source_labels.get(entry["source"]) != span.version_id:
            raise ValueError("pack_prompt_text_mismatch")
    append(
        "pack",
        [
            CandidateObservation(candidate_id=i, evidence_ids=(i,), rank=n, score=None, rank_scope="pack")
            for n, i in enumerate(ids, 1)
        ],
    )
    observed = generation_messages is not None
    if observed and not any(
        m.get("role") == "user" and pack.prompt_json in m.get("content", "") for m in generation_messages
    ):
        raise ValueError("generation_context_pack_mismatch")
    append(
        "generation_context",
        stages[-1].candidates if observed else (),
        complete=observed,
        reason=None if observed else "serialized_generation_messages_unavailable",
    )
    return ComponentTrace(
        snapshot_sha256=digest(snapshot),
        pack_sha256=digest(pack),
        configuration=configuration,
        trace_ref=trace_ref,
        stages=tuple(stages),
        generation_messages_sha256=digest(generation_messages) if observed else None,
        pack_decisions=tuple(pack.decisions),
    )


def retrieve_observed(retriever, question, version_ids, resolver, *, configuration, trace_ref):
    """Execute the supplied existing StructuralRetriever exactly once, without overrides."""
    started = time.perf_counter()
    chunks, candidates = retriever.retrieve(question, version_ids)
    elapsed = (time.perf_counter() - started) * 1000
    trace = observe_components(
        retriever.snapshot,
        candidates,
        retriever.pack,
        resolver,
        configuration=configuration,
        trace_ref=trace_ref,
        successful_retrieval=True,
    )
    return chunks, trace.model_copy(update={"retrieval_elapsed_ms": elapsed})


def range_stage_report(trace, resolver, groups, aspects, *, gold_status, gold_ref):
    groups = tuple(SupportGroup.model_validate(g.model_dump(mode="json")) for g in groups)
    aspects = tuple(Aspect.model_validate(a.model_dump(mode="json")) for a in aspects)
    if len({g.group_id for g in groups}) != len(groups) or any(
        not set(a.required_groups) <= {g.group_id for g in groups} for a in aspects
    ):
        raise ValueError("range_support_group_mismatch")
    for g in groups:
        for alternative in g.alternatives:
            for original in alternative:
                resolver.resolve(original)
    report, members = {}, {}
    for stage in trace.stages:
        coverage = support_coverage(
            resolver.project(stage.evidence_ids),
            [g.model_dump() for g in groups],
            [a.model_dump() for a in aspects],
            [],
        )
        covered = set(coverage["groups"])
        members[stage.stage] = covered
        scores = []
        payload = RangeMetricInput(
            bindings=resolver.bindings,
            workspace_id=resolver.workspace_id,
            kb_id=resolver.kb_id,
            groups=groups,
            aspects=aspects,
            materialized_span_ids=stage.evidence_ids,
            materialization_complete=stage.complete,
            gold_status=gold_status,
            gold_ref=gold_ref,
            trace_ref=trace.trace_ref,
            require_ready=resolver.require_ready,
        )
        scores = [range_metric(metric, payload) for metric in RANGE_METRICS]
        report[stage.stage] = dict(
            scores=[s.model_dump(mode="json") for s in scores],
            diagnostic_covered_groups=sorted(covered) if stage.complete else None,
        )
    edges = []
    stages = {s.stage: s for s in trace.stages}
    for upstream, downstream, relationship in trace.edges:
        known = stages[upstream].complete and stages[downstream].complete and gold_status == "VERIFIED"
        edges.append(
            dict(
                upstream=upstream,
                downstream=downstream,
                relationship=relationship,
                status="OBSERVED" if known else "UNKNOWN",
                lost_groups=sorted(members[upstream] - members[downstream]) if known else None,
                added_groups=sorted(members[downstream] - members[upstream]) if known else None,
                trace_ref=trace.trace_ref,
                gold_ref=gold_ref,
                causal=False,
            )
        )
    findings = []
    dense, bm25 = stages.get("dense"), stages.get("bm25")
    if dense and bm25 and dense.complete and bm25.complete and gold_status == "VERIFIED":
        union = covered_groups(
            resolver.project((*dense.evidence_ids, *bm25.evidence_ids)), [g.model_dump() for g in groups]
        )
        missing = sorted({g.group_id for g in groups} - union)
        if missing:
            findings.append(
                dict(
                    category="RETRIEVAL_MISS",
                    status="OBSERVED",
                    groups=missing,
                    causal=False,
                    trace_ref=trace.trace_ref,
                    gold_ref=gold_ref,
                    rationale="Declared Gold groups absent from the parallel branch union; unlisted alternatives may exist.",
                )
            )
    else:
        findings.append(
            dict(
                category="UNKNOWN",
                status="UNKNOWN",
                causal=False,
                rationale="Incomplete parallel branches or Gold review; retrieval attribution unavailable.",
            )
        )
    for edge in edges:
        if edge["lost_groups"]:
            findings.append(
                dict(
                    category="STAGE_LOSS",
                    status="OBSERVED",
                    stage=edge["downstream"],
                    groups=edge["lost_groups"],
                    causal=False,
                    trace_ref=trace.trace_ref,
                    gold_ref=gold_ref,
                    rationale="Complete declared support lost on this edge; inspect rankings, cutoff and Pack decisions.",
                )
            )
    return dict(
        revision="source-range-stage-report-v1",
        stages=report,
        edges=edges,
        findings=findings,
        semantic_generation_attribution="UNVERIFIED_requires_reviewed_sufficient_context_and_output",
    )
