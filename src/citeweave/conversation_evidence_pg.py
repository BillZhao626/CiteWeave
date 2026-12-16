"""Existing structural RAG adapter and durable documentary acceptance checks."""

from sqlalchemy import select

from citeweave.answering import citation_for
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence import CurrentEvidence, assemble, make_result
from citeweave.db import transaction
from citeweave.domain import VersionRow
from citeweave.model_client import GatewayError
from citeweave.navigation_retrieval import NavigationCapacityUnavailable, NavigationRetriever
from citeweave.retrieval_planning import flat_outline, retired_topic_search
from citeweave.schemas import QueryCreate
from citeweave.source_metadata import normalize_source_metadata
from citeweave.structural_repository import StructuralRepository, capture
from citeweave.structural_retrieval import TRANSIENT, StructuralRetriever, qdrant_branch
from citeweave.trace import bounded_stage, stage


def current_citations(chunks):
    """Bind one read-only set of versions. Each quote still resolves independently."""
    from citeweave.settings import settings

    if not settings().structural_bound_reads or not chunks:
        return tuple(citation_for(c, f"E{i}") for i, c in enumerate(chunks, 1))
    versions = {c.version_id for c in chunks}
    with transaction() as db:
        # Keep strong references for Session.get inside citation_for.
        loaded = list(db.scalars(select(VersionRow).where(VersionRow.id.in_(versions))))
        if {v.id for v in loaded} != versions:
            raise CoreConflict("documentary_document_identity_conflict")
        return tuple(citation_for(c, f"E{i}", session=db) for i, c in enumerate(chunks, 1))


