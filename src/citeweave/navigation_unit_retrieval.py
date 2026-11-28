"""Explicit navigation-v2 selection: real recall -> derived units -> local BGE -> Pack."""

import math
import time
from types import SimpleNamespace

from citeweave.context_tokens import ContextTokenizer
from citeweave.evidence import digest
from citeweave.evidence_selection import select_evidence
from citeweave.model_client import GatewayError
from citeweave.navigation_contract import NavigationCandidate, NavigationUnitCandidate
from citeweave.navigation_retrieval import interleave
from citeweave.navigation_units import (
    CLOSED_GOVERNED_LIST_REVISION,
    COORDINATED_PAGE_BREAK_REVISION,
    EXPRESSION_REVISION,
    EXTERNAL_LIST_REVISION,
    SOURCE_LIST_REVISION,
    bind_unit_pack,
    route_units,
    unit_children,
)
from citeweave.settings import settings
from citeweave.structural_repository import ATOM_READ_LIMIT
from citeweave.trace import bounded_stage, stage


def composed_rerank_query(model, original, focused):
    proposed = original + "\n" + focused
    if len(proposed) <= 512:
        try:
            return proposed, model.query_tokens(proposed), "original_plus_route_v1"
        except GatewayError as exc:
            if exc.code != "model_http_422":
                raise
            # Record rejection, do not claim a particular token-limit cause from
            # an opaque HTTP code. The original already passed query admission.
            reason = "composed_query_http422_original_admitted_fallback"
    else:
        reason = "composed_query_character_bound_original_admitted_fallback"
    return original, model.query_tokens(original), reason


def admit_material_parents(children, observations):
    """Keep complete parents within the existing aggregate atom-read bound.

    Only overflow changes admission. Existing route/RRF order round robin
    determines first parent occurrence; no question, source text or Gold score
    participates. A parent is included in full or explicitly unavailable.
    """
    parents = {str(c["parent"].id): c["parent"] for c in children.values()}
    all_ids = {e for p in parents.values() for e in p.content_ids}
    if len(all_ids) <= ATOM_READ_LIMIT:
        return children, {}
    admitted, rejected, ids = set(), {}, set()
    for identity in interleave([o["rrf_pool"] for o in observations]):
        child = children[identity]
        parent_id = str(child["parent"].id)
        if parent_id in admitted or parent_id in rejected:
            continue
        parent_ids = set(child["parent"].content_ids)
        if len(ids | parent_ids) <= ATOM_READ_LIMIT:
            admitted.add(parent_id)
            ids.update(parent_ids)
        else:
            rejected[parent_id] = len(parent_ids)
    if not admitted:
        raise ValueError("evidence_read_limit")
    return {i: c for i, c in children.items() if str(c["parent"].id) in admitted}, rejected


