"""Opt-in published-node recall, independently ranked routes and unchanged Pack limits."""

import math
import threading
import time
from typing import Any
from uuid import UUID

from qdrant_client import models as qm
from sqlalchemy import select

from citeweave.context_tokens import ContextTokenizer
from citeweave.db import transaction
from citeweave.domain import ChildSpanRow, RetrievalChildRow, StructureNodeRow
from citeweave.evaluation.foundation.contracts import digest as structured_digest
from citeweave.evidence import digest
from citeweave.evidence_selection import select_evidence
from citeweave.index import child_payload
from citeweave.model_client import ModelGateway
from citeweave.navigation_contract import NavigationCandidate, NavigationSelection
from citeweave.query_evidence import StructuralSnapshot
from citeweave.retrieval import BM25Encoder, fuse_rrf
from citeweave.settings import settings
from citeweave.structural_contract import QUERY_CONTRACT
from citeweave.structural_repository import StructuralRepository
from citeweave.structural_retrieval import qdrant_branch
from citeweave.trace import bounded_stage, stage


def interleave(rankings):
    result = []
    for rank in range(max(map(len, rankings), default=0)):
        for ranking in rankings:
            if rank < len(ranking) and ranking[rank] not in result:
                result.append(ranking[rank])
    return result


class NavigationCapacityUnavailable(ValueError):
    """A validated optional locator exceeds the fixed search capability."""

    def __init__(self, aliases):
        self.aliases = tuple(aliases)
        super().__init__("navigation_node_membership_limit")


def node_members(snapshot, selection):
    """Revalidate locator identity; original clauses may own partitioned children."""
    catalogue = selection.catalogue
    if (
        catalogue.workspace_id != UUID(snapshot.workspace_id)
        or catalogue.scope.kb_id != UUID(snapshot.kb_id)
        or catalogue.bindings != tuple(snapshot.bindings)
    ):
        raise ValueError("navigation_snapshot_conflict")
    offered = {n.alias: n for n in catalogue.nodes}
    members = {}
    unavailable = []
    with transaction() as db:
        for route in selection.routes:
            if route.alias in members:
                continue
            locator = offered[route.alias]
            binding = snapshot.bindings[locator.source_index]
            node = db.get(StructureNodeRow, locator.node_id)
            if (
                not node
                or str(node.artifact_id) != binding.artifact_id
                or node.kind != locator.kind
                or node.number != locator.number
                or node.title != locator.title
                or node.confidence != "VERIFIED_RULE"
                or structured_digest(node.content_ids) != locator.content_ids_sha256
            ):
                raise ValueError("navigation_node_identity_mismatch")
            rows = list(
                db.scalars(
                    select(RetrievalChildRow.id)
                    .join(ChildSpanRow, ChildSpanRow.child_id == RetrievalChildRow.id)
                    .where(
                        RetrievalChildRow.artifact_id == node.artifact_id,
                        RetrievalChildRow.version_id == UUID(binding.version_id),
                        ChildSpanRow.version_id == UUID(binding.version_id),
                        ChildSpanRow.evidence_id.in_([UUID(i) for i in node.content_ids]),
                    )
                    .distinct()
                    .order_by(RetrievalChildRow.id)
                    .limit(513)
                )
            )
            # Never silently search only a source prefix. Unsupported oversized
            # routes fail before model/vector work; caller can offer a finer node.
            if len(rows) > 512:
                unavailable.append(route.alias)
                continue  # Validate every other selected locator before recovery.
            if not rows:
                raise ValueError("navigation_node_no_indexed_members")
            members[route.alias] = (binding, tuple(str(i) for i in rows))
    if unavailable:
        raise NavigationCapacityUnavailable(dict.fromkeys(unavailable))
    return members