class StructuralEvidenceRetriever:
    """No default model: local tests explicitly inject deterministic adapters.

    Reuses capture, Dense/BM25/RRF/BGE, selection and citation binding unchanged.
    No QueryRun is fabricated and no v0.1 final is published before acceptance.
    """

    def __init__(self, *, model, branch_query=qdrant_branch, navigation_policy="selected-routes-v1"):
        if navigation_policy not in {"selected-routes-v1", "native-recall-first-v1"}:
            raise ValueError("navigation_policy_invalid")
        self.model = model
        self.branch_query = branch_query
        self.navigation_policy = navigation_policy

    def read(self, db, workspace, scope, version, atom, **window):
        """The same authorized source capability used by the Agent span adapter."""
        from citeweave.source_windows import read_source_window

        return read_source_window(db, workspace, scope, version, atom, **window)

    def read_location(self, db, workspace, scope, catalogue, alias, *, read_scope="subtree"):
        from citeweave.source_windows import read_published_location

        return read_published_location(db, workspace, scope, catalogue, alias, read_scope=read_scope)

    def retrieve(self, workspace, scope, query, *, lexical_hint=None, navigation=None, lookup=None):
        from citeweave.conversations import _scope

        # Preserve the existing query admission length/token contracts.
        body = QueryCreate(kb_id=scope.kb_id, question=query, profile="telecom-structural-v1")
        tokens = self.model.query_tokens(query)
        actual_query, plan = query, None
        from citeweave.settings import settings

        if (
            settings().structural_lexical_query
            and lexical_hint
            and not (navigation is not None and navigation.routes)
        ):
            from citeweave.retrieval_planning import LexicalQueryPlan

            plan = LexicalQueryPlan(original_query=query, lexical_hint=lexical_hint)
            actual_query = plan.lexical_hint
            # Original admission is still checked above. No token clipping or
            # silent enlargement of either query contract is permitted.
            tokens = self.model.query_tokens(actual_query)
        if navigation is not None and navigation.routes:
            tokens = self.model.query_tokens(query)
        with transaction() as db:
            _scope(db, workspace, scope, current=True)
            snapshot = capture(db, workspace, body, list(scope.version_ids), tokens)
            from citeweave.document_profiles import native_office

            native = self.navigation_policy == "native-recall-first-v1" and all(
                native_office(db.get(VersionRow, v).profile) for v in scope.version_ids
            )
        advisory = None
        if (
            navigation is not None
            and navigation.routes
            and (
                navigation.catalogue.scope != scope
                or str(navigation.catalogue.workspace_id) != str(workspace)
            )
        ):
            raise CoreConflict("navigation_retrieval_scope")
        if self.navigation_policy == "native-recall-first-v1" and native:
            if navigation is not None and navigation.catalogue.bindings != tuple(snapshot.bindings):
                raise CoreConflict("navigation_snapshot_conflict")
            advisory, navigation = navigation, None
            actual_query, plan = query, None
        projection = None
        if lookup is not None:
            from citeweave.retrieval_planning import LookupSearch

            if (
                not isinstance(lookup, LookupSearch)
                or settings().turn_lookup_evidence != "document"
                or lookup.original_query != query
                or plan is not None
                or lexical_hint
                or not flat_outline(navigation)
            ):
                raise CoreConflict("lookup_search_unavailable")
            projection = lookup
        elif settings().structural_retired_topic_projection and plan is None and flat_outline(navigation):
            projection = retired_topic_search(query)
        if projection is not None:
            catalogue = navigation.catalogue
            if (
                catalogue.scope != scope
                or str(catalogue.workspace_id) != snapshot.workspace_id
                or catalogue.bindings != tuple(snapshot.bindings)
            ):
                raise CoreConflict("lookup_search_scope" if lookup else "retired_topic_search_identity")
            actual_query = projection.projected_query
            snapshot = snapshot.model_copy(update={"query_tokens": self.model.query_tokens(actual_query)})
        retriever: StructuralRetriever | NavigationRetriever
        if navigation is not None and navigation.routes:
            if not settings().structural_navigation_query:
                raise CoreConflict("navigation_retrieval_not_enabled")
            if navigation.catalogue.scope != scope or str(navigation.catalogue.workspace_id) != str(
                workspace
            ):
                raise CoreConflict("navigation_retrieval_scope")
            retriever = NavigationRetriever(
                snapshot,
                selection=navigation,
                model=self.model,
                branch_query=self.branch_query,
                unit_profile=settings().structural_navigation_units,
                conjunct_lists=settings().structural_navigation_conjunct_lists,
                unique_anchor_units=settings().structural_navigation_unique_anchor_units,
                version_blend=settings().structural_navigation_version_blend,
                batch_seed_counts=settings().structural_navigation_batch_seed_counts,
                direct_atom_json=settings().structural_navigation_direct_atom_json,
                source_lists=settings().structural_navigation_source_lists,
                route_coverage=settings().structural_navigation_route_coverage,
                source_dependencies=settings().structural_navigation_source_dependencies,
                bibliography_series=settings().structural_navigation_bibliography_series,
                linked_rule=settings().structural_navigation_linked_rule,
                coordinated_reference=settings().structural_navigation_coordinated_reference,
                adjacent_condition=settings().structural_navigation_adjacent_condition,
                adjacent_companion=settings().structural_navigation_adjacent_companion,
                source_expressions=settings().structural_navigation_source_expressions,
                coordinated_page_breaks=settings().structural_navigation_coordinated_page_breaks,
                closed_governed_lists=settings().structural_navigation_closed_governed_lists,
                external_lists_only=settings().structural_navigation_external_lists_only,
                binding_budget_ms=settings().structural_navigation_binding_ms,
                anchor_limit=settings().structural_navigation_anchor_limit,
                capacity_profile=settings().structural_navigation_capacity,
            )
            plan = None
            actual_query = query
        else:
            if (
                settings().structural_paired_record_layout
                and plan is None
                and projection is None
                and advisory is None
            ):
                retriever = StructuralRetriever(
                    snapshot, model=self.model, branch_query=self.branch_query, record_layout_question=query
                )
            else:
                retriever = StructuralRetriever(snapshot, model=self.model, branch_query=self.branch_query)
                if (
                    (
                        settings().structural_passage_selection != "off"
                        or settings().structural_passage_budget != "legacy-v1"
                    )
                    and projection is None
                    and advisory is None
                ):
                    retriever.passage_question = query
        try:
            chunks, _ = retriever.retrieve(actual_query, [str(v) for v in scope.version_ids])
        except NavigationCapacityUnavailable as exc:
            if not settings().interpretation_route_fallback or navigation is None:
                raise
            # Optional locator capacity is not source authorization. Reuse only
            # the original admitted query/snapshot/scope; no prefix search,
            # new source, higher cap or extra model decision is introduced.
            retriever = StructuralRetriever(snapshot, model=self.model, branch_query=self.branch_query)
            chunks, _ = retriever.retrieve(query, [str(v) for v in scope.version_ids])
            if retriever.pack is None:
                raise CoreConflict("structural_evidence_pack_required")
            retriever.pack.decisions.append(
                dict(
                    reason="navigation_capacity_original_scope_v1",
                    selection=navigation.model_dump(mode="json"),
                    unavailable_aliases=list(exc.aliases),
                    membership_limit=512,
                    actual_query=query,
                    actual_profile="telecom-structural-v1",
                )
            )
        if retriever.pack is None:
            raise CoreConflict("structural_evidence_pack_required")
        if (
            settings().structural_source_option_aliases
            and plan is None
            and projection is None
            and advisory is None
            and (navigation is None or flat_outline(navigation))
        ):
            retriever, snapshot, chunks = self._resolve_missing_options(
                workspace, scope, query, retriever, chunks
            )
        if advisory is not None:
            from citeweave.retrieval_planning import NativeOriginalQueryRecall

            retriever.pack.decisions.append(
                NativeOriginalQueryRecall(
                    navigation=advisory,
                    actual_query=query,
                ).model_dump(mode="json")
            )
        if plan is not None:
            retriever.pack = retriever.pack.model_copy(
                update=dict(
                    decisions=[
                        *retriever.pack.decisions,
                        dict(reason="lexical_query_plan_v1", plan=plan.model_dump(mode="json")),
                    ]
                )
            )
        if projection is not None:
            retriever.pack.decisions.append(projection.model_dump(mode="json"))
        return CurrentEvidence(
            snapshot=snapshot,
            pack=retriever.pack,
            citations=current_citations(chunks),
        )

    def _resolve_missing_options(self, workspace, scope, query, baseline, chunks):
        from citeweave.conversations import _scope
        from citeweave.fallback_markdown_opening import markdown_opening_receipt
        from citeweave.source_option_aliases import requested_short_options, source_option_projection

        snapshot = baseline.snapshot
        original = baseline, snapshot, chunks
        if (
            baseline.pack.degraded
            or markdown_opening_receipt(baseline.pack)
            or not requested_short_options(query)
        ):
            return original
        with transaction() as db:
            _scope(db, workspace, scope, current=True)
            plan = source_option_projection(db, snapshot, query)
        if plan is None:
            return original
        required = {str(a.evidence_id) for a in plan.aliases}
        if required & {s.evidence_id for s in baseline.pack.spans}:
            return original
        try:
            with bounded_stage(12), stage("scoped_source_option_alias_retrieval"):
                projected = snapshot.model_copy(
                    update={"query_tokens": self.model.query_tokens(plan.projected_query)}
                )
                candidate = StructuralRetriever(projected, model=self.model, branch_query=self.branch_query)
                result, _ = candidate.retrieve(plan.projected_query, [str(v) for v in scope.version_ids])
        except (GatewayError, TimeoutError) as exc:
            if isinstance(exc, GatewayError) and exc.code not in TRANSIENT | {"model_http_422"}:
                raise
            return original
        if (
            not candidate.pack
            or candidate.pack.degraded
            or not required <= {s.evidence_id for s in candidate.pack.spans}
            or markdown_opening_receipt(candidate.pack)
        ):
            return original
        candidate.pack.decisions.append(plan.model_dump(mode="json"))
        return candidate, projected, result