def retrieve_units(retriever, question, children, binding_spent, *, binding_components_ms=None):
    repository, model = retriever.repository, retriever.model
    binding_budget_ms = getattr(retriever, "binding_budget_ms", 2000)
    started = time.monotonic()
    material_children = children
    if getattr(retriever, "version_blend", False):
        pooled = {i for observation in retriever.route_observations for i in observation["rrf_pool"]}
        if len(pooled) > 60 or not pooled <= children.keys():
            raise ValueError("navigation_material_pool_bound")
        # Raw hits remain auditable, but only the admitted RRF pool can supply
        # derived model input. Do not expand every out-of-pool hit's full parent.
        for child in children.values():
            if digest(child["row"].retrieval_text) != child["row"].text_hash:
                raise ValueError("child_text_hash_mismatch")
        material_children = {i: children[i] for i in pooled}
    read_rejections = {}
    if getattr(retriever, "version_blend", False):
        material_children, read_rejections = admit_material_parents(
            material_children, retriever.route_observations
        )
    parents = {str(c["parent"].id): c["parent"] for c in material_children.values()}
    ids = {e for p in parents.values() for e in p.content_ids}
    # Same immutable bounded atom validator; no evaluation dataset or Gold read.
    if getattr(retriever, "direct_atom_json", False):
        with stage("navigation_atom_json_read", complete_parent_validation=True):
            atoms = repository.atoms(ids, direct_json=True)
    else:
        atoms = repository.atoms(ids)
    for child in material_children.values():
        text = "\n".join(atoms[e].text for e in child["span_ids"])
        if text != child["row"].retrieval_text or digest(text) != child["row"].text_hash:
            raise ValueError("child_text_membership_mismatch")
    proposals = []
    coordinated_page_breaks = getattr(retriever, "coordinated_page_breaks", False)
    closed_governed_lists = getattr(retriever, "closed_governed_lists", False)
    external_lists_only = getattr(retriever, "external_lists_only", False)
    for observation in retriever.route_observations:
        admitted_pool = (
            [i for i in observation["rrf_pool"] if i in material_children]
            if read_rejections
            else observation["rrf_pool"]
        )
        units, rejected = route_units(
            admitted_pool,
            children,
            atoms,
            conjunct_lists=getattr(retriever, "conjunct_lists", False),
            source_lists=getattr(retriever, "source_lists", False),
            source_expressions=getattr(retriever, "source_expressions", False),
            coordinated_page_breaks=coordinated_page_breaks,
            closed_governed_lists=closed_governed_lists,
            external_lists_only=external_lists_only,
        )
        if read_rejections:
            rejected.extend(
                dict(
                    reason="whole_parent_atom_read_bound",
                    anchor_child_id=i,
                    parent_id=str(children[i]["parent"].id),
                    parent_atoms=read_rejections[str(children[i]["parent"].id)],
                    aggregate_atom_limit=ATOM_READ_LIMIT,
                    authority="unread_parent_not_evidence_not_semantic_completeness",
                )
                for i in observation["rrf_pool"]
                if i not in material_children
            )
        proposals.append(units)
        observation.update(unit_derivation="navigation-physical-units-v1", unit_rejections=rejected)
        if getattr(retriever, "conjunct_lists", False):
            observation.update(
                unit_derivation="navigation-conjunct-units-v1",
                conjunct_list_profile="physical-conjunct-list-v1",
            )
        if getattr(retriever, "source_lists", False):
            observation.update(
                unit_derivation=SOURCE_LIST_REVISION,
                source_list_profile="source-layout-v1",
            )
        if getattr(retriever, "source_expressions", False):
            observation.update(
                unit_derivation=EXPRESSION_REVISION, source_expression_profile=EXPRESSION_REVISION
            )
    atoms_route_units_spent = time.monotonic() - started
    prior_binding_ms = binding_spent * 1000
    binding_spent += atoms_route_units_spent
    rankings, all_units = [], {}
    linked_origins = {}
    components = binding_components_ms or {}
    with (
        bounded_stage(settings().structural_rerank_timeout_seconds),
        stage(
            "navigation_unit_bge",
            pair_limit=60,
            prior_binding_ms=prior_binding_ms,
            binding_components_ms=dict(
                builds_members=components.get("builds_members", "NOT_AVAILABLE"),
                children_identity=components.get("children_identity", "NOT_AVAILABLE"),
                atoms_route_units=atoms_route_units_spent * 1000,
            ),
            binding_spent_ms=binding_spent * 1000,
            binding_budget_ms=binding_budget_ms,
            binding_remaining_ms=binding_budget_ms - binding_spent * 1000,
        ),
    ):
        for observation, units in zip(retriever.route_observations, proposals, strict=True):
            counts = ContextTokenizer(model).count([u["text"] for u in units])
            eligible = []
            eligible_counts = []
            for unit, count in zip(units, counts, strict=True):
                if 0 < count["bge"] <= 318:
                    eligible.append(unit)
                    eligible_counts.append(count["bge"])
                else:
                    observation["unit_rejections"].append(
                        dict(
                            unit_id=unit["unit_id"],
                            anchor_child_id=unit["anchor_child_id"],
                            evidence_ids=unit["evidence_ids"],
                            reason=(
                                "whole_unit_no_tokens" if count["bge"] == 0 else "whole_unit_token_bound"
                            ),
                            measured_context_tokens=count["bge"],
                        )
                    )
            actual_query, tokens, reason = composed_rerank_query(model, question, observation["query"])
            observation.update(
                unit_pool=eligible,
                unit_body_tokens=eligible_counts,
                actual_rerank_query=actual_query,
                rerank_query_tokens=tokens,
                rerank_query_plan=reason,
            )
            response = (
                model.structural_rerank(actual_query, [u["text"] for u in eligible]) if eligible else None
            )
            if response and (
                len(response["scores"]) != len(eligible)
                or response["body_tokens"] != eligible_counts
                or response["bge_query"] != tokens["bge_query"]
                or response["e5_input"] != tokens["e5_input"]
                or any(not math.isfinite(s) for s in response["scores"])
            ):
                raise ValueError("navigation_unit_reranker_accounting")
            values = (
                dict(zip([u["unit_id"] for u in eligible], response["scores"], strict=True))
                if response
                else {}
            )
            ranked = sorted(values, key=lambda i: (-values[i], i))
            observation.update(bge=response, bge_order=ranked)
            rankings.append(ranked)
            if getattr(retriever, "linked_rule", False):
                from citeweave.navigation_linked_rule import focused_linked_rule

                for unit in focused_linked_rule(model, observation, eligible, eligible_counts):
                    linked_origins.setdefault(unit["unit_id"], unit)
            if getattr(retriever, "version_blend", False):
                for unit in eligible:
                    # The unit ID commits to immutable parent+span membership,
                    # not a route-specific discovery anchor. Keep first actual
                    # route/recall occurrence as its single selection anchor.
                    canonical = all_units.setdefault(unit["unit_id"], unit)
                    if (
                        canonical["parent_id"] != unit["parent_id"]
                        or canonical["evidence_ids"] != unit["evidence_ids"]
                        or canonical["text"] != unit["text"]
                    ):
                        raise ValueError("navigation_unit_identity_conflict")
                    unit["canonical_anchor_child_id"] = canonical["anchor_child_id"]
            else:
                all_units.update({u["unit_id"]: u for u in eligible})
    units = list(all_units.values())
    derived = unit_children(units, children)
    unique_anchors = getattr(retriever, "unique_anchor_units", False)
    anchor_limit = getattr(retriever, "anchor_limit", 6)
    capacity_profile = getattr(retriever, "capacity_profile", "legacy-v1")
    unit_limit = 14 if capacity_profile == "rule-extension-v1" else 12
    if unique_anchors:
        for identity, child in derived.items():
            child["selection_anchor_id"] = all_units[identity]["anchor_child_id"]
    retriever.selection_order = interleave(rankings)
    if getattr(retriever, "route_coverage", False):
        from citeweave.navigation_coverage import locator_responsibility_order

        retriever.selection_order, retriever.locator_responsibility = locator_responsibility_order(
            rankings, retriever.route_observations, all_units
        )
    candidates = {
        i: SimpleNamespace(
            document_id=derived[i]["binding"].document_id, selection_reason="not_selected", seed_rank=None
        )
        for i in derived
    }
    material = {e: atoms[e] for u in units for e in u["evidence_ids"]}
    selector = select_evidence
    if getattr(retriever, "batch_seed_counts", False):
        from citeweave.seed_token_batching import select_seed_batched

        selector = select_seed_batched
    with (
        bounded_stage(binding_budget_ms / 1000 - binding_spent) as pack_deadline,
        stage("navigation_unit_pack", seed_limit=unit_limit if unique_anchors else 6),
    ):
        chunks, retriever.pack = selector(
            retriever.selection_order,
            candidates,
            derived,
            repository,
            ContextTokenizer(model),
            parent_expansion=False,
            seed_atoms=material,
            seed_limit=unit_limit if unique_anchors else 6,
            seed_anchor_limit=anchor_limit if unique_anchors else None,
            capacity_profile=capacity_profile,
        )
        bind_unit_pack(retriever.pack, units, children)
        if coordinated_page_breaks:
            retriever.pack.decisions.append(dict(reason=COORDINATED_PAGE_BREAK_REVISION))
        if closed_governed_lists:
            retriever.pack.decisions.append(dict(reason=CLOSED_GOVERNED_LIST_REVISION))
        if external_lists_only:
            retriever.pack.decisions.append(dict(reason=EXTERNAL_LIST_REVISION))
        if getattr(retriever, "route_coverage", False):
            selected_ids = {s.evidence_id for s in retriever.pack.spans}
            responsibility = dict(retriever.locator_responsibility)
            responsibility["obligations"] = [
                dict(
                    row,
                    retained=bool(row["unit_id"])
                    and set(all_units[row["unit_id"]]["evidence_ids"]) <= selected_ids,
                    omission_reason=(
                        candidates[row["unit_id"]].selection_reason
                        if row["unit_id"]
                        else "no_eligible_whole_unit"
                    ),
                )
                for row in responsibility["obligations"]
            ]
            retriever.locator_responsibility = responsibility
            retriever.pack.decisions.append(
                dict(reason="navigation_locator_responsibility_v1", plan=responsibility)
            )
        if getattr(retriever, "source_lists", False):
            retriever.pack.decisions.append(
                dict(
                    reason=SOURCE_LIST_REVISION,
                    boundary="Literal bullet body columns and adjacent colon-governed lists; original spans, coordinates, source order and whole-unit limits unchanged; not semantic proof",
                )
            )
        if getattr(retriever, "version_blend", False):
            retriever.pack.decisions.append(
                dict(
                    reason="navigation_node_version_blend_v1",
                    child_pool_limit_per_query=20,
                    unit_pair_limit_total=60,
                    geometry_material="Complete parents of RRF-pool children only; unchanged2000-atom repository read bound; raw outside-pool hits are not model context",
                    scope="Each actual query searches its selected node and that same authorized immutable source version; other source versions are not added",
                    ranking="Independent node/version RRF orders, node-first rank interleave with duplicate IDs removed; original+focused BGE unchanged",
                )
            )
        if unique_anchors:
            if len(retriever.pack.seed_child_ids) > anchor_limit:
                raise ValueError("navigation_actual_anchor_limit")
            retriever.pack.decisions.append(
                dict(
                    reason="navigation_unique_anchor_selection_v1",
                    actual_anchor_limit=anchor_limit,
                    derived_unit_limit=unit_limit,
                    actual_anchor_ids=list(retriever.pack.seed_child_ids),
                    boundary=(
                        "Whole-rules-v1 base membership is immutable; only whole units append within the fixed rule-extension-v1 envelope; ranking and original spans unchanged"
                        if capacity_profile == "rule-extension-v1"
                        else "More complete units may share existing actual published children; whole-rules-v1 allows3750 seed characters and2304 final token proxy; other bounds unchanged"
                        if capacity_profile == "whole-rules-v1"
                        else "More complete units may share existing actual published children; unchanged seed/final atom, byte and token budgets"
                    ),
                )
            )
    retriever.candidates = [
        NavigationCandidate(
            candidate_id=i,
            document_id=c["binding"].document_id,
            version_id=str(c["row"].version_id),
            artifact_id=str(c["row"].artifact_id),
            parent_id=str(c["row"].parent_node_id),
            evidence_ids=c["span_ids"],
            selection_reason="raw_retrieved_child_not_unit_rank",
            seed_rank=None,
        )
        for i, c in children.items()
    ]
    retriever.candidates.extend(
        NavigationUnitCandidate(
            candidate_id=i,
            unit_revision=all_units[i].get("unit_revision", "navigation-physical-units-v1"),
            anchor_child_id=all_units[i]["anchor_child_id"],
            document_id=derived[i]["binding"].document_id,
            version_id=str(derived[i]["row"].version_id),
            artifact_id=str(derived[i]["row"].artifact_id),
            parent_id=str(derived[i]["row"].parent_node_id),
            evidence_ids=all_units[i]["evidence_ids"],
            selection_reason=candidates[i].selection_reason,
            seed_rank=candidates[i].seed_rank,
        )
        for i in derived
    )
    retriever.pack.decisions.append(
        dict(
            reason="published_node_queries_v1",
            selection=retriever.selection.model_dump(mode="json"),
            selection_order=retriever.selection_order,
            ranking=(
                EXPRESSION_REVISION
                if getattr(retriever, "source_expressions", False)
                else SOURCE_LIST_REVISION
                if getattr(retriever, "source_lists", False)
                else "navigation-conjunct-units-v1"
                if getattr(retriever, "conjunct_lists", False)
                else "navigation-physical-units-v1"
            )
            + (
                (
                    "; per-query BGE original+route; selected-locator whole-unit obligations first, then remaining rank round robin"
                    if getattr(retriever, "route_coverage", False)
                    else "; per-query BGE original+route; rank round robin"
                )
                + f"; <={unit_limit}whole units over <={anchor_limit}actual anchors under "
                + (
                    "rule-extension-v1 immutable-base append; fixed capacity"
                    if capacity_profile == "rule-extension-v1"
                    else "whole-rules-v1 capacity; other bounds unchanged"
                    if capacity_profile == "whole-rules-v1"
                    else "unchanged byte/token budgets"
                )
                if unique_anchors
                else "; per-query BGE original+route; rank round robin; <=6whole units under unchanged byte/token budgets"
            ),
        )
    )
    if getattr(retriever, "source_dependencies", False):
        from citeweave.navigation_crossrefs import append_source_dependencies

        remaining = (pack_deadline - time.monotonic()) * 1000
        dependency_started = time.monotonic()
        with (
            bounded_stage(remaining / 1000),
            stage(
                "navigation_published_reference_dependencies",
                maximum_hops=1,
                query_pairs_and_anchors="UNCHANGED_BASE_PLUS_DECLARED_REFERENCE_READS",
            ),
        ):
            base = retriever.pack
            chunks = append_source_dependencies(retriever, chunks, units, atoms)
            if len(linked_origins) == 1:
                from citeweave.navigation_linked_rule import append_linked_rule

                origin = next(iter(linked_origins.values()))
                chunks = append_linked_rule(retriever, base, chunks, children, atoms, origin)
            if getattr(retriever, "coordinated_reference", False):
                from citeweave.navigation_coordinated_references import append_coordinated_reference

                chunks = append_coordinated_reference(retriever, chunks, atoms)
        if retriever.source_dependency_acquisition is not None:
            retriever.source_dependency_acquisition["timing"] = dict(
                original_binding_budget_ms=binding_budget_ms,
                binding_remaining_at_entry_ms=remaining,
                elapsed_ms=(time.monotonic() - dependency_started) * 1000,
                boundary="Existing outer retrieval deadline and remaining binding budget; no reset",
            )
    if (
        getattr(retriever, "adjacent_condition", False) or getattr(retriever, "adjacent_companion", False)
    ) and (pack_deadline > time.monotonic()):
        from citeweave.navigation_rule_conditions import complete_rule_condition

        with stage("navigation_adjacent_rule_condition"):
            chunks = complete_rule_condition(retriever, chunks, units, children, atoms, pack_deadline)
    return chunks, retriever.candidates