class NavigationRetriever:
    def __init__(
        self,
        snapshot,
        *,
        selection,
        model=None,
        branch_query=qdrant_branch,
        unit_profile=False,
        conjunct_lists=False,
        unique_anchor_units=False,
        version_blend=False,
        batch_seed_counts=False,
        direct_atom_json=False,
        source_lists=False,
        binding_budget_ms=2000,
        anchor_limit=6,
        capacity_profile="legacy-v1",
        route_coverage=False,
        source_dependencies=False,
        bibliography_series=False,
        linked_rule=False,
        coordinated_reference=False,
        adjacent_condition=False,
        adjacent_companion=False,
        source_expressions=False,
        coordinated_page_breaks=False,
        closed_governed_lists=False,
        external_lists_only=False,
    ):
        self.snapshot = StructuralSnapshot.model_validate(snapshot)
        self.selection = NavigationSelection.model_validate(selection.model_dump(mode="json"))
        self.model = model or ModelGateway()
        self.branch_query = branch_query
        self.repository = StructuralRepository(self.snapshot)
        self.pack = None
        self.candidates = []
        self.route_observations = []
        self.selection_order = []
        self.unit_profile = unit_profile
        if type(coordinated_page_breaks) is not bool or (coordinated_page_breaks and not unit_profile):
            raise ValueError("coordinated_page_breaks_require_explicit_unit_profile")
        self.coordinated_page_breaks = coordinated_page_breaks
        if type(conjunct_lists) is not bool or (conjunct_lists and not unit_profile):
            raise ValueError("conjunct_lists_require_explicit_unit_profile")
        self.conjunct_lists = conjunct_lists
        if type(source_lists) is not bool or (source_lists and not (unit_profile and conjunct_lists)):
            raise ValueError("source_lists_require_explicit_conjunct_units")
        self.source_lists = source_lists
        if type(binding_budget_ms) is not int or binding_budget_ms not in {2000, 5000}:
            raise ValueError("explicit_navigation_binding_budget")
        if (
            type(anchor_limit) is not int
            or anchor_limit not in ({12} if capacity_profile == "rule-extension-v1" else {6, 8})
            or (anchor_limit != 6 and not unique_anchor_units)
        ):
            raise ValueError("explicit_navigation_anchor_limit")
        self.binding_budget_ms, self.anchor_limit = binding_budget_ms, anchor_limit
        if type(unique_anchor_units) is not bool or (unique_anchor_units and not unit_profile):
            raise ValueError("unique_anchor_units_require_explicit_unit_profile")
        self.unique_anchor_units = unique_anchor_units
        if capacity_profile not in ("legacy-v1", "whole-rules-v1", "rule-extension-v1"):
            raise ValueError("navigation_capacity_profile_invalid")
        if capacity_profile == "whole-rules-v1" and not (
            unit_profile and unique_anchor_units and anchor_limit == 8
        ):
            raise ValueError("navigation_capacity_requires_derived_eight_anchor_selection")
        if capacity_profile == "rule-extension-v1" and not (
            unit_profile and unique_anchor_units and anchor_limit == 12
        ):
            raise ValueError("navigation_capacity_requires_derived_twelve_anchor_selection")
        self.capacity_profile = capacity_profile
        if type(version_blend) is not bool or (version_blend and not unit_profile):
            raise ValueError("version_blend_requires_explicit_unit_profile")
        self.version_blend = version_blend
        if type(batch_seed_counts) is not bool or (batch_seed_counts and not unit_profile):
            raise ValueError("batch_seed_counts_require_explicit_unit_profile")
        self.batch_seed_counts = batch_seed_counts
        if type(direct_atom_json) is not bool or (direct_atom_json and not unit_profile):
            raise ValueError("direct_atom_json_requires_explicit_unit_profile")
        self.direct_atom_json = direct_atom_json
        if type(route_coverage) is not bool or (route_coverage and not (unit_profile and version_blend)):
            raise ValueError("route_coverage_requires_explicit_blended_units")
        self.route_coverage = route_coverage
        self.locator_responsibility = None
        if type(source_dependencies) is not bool or (
            source_dependencies
            and not (unit_profile and version_blend and capacity_profile == "whole-rules-v1")
        ):
            raise ValueError("source_dependencies_require_explicit_whole_rules_blended_units")
        self.source_dependencies = source_dependencies
        if type(bibliography_series) is not bool or (bibliography_series and not source_dependencies):
            raise ValueError("bibliography_series_requires_explicit_source_dependencies")
        self.bibliography_series = bibliography_series
        self.source_dependency_acquisition = None
        if type(source_expressions) is not bool or (
            source_expressions
            and not (
                unit_profile
                and conjunct_lists
                and unique_anchor_units
                and version_blend
                and capacity_profile == "whole-rules-v1"
                and not source_lists
            )
        ):
            raise ValueError("source_expressions_require_explicit_whole_rules_conjunct_profile")
        self.source_expressions = source_expressions
        if type(adjacent_condition) is not bool or (adjacent_condition and not source_expressions):
            raise ValueError("adjacent_condition_requires_source_expressions")
        self.adjacent_condition = adjacent_condition
        if type(adjacent_companion) is not bool or (adjacent_companion and not source_expressions):
            raise ValueError("adjacent_companion_requires_source_expressions")
        self.adjacent_companion = adjacent_companion
        if type(closed_governed_lists) is not bool or (closed_governed_lists and not source_expressions):
            raise ValueError("closed_governed_lists_require_source_expressions")
        self.closed_governed_lists = closed_governed_lists
        if type(external_lists_only) is not bool or external_lists_only and not linked_rule:
            raise ValueError("external_list_scope_requires_linked_rule")
        self.external_lists_only = external_lists_only
        if type(linked_rule) is not bool or (
            linked_rule and not (bibliography_series and closed_governed_lists)
        ):
            raise ValueError("linked_rule_requires_series_and_closed_lists")
        self.linked_rule = linked_rule
        if type(coordinated_reference) is not bool or (
            coordinated_reference and not (bibliography_series and source_expressions)
        ):
            raise ValueError("coordinated_reference_requires_series_and_source_expressions")
        self.coordinated_reference = coordinated_reference

    def retrieve(self, question, version_ids):
        if set(version_ids) != {b.version_id for b in self.snapshot.bindings}:
            raise ValueError("query_snapshot_versions_mismatch")
        if not self.selection.routes:
            raise ValueError("navigation_routes_required")
        with (
            bounded_stage(settings().structural_retrieval_timeout_seconds),
            stage("navigation_retrieval", revision="published-node-queries-v1"),
        ):
            started = time.monotonic()
            builds = self.repository.builds()
            membership = node_members(self.snapshot, self.selection)
            binding_spent = time.monotonic() - started
            builds_members_spent = binding_spent
            all_hits: list[tuple[Any, Any]] = []
            pools: list[list[str]] = []
            for ordinal, route in enumerate(self.selection.routes, 1):
                binding, allowed = membership[route.alias]
                tokens = self.model.query_tokens(route.query)
                with bounded_stage(5):
                    dense = self.model.embed([route.query], query=True, contract=QUERY_CONTRACT)[0]
                sparse = BM25Encoder(**builds[binding.version_id]).query_vector(route.query)
                observation = dict(
                    route_id=f"Q{ordinal}",
                    alias=route.alias,
                    query=route.query,
                    index=binding.index_name,
                    allowed_ids=list(allowed),
                    query_tokens=tokens,
                    branches=[],
                    rrf_pool=[],
                    bge=None,
                )
                self.route_observations.append(observation)
                orders = []
                version_orders = []
                if self.version_blend:
                    observation.update(
                        recall_scope_profile="node_same_version_blend_v1",
                        source_version_id=binding.version_id,
                        version_branches=[],
                    )
                with bounded_stage(8):
                    for branch, vector in (
                        ("dense", dense),
                        ("bm25", qm.SparseVector(indices=sparse.indices, values=sparse.values)),
                    ):
                        hits = (
                            self.branch_query(
                                binding, self.snapshot, branch, vector, threading.Event(), member_ids=allowed
                            )
                            if branch != "bm25" or sparse.indices
                            else []
                        )
                        if len(hits) > 40 or len({str(h.id) for h in hits}) != len(hits):
                            raise ValueError("navigation_branch_bound")
                        if any(str(h.id) not in allowed or not math.isfinite(h.score) for h in hits):
                            raise ValueError("navigation_branch_scope")
                        orders.append([str(h.id) for h in hits])
                        all_hits.extend((binding, h) for h in hits)
                        observation["branches"].append(
                            dict(
                                branch=branch,
                                query_vector=vector.model_dump(mode="json")
                                if isinstance(vector, qm.SparseVector)
                                else vector,
                                hits=[
                                    dict(id=str(h.id), rank=i, score=h.score, payload=h.payload)
                                    for i, h in enumerate(hits, 1)
                                ],
                            )
                        )
                        if self.version_blend:
                            broad = (
                                self.branch_query(
                                    binding,
                                    self.snapshot,
                                    branch,
                                    vector,
                                    threading.Event(),
                                    member_ids=None,
                                )
                                if branch != "bm25" or sparse.indices
                                else []
                            )
                            if len(broad) > 40 or len({str(h.id) for h in broad}) != len(broad):
                                raise ValueError("navigation_version_branch_bound")
                            if any(not math.isfinite(h.score) for h in broad):
                                raise ValueError("navigation_version_branch_score")
                            version_orders.append([str(h.id) for h in broad])
                            all_hits.extend((binding, h) for h in broad)
                            observation["version_branches"].append(
                                dict(
                                    branch=branch,
                                    query_vector=vector.model_dump(mode="json")
                                    if isinstance(vector, qm.SparseVector)
                                    else vector,
                                    hits=[
                                        dict(id=str(h.id), rank=i, score=h.score, payload=h.payload)
                                        for i, h in enumerate(broad, 1)
                                    ],
                                )
                            )
                ordered = [i for i, _ in fuse_rrf(orders)]
                if self.version_blend:
                    broad_order = [i for i, _ in fuse_rrf(version_orders)]
                    combined = interleave([ordered, broad_order])
                    observation.update(
                        node_rrf_order=ordered,
                        version_rrf_order=broad_order,
                        scope_interleave_order=combined,
                    )
                    ordered = combined
                observation["rrf_pool"] = ordered[:20]
                pools.append(observation["rrf_pool"])
            started = time.monotonic()
            children = self.repository.children({str(h.id) for _, h in all_hits})
            for binding, hit in all_hits:
                c = children[str(hit.id)]
                if str(c["row"].version_id) != binding.version_id:
                    raise ValueError("navigation_hit_version_mismatch")
                expected = child_payload(
                    dict(
                        id=str(hit.id),
                        artifact_id=str(c["row"].artifact_id),
                        version_id=str(c["row"].version_id),
                        span_ids=c["span_ids"],
                        membership_hash=c["row"].membership_hash,
                        text_hash=c["row"].text_hash,
                        parent_node_id=str(c["row"].parent_node_id),
                    ),
                    dict(
                        unit_kind=binding.unit_kind,
                        artifact_id=binding.artifact_id,
                        index_profile_hash=binding.index_profile_hash,
                        embedding_identity=binding.embedding_identity,
                        bm25_hash=binding.bm25_hash,
                    ),
                    dict(
                        workspace_id=self.snapshot.workspace_id,
                        kb_id=self.snapshot.kb_id,
                        version_id=binding.version_id,
                    ),
                )
                if hit.payload != expected:
                    raise ValueError("navigation_hit_identity_mismatch")
            if self.unit_profile:
                from citeweave.navigation_unit_retrieval import retrieve_units

                children_identity_spent = time.monotonic() - started
                binding_spent += children_identity_spent
                return retrieve_units(
                    self,
                    question,
                    children,
                    binding_spent,
                    binding_components_ms=dict(
                        builds_members=builds_members_spent * 1000,
                        children_identity=children_identity_spent * 1000,
                    ),
                )
            pool = list(dict.fromkeys(i for ids in pools for i in ids))
            atoms = self.repository.atoms({e for i in pool for e in children[i]["span_ids"]})
            for i in pool:
                text = "\n".join(atoms[e].text for e in children[i]["span_ids"])
                if text != children[i]["row"].retrieval_text or digest(text) != children[i]["row"].text_hash:
                    raise ValueError("child_text_membership_mismatch")
            binding_spent += time.monotonic() - started
            rankings: list[list[str]] = []
            with (
                bounded_stage(settings().structural_rerank_timeout_seconds),
                stage("navigation_bge", pair_limit=60),
            ):
                for obs, ids in zip(self.route_observations, pools, strict=True):
                    if not ids:
                        rankings.append([])
                        continue
                    response = self.model.structural_rerank(
                        obs["query"], [children[i]["row"].retrieval_text for i in ids]
                    )
                    if (
                        response["body_tokens"] != [children[i]["row"].token_counts["bge"] for i in ids]
                        or response["bge_query"] != obs["query_tokens"]["bge_query"]
                        or response["e5_input"] != obs["query_tokens"]["e5_input"]
                        or len(response["scores"]) != len(ids)
                        or any(not math.isfinite(s) for s in response["scores"])
                    ):
                        raise ValueError("reranker_token_accounting")
                    obs["bge"] = response
                    scores = dict(zip(ids, response["scores"], strict=True))
                    rankings.append(sorted(ids, key=lambda i: (-scores[i], i)))
                    obs["bge_order"] = rankings[-1]
            from types import SimpleNamespace

            self.selection_order = interleave(rankings)
            candidates = {
                i: SimpleNamespace(
                    document_id=children[i]["binding"].document_id,
                    selection_reason="not_selected",
                    seed_rank=None,
                )
                for i in pool
            }
            with bounded_stage(self.binding_budget_ms / 1000 - binding_spent):
                chunks, self.pack = select_evidence(
                    self.selection_order,
                    candidates,
                    {i: children[i] for i in pool},
                    self.repository,
                    ContextTokenizer(self.model),
                    seed_atoms=atoms,
                    fallback_line_continuation=settings().structural_fallback_line_continuation,
                    fallback_paragraph_completion=settings().structural_fallback_paragraph_completion,
                    paragraph_budget_order=settings().structural_paragraph_budget_order,
                    fallback_open_boundary_completion=settings().structural_fallback_open_boundary_completion,
                )
            self.candidates = [
                NavigationCandidate(
                    candidate_id=i,
                    document_id=children[i]["binding"].document_id,
                    version_id=str(children[i]["row"].version_id),
                    artifact_id=str(children[i]["row"].artifact_id),
                    parent_id=str(children[i]["row"].parent_node_id),
                    evidence_ids=children[i]["span_ids"],
                    selection_reason=candidates[i].selection_reason
                    if i in candidates
                    else "outside_route_pool",
                    seed_rank=candidates[i].seed_rank if i in candidates else None,
                )
                for i in children
            ]
            self.pack.decisions.append(
                dict(
                    reason="published_node_queries_v1",
                    selection=self.selection.model_dump(mode="json"),
                    selection_order=self.selection_order,
                    ranking="Per-query BGE, rank round robin; raw scores are not compared across queries",
                )
            )
            return chunks, self.candidates