def validate_durable_result(db, workspace, run_id, context, decision, result):
    # The transaction already holds current scope/authorization locks. Re-resolve
    # ALL pack spans, not just cited labels, against immutable stored atoms/builds.
    snapshot = result.snapshot
    from citeweave.evidence_selection import rule_extension_capacity_decision
    from citeweave.navigation_crossrefs import REVISION, dependency_envelope, verify_dependencies
    from citeweave.paired_record_layout import layout_receipt, verify_layout
    from citeweave.settings import settings

    extension = settings().structural_navigation_capacity == "rule-extension-v1" and [
        d for d in result.evidence_pack.decisions if d.get("reason") == "navigation_pack_capacity_v1"
    ] == [rule_extension_capacity_decision()]
    anchor_limit = 12 if extension else 8
    dependencies = [d for d in result.evidence_pack.decisions if d.get("reason") == REVISION]
    try:
        layout = layout_receipt(result.evidence_pack, snapshot)
    except (TypeError, KeyError, ValueError):
        raise CoreConflict("documentary_paired_record_layout_source_conflict") from None
    additional_children = (
        dependencies[0]["acquisition"]["dependency_child_ids"] if len(dependencies) == 1 else []
    )
    from citeweave.named_entries import admits_seventh
    from citeweave.passage_operands import admit_operand_anchor
    from citeweave.passage_related import admit_clock_anchor

    base_anchors = (
        dependencies[0]["base"]["seed_child_ids"]
        if len(dependencies) == 1
        else result.evidence_pack.seed_child_ids
    )
    if layout:
        if dependencies or extension or not settings().structural_paired_record_layout:
            raise CoreConflict("documentary_paired_record_layout_source_conflict")
        base_anchors = layout["base_seed_child_ids"]
        additional_children = [s.seed_child_id for s in result.evidence_pack.spans[layout["base_count"] :]]
    from citeweave.ranked_paragraph_context import REVISION as RANKED_CONTEXT_REVISION
    from citeweave.ranked_paragraph_context import admission_anchors

    ranked_contexts = [
        d for d in result.evidence_pack.decisions if d.get("reason") == RANKED_CONTEXT_REVISION
    ]
    if ranked_contexts:
        if (
            dependencies
            or layout
            or extension
            or not settings().structural_ranked_paragraph_completion
            or not settings().structural_source_corridor_completion
            or len(ranked_contexts) > settings().structural_ranked_paragraph_admissions
        ):
            raise CoreConflict("documentary_ranked_paragraph_not_enabled")
        try:
            base_anchors, additional_children = admission_anchors(result.evidence_pack)
        except (KeyError, TypeError, ValueError):
            raise CoreConflict("documentary_ranked_paragraph_anchor_conflict") from None
    scope = context.request.scope
    if (
        snapshot.workspace_id != str(workspace)
        or snapshot.kb_id != str(scope.kb_id)
        or {b.version_id for b in snapshot.bindings} != {str(v) for v in scope.version_ids}
        or len(snapshot.bindings) != len(scope.version_ids)
        or len(result.evidence_pack.spans)
        > (dependency_envelope()["combined_atom_limit"] if dependencies else 96)
        or len(base_anchors) > anchor_limit
        or result.evidence_pack.seed_child_ids != list(dict.fromkeys(base_anchors + additional_children))
        or (
            len(base_anchors) > 6
            and not (
                not (layout or extension or ranked_contexts or dependencies)
                and (
                    admit_clock_anchor(result.evidence_pack, settings())
                    or admit_operand_anchor(result.evidence_pack, settings())
                    or admits_seventh(result.evidence_pack, settings())
                )
            )
            and not any(
                d.get("reason") == "navigation_unique_anchor_selection_v1"
                and d.get("actual_anchor_limit") == anchor_limit
                and d.get("actual_anchor_ids") == base_anchors
                for d in result.evidence_pack.decisions
            )
        )
    ):
        raise CoreConflict("documentary_scope_or_pack_conflict")
    versions = {
        str(v.id): v
        for v in db.scalars(select(VersionRow).where(VersionRow.id.in_(context.request.scope.version_ids)))
    }
    if any(d.get("reason") == "native_original_query_recall_v1" for d in result.evidence_pack.decisions):
        from citeweave.document_profiles import native_office

        if len(versions) != len(scope.version_ids) or not all(
            native_office(v.profile) for v in versions.values()
        ):
            raise CoreConflict("documentary_native_recall_profile_conflict")
    for binding in snapshot.bindings:
        version = versions.get(binding.version_id)
        if not version or str(version.document_id) != binding.document_id:
            raise CoreConflict("documentary_document_identity_conflict")
        if binding.source_metadata is None and normalize_source_metadata(version.source_metadata):
            # Old snapshots remain readable, but cannot be submitted as new
            # acceptances that omit an existing immutable registration.
            raise CoreConflict("documentary_source_metadata_required")
    repository = StructuralRepository(snapshot, session=db)
    repository.builds()
    atoms = repository.atoms({s.evidence_id for s in result.evidence_pack.spans})
    from citeweave.source_option_aliases import option_alias_receipt, source_option_projection

    try:
        alias = option_alias_receipt(result.evidence_pack, snapshot)
        if alias and alias != source_option_projection(db, snapshot, decision.selected_query):
            raise ValueError("documentary_option_alias_source_identity")
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_option_alias_source_conflict") from None
    try:
        verify_dependencies(repository, result.evidence_pack, dict(atoms))
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_source_dependency_proof_conflict") from None
    from citeweave.navigation_rule_conditions import condition_receipt, verify_condition

    try:
        if adjacent := condition_receipt(result.evidence_pack):
            verify_condition(repository, result.evidence_pack, adjacent)
    except (KeyError, StopIteration, TypeError, ValueError):
        raise CoreConflict("documentary_adjacent_condition_proof_conflict") from None
    material = CurrentEvidence(
        snapshot=snapshot,
        pack=result.evidence_pack,
        citations=tuple(
            citation_for(atoms[s.evidence_id], s.label, session=db) for s in result.evidence_pack.spans
        ),
    )
    # Verify lineage against the same immutable artifact, without selecting or
    # reranking again. Pack contents cannot point to an unrelated frozen span.
    children = repository.children(set(result.evidence_pack.seed_child_ids))
    from citeweave.passage_evidence import verify as verify_passages
    from citeweave.retained_passages import verify as verify_retained

    try:
        verify_retained(repository, result.evidence_pack, decision.selected_query, settings())
        verify_passages(repository, children, result.evidence_pack, decision.selected_query, settings())
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_passage_identity_conflict") from None
    from citeweave.ranked_paragraph_context import MAX_ADMISSIONS
    from citeweave.ranked_paragraph_context import REVISION as PARAGRAPH_REVISION
    from citeweave.ranked_paragraph_context import verify as verify_ranked_paragraph

    ranked_paragraphs = [d for d in result.evidence_pack.decisions if d.get("reason") == PARAGRAPH_REVISION]
    if ranked_paragraphs:
        if (
            not settings().structural_ranked_paragraph_completion
            or not settings().structural_source_corridor_completion
            or len(ranked_paragraphs) > MAX_ADMISSIONS
            or len(ranked_paragraphs) > settings().structural_ranked_paragraph_admissions
        ):
            raise CoreConflict("documentary_ranked_paragraph_not_enabled")
        try:
            for receipt in ranked_paragraphs:
                verify_ranked_paragraph(repository, result.evidence_pack, receipt)
        except (KeyError, TypeError, ValueError):
            raise CoreConflict("documentary_ranked_paragraph_conflict") from None
    from citeweave.source_corridors import MAX_PARENTS
    from citeweave.source_corridors import REVISION as CORRIDOR_REVISION
    from citeweave.source_corridors import verify as verify_corridor

    corridors = [d for d in result.evidence_pack.decisions if d.get("reason") == CORRIDOR_REVISION]
    if corridors:
        if (
            not settings().structural_source_corridor_completion
            or len(corridors) > MAX_PARENTS
            or len({d.get("parent_id") for d in corridors}) != len(corridors)
        ):
            raise CoreConflict("documentary_source_corridor_not_enabled")
        try:
            for receipt in corridors:
                verify_corridor(repository, result.evidence_pack, children, receipt)
        except (KeyError, TypeError, ValueError):
            raise CoreConflict("documentary_source_corridor_conflict") from None
    from citeweave.source_corridor_sentence import REVISION as SENTENCE_REVISION
    from citeweave.source_corridor_sentence import verify as verify_sentence
    from citeweave.source_corridor_sentence import verify_seeds

    try:
        verify_seeds(repository, result.evidence_pack, children)
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_seed_sentence_source") from None

    completions = [d for d in result.evidence_pack.decisions if d.get("reason") == SENTENCE_REVISION]
    if completions:
        if (
            not settings().structural_source_corridor_completion
            or not settings().structural_source_corridor_sentence_completion
            or len(completions) > MAX_PARENTS
            or len({d.get("parent_id") for d in completions}) != len(completions)
        ):
            raise CoreConflict("documentary_source_corridor_sentence_not_enabled")
        try:
            single = settings().structural_source_corridor_sentence_completion in (
                "single-passage",
                "seed-sentences",
            )
            if single and (len(corridors) != 1 or len(completions) != 1):
                raise ValueError("source_corridor_sentence_count")
            for receipt in completions:
                verify_sentence(repository, result.evidence_pack, receipt, single_passage=single)
        except (KeyError, TypeError, ValueError):
            raise CoreConflict("documentary_source_corridor_sentence_conflict") from None
    from citeweave.ranked_boundary import REVISION as BOUNDARY_PRIORITY
    from citeweave.ranked_boundary import verify as verify_boundary_priority

    priorities = [d for d in result.evidence_pack.decisions if d.get("reason") == BOUNDARY_PRIORITY]
    if priorities:
        if (
            len(priorities) != 1
            or not settings().structural_scoped_clause_completion
            or settings().structural_ordinary_seed_profile != "adjacent-ranked-v1"
        ):
            raise CoreConflict("documentary_ranked_boundary_not_enabled")
        try:
            verify_boundary_priority(repository, result.evidence_pack, children, priorities[0])
        except (KeyError, TypeError, ValueError):
            raise CoreConflict("documentary_ranked_boundary_source_conflict") from None
    try:
        if layout:
            verify_layout(decision.selected_query, repository, result.evidence_pack, layout, children)
    except (TypeError, KeyError, ValueError):
        raise CoreConflict("documentary_paired_record_layout_source_conflict") from None
    from citeweave.fallback_markdown_opening import markdown_opening_receipt, verify_markdown_opening
    from citeweave.fallback_paragraph import (
        BRANCH_REVISION,
        FRAGMENT_REVISION,
        MAX_CHILDREN,
        labelled_branch_completion,
        open_boundary_completion,
    )
    from citeweave.source_windows import first_closed_control_prefix, first_source_units, node_owned_members

    try:
        if opening := markdown_opening_receipt(result.evidence_pack):
            verify_markdown_opening(repository, result.evidence_pack, children, opening)
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_markdown_opening_proof_conflict") from None

    headers = [d for d in result.evidence_pack.decisions if d.get("reason") == "native_frontmatter_read_v1"]
    if headers:
        offered = repository.frontmatter_children()
        for receipt in headers:
            child = offered.get(receipt["anchor_child_id"])
            if child is None or str(child["parent"].id) != receipt["parent_id"]:
                raise CoreConflict("documentary_native_frontmatter_identity")
            ids = list(dict.fromkeys(child["parent"].content_ids))
            source = repository.atoms(set(ids[:16]))
            if first_source_units(ids, source) != receipt["original_member_ids"]:
                raise CoreConflict("documentary_native_frontmatter_identity")
    for receipt in result.evidence_pack.decisions:
        if receipt.get("reason") == BRANCH_REVISION:
            child = children.get(receipt.get("seed_child_id"))
            if child is None:
                raise CoreConflict("documentary_labelled_branch_anchor")
            adjacent = repository.neighbors([child], radius=MAX_CHILDREN)
            source = repository.atoms(
                {eid for part in (child, *adjacent.values()) for eid in part["span_ids"]}
            )
            spans = result.evidence_pack.spans
            end = opening["base_count"] if opening else len(spans)
            displayed = {span.evidence_id for span in spans[: end - 1]}
            if labelled_branch_completion(child, adjacent, source, displayed) != receipt.get("evidence_id"):
                raise CoreConflict("documentary_labelled_branch_proof_conflict")
        if receipt.get("reason") == FRAGMENT_REVISION:
            child = children.get(receipt.get("seed_child_id"))
            if child is None:
                raise CoreConflict("documentary_open_boundary_completion_anchor")
            adjacent = repository.neighbors([child], radius=MAX_CHILDREN)
            fragment_atoms = repository.atoms(
                {eid for part in (child, *adjacent.values()) for eid in part["span_ids"]}
            )
            if open_boundary_completion(child, adjacent, fragment_atoms) != receipt.get("evidence_ids"):
                raise CoreConflict("documentary_open_boundary_completion_proof_conflict")
        if (
            receipt.get("reason") == "bounded_native_primary_parent_v1"
            and receipt.get("retained")
            and receipt.get("physical_membership") == "FIRST_CLOSED_CONTROL_UNIT_WITH_SOURCE_INTRO"
        ):
            child = children.get(receipt.get("seed_child_id"))
            if child is None or str(child["parent"].id) != receipt.get("parent_id"):
                raise CoreConflict("documentary_native_control_identity")
            ids = node_owned_members(child["parent"])
            source = repository.atoms(set(ids))
            if first_closed_control_prefix(ids, source) != receipt.get("original_member_ids"):
                raise CoreConflict("documentary_native_control_identity")
    if any(
        s.seed_child_id not in children
        or str(children[s.seed_child_id]["row"].parent_node_id) != s.parent_id
        or str(children[s.seed_child_id]["row"].version_id) != s.version_id
        or s.evidence_id
        not in (
            children[s.seed_child_id]["parent"].content_ids + children[s.seed_child_id]["parent"].heading_ids
        )
        for s in result.evidence_pack.spans
    ):
        raise CoreConflict("documentary_pack_lineage_conflict")
    # max_input_bytes is a local assembly bound, not durable provider accounting.
    # Reconstruct identity without imposing a newly chosen product token limit.
    assembled = assemble(workspace, run_id, context, decision, material, max_input_bytes=2**63 - 1)
    if make_result(assembled, result.answer) != result:
        raise CoreConflict("documentary_result_conflict")
