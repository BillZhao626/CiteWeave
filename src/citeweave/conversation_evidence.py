"""Internal orchestration only: intent context and documentary authority stay typed.

There is no default generator, provider dispatch, prompt or production admission.
The explicit byte ceiling bounds local synthetic generation inputs only; complete
provider serialization/token accounting remains deferred and must gate real use.
"""

import json
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import UUID

from pydantic import SerializeAsAny

from citeweave.answering import REFUSAL, validate_citations
from citeweave.catalog import fingerprint
from citeweave.conversation_contract import (
    CoreConflict,
    DocumentaryResult,
    DocumentaryTrace,
    DurableDTO,
    HistoryRelation,
    RunView,
    Scope,
    SourceRef,
    StateEntry,
    StateSnapshot,
)
from citeweave.conversation_history import HistoryQuery, HistorySelection
from citeweave.conversation_interpretation import (
    InterpretationDraft,
    InterpretationInput,
    InterpretationResult,
    LexicalInterpretationResult,
    clarification_recovery_enabled,
    interpret,
)
from citeweave.independent_question import IndependentDocument, grounded_symbols, notice, plan_delivery
from citeweave.query_evidence import EvidencePack, StructuralSnapshot
from citeweave.schemas import Answer, Citation
from citeweave.source_metadata import prompt_source
from citeweave.source_parts import PART_IDENTITY_RECEIPT, PART_IDENTITY_REVISION, prompt_source_parts
from citeweave.trace import bounded_stage


class IntentHistory(DurableDTO):
    authority: Literal["contextual_intent_not_evidence"] = "contextual_intent_not_evidence"
    source: SourceRef
    original_question: str
    relations: tuple[HistoryRelation, ...]


class CurrentEvidence(DurableDTO):
    snapshot: StructuralSnapshot
    pack: EvidencePack
    citations: tuple[Citation, ...]


class GenerationContext(DurableDTO):
    run_id: UUID
    original_question: str
    retrieval_query: str
    interpretation: SerializeAsAny[InterpretationResult]
    history: tuple[IntentHistory, ...]
    working_state: tuple[StateEntry, ...]
    evidence: CurrentEvidence


class TurnGenerationContext(GenerationContext):
    """Ephemeral, recomputed from the validated transition at each assembly."""

    turn_changes: tuple[dict[str, str], ...]
    withdrawn_settings: tuple[str, ...] = ()
    first_named: str | None = None


class DocumentaryRetriever(Protocol):
    def retrieve(
        self,
        workspace: UUID,
        scope: Scope,
        query: str,
        *,
        lexical_hint: str | None = None,
        navigation=None,
        lookup=None,
    ) -> CurrentEvidence: ...


class AnswerGenerator(Protocol):
    def generate(self, context: GenerationContext) -> Answer: ...


def intent_context(context: InterpretationInput, decision: InterpretationResult):
    # Preserve whole selected source groups required by interpreted dependencies.
    # Correction-only sources are checked on commit, but not injected as intent.
    used = {f.source for f in decision.facts if f.source is not None}
    groups = [g for g in context.history.selected if any(s.ref in used for s in g.sources)]
    sources = {s.ref: s for g in groups for s in g.sources}
    history = tuple(
        IntentHistory(source=s.ref, original_question=s.request.question, relations=s.relations)
        for s in sources.values()
    )
    retired = set(decision.delta.deactivate) | {i for v in decision.delta.put for i in v.replaces}
    state_ids = {f.state_item_id for f in decision.facts if f.state_item_id is not None}
    state = tuple(
        e for e in context.history.state_projection if e.item.id in state_ids and e.item.id not in retired
    )
    return history, state


def validate_evidence(workspace: UUID, scope: Scope, material: CurrentEvidence):
    snapshot, pack, citations = material.snapshot, material.pack, material.citations
    from citeweave.evidence_selection import rule_extension_capacity_decision, whole_rules_capacity_decision
    from citeweave.fallback_markdown_opening import markdown_opening_receipt
    from citeweave.fallback_paragraph import BRANCH_REVISION, FRAGMENT_REVISION, MAX_ATOMS
    from citeweave.navigation_crossrefs import (
        dependency_base,
        dependency_envelope,
        uses_bibliography_series,
        uses_coordinated_reference,
        uses_linked_rule,
    )
    from citeweave.navigation_rule_conditions import (
        COMPANION_REVISION,
        condition_receipt,
        validate_condition_shape,
    )
    from citeweave.navigation_units import (
        CLOSED_GOVERNED_LIST_REVISION,
        COORDINATED_PAGE_BREAK_REVISION,
        EXPRESSION_REVISION,
        EXTERNAL_LIST_REVISION,
    )
    from citeweave.paired_record_layout import TOKEN_LIMIT, layout_receipt
    from citeweave.settings import settings
    from citeweave.source_option_aliases import option_alias_receipt

    frontmatter = [d for d in pack.decisions if d.get("reason") == "native_frontmatter_read_v1"]
    if frontmatter:
        spans = {s.evidence_id: s for s in pack.spans}
        if not settings().structural_native_source_identity or len(frontmatter) > 2:
            raise CoreConflict("documentary_native_frontmatter_not_enabled")
        anchors = []
        for receipt in frontmatter:
            ids = receipt.get("original_member_ids")
            anchor = receipt.get("anchor_child_id")
            if (
                set(receipt)
                != {"reason", "anchor_child_id", "parent_id", "original_member_ids", "role", "cap_increased"}
                or receipt.get("cap_increased") is not False
                or receipt.get("role") != "PHYSICAL_OPENING_SOURCE_UNITS_NOT_RANKED_OR_SEMANTIC_PROOF"
                or not isinstance(ids, list)
                or any(not isinstance(e, str) for e in ids)
                or not 0 < len(ids) <= 16
                or len(set(ids)) != len(ids)
                or anchor not in pack.seed_child_ids
                or anchor in anchors
                or any(e not in spans or spans[e].parent_id != receipt.get("parent_id") for e in ids)
            ):
                raise CoreConflict("documentary_native_frontmatter_identity")
            anchors.append(anchor)

    from citeweave.passage_blocks import serialized_limit as retained_serialization
    from citeweave.retained_passages import validation_limit

    try:
        final_token_limit = validation_limit(pack, settings())
        serialized_limit = retained_serialization(pack, settings())
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_passage_capacity_conflict") from None

    try:
        layout = layout_receipt(pack, snapshot)
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_paired_record_layout_invalid") from None
    if layout:
        if not settings().structural_paired_record_layout:
            raise CoreConflict("documentary_paired_record_layout_not_enabled")
        final_token_limit = TOKEN_LIMIT
    try:
        option_aliases = option_alias_receipt(pack, snapshot)
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_option_alias_invalid") from None
    if option_aliases and not settings().structural_source_option_aliases:
        raise CoreConflict("documentary_option_alias_not_enabled")
    try:
        opening = markdown_opening_receipt(pack)
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_markdown_opening_invalid") from None
    if opening and not settings().structural_fallback_markdown_page_opening:
        raise CoreConflict("documentary_markdown_opening_not_enabled")
    branches = [d for d in pack.decisions if d.get("reason") == BRANCH_REVISION]
    if branches:
        end = opening["base_count"] if opening else len(pack.spans)
        tail = pack.spans[end - 1] if end else None
        if (
            not settings().structural_fallback_labelled_branch_completion
            or tail is None
            or branches
            != [dict(reason=BRANCH_REVISION, seed_child_id=tail.seed_child_id, evidence_id=tail.evidence_id)]
            or tail.seed_child_id not in pack.seed_child_ids
            or tail.origin != "sibling"
            or tail.cross_page
            or pack.degraded
        ):
            raise CoreConflict("documentary_labelled_branch_identity")
    from citeweave.source_corridor_sentence import check_seed_pack

    try:
        check_seed_pack(pack, settings())
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_seed_sentence_binding") from None
    fragments = [d for d in pack.decisions if d.get("reason") == FRAGMENT_REVISION]
    if fragments:
        if not settings().structural_fallback_open_boundary_completion:
            raise CoreConflict("documentary_open_boundary_completion_not_enabled")
        covered = {s.evidence_id for s in pack.spans}
        anchors = []
        for fragment in fragments:
            ids, anchor = fragment.get("evidence_ids"), fragment.get("seed_child_id")
            if (
                set(fragment) != {"reason", "seed_child_id", "evidence_ids"}
                or anchor not in pack.seed_child_ids
                or anchor in anchors
                or not isinstance(ids, list)
                or not 1 < len(ids) <= MAX_ATOMS
                or any(not isinstance(e, str) or e not in covered for e in ids)
                or len(set(ids)) != len(ids)
            ):
                raise CoreConflict("documentary_open_boundary_completion_identity")
            anchors.append(anchor)
    expressions = [d for d in pack.decisions if d.get("reason") == EXPRESSION_REVISION]
    if expressions and (not settings().structural_navigation_source_expressions or len(expressions) != 1):
        raise CoreConflict("documentary_source_expressions_not_enabled")
    page_breaks = [d for d in pack.decisions if d.get("reason") == COORDINATED_PAGE_BREAK_REVISION]
    if page_breaks and (
        not settings().structural_navigation_coordinated_page_breaks
        or page_breaks != [dict(reason=COORDINATED_PAGE_BREAK_REVISION)]
    ):
        raise CoreConflict("documentary_coordinated_page_breaks_not_enabled")
    closed_lists = [d for d in pack.decisions if d.get("reason") == CLOSED_GOVERNED_LIST_REVISION]
    if closed_lists and (
        not settings().structural_navigation_closed_governed_lists
        or closed_lists != [dict(reason=CLOSED_GOVERNED_LIST_REVISION)]
    ):
        raise CoreConflict("documentary_closed_governed_lists_not_enabled")
    external_lists = [d for d in pack.decisions if d.get("reason") == EXTERNAL_LIST_REVISION]
    if external_lists and (
        not settings().structural_navigation_external_lists_only
        or not settings().structural_navigation_linked_rule
        or not expressions
        or not closed_lists
        or external_lists != [dict(reason=EXTERNAL_LIST_REVISION)]
    ):
        raise CoreConflict("documentary_external_lists_not_enabled")
    capacity = [d for d in pack.decisions if d.get("reason") == "navigation_pack_capacity_v1"]
    try:
        adjacent = condition_receipt(pack)
        if adjacent:
            validate_condition_shape(pack, adjacent)
    except (KeyError, StopIteration, TypeError, ValueError):
        raise CoreConflict("documentary_adjacent_condition_invalid") from None
    if adjacent:
        enabled = (
            settings().structural_navigation_adjacent_companion
            if adjacent["reason"] == COMPANION_REVISION
            else settings().structural_navigation_adjacent_condition
        )
        if not enabled or not expressions or capacity != [whole_rules_capacity_decision()]:
            raise CoreConflict("documentary_adjacent_condition_not_enabled")
    try:
        base_material = dependency_base(material)
        series = uses_bibliography_series(pack)
        linked_rule = uses_linked_rule(pack)
        coordinated = uses_coordinated_reference(pack)
    except (KeyError, TypeError, ValueError):
        raise CoreConflict("documentary_source_dependency_invalid") from None
    if series and not (
        settings().structural_navigation_source_dependencies
        and settings().structural_navigation_bibliography_series
    ):
        raise CoreConflict("documentary_bibliography_series_not_enabled")
    if linked_rule and not (settings().structural_navigation_linked_rule and expressions and closed_lists):
        raise CoreConflict("documentary_linked_rule_not_enabled")
    if coordinated and not (settings().structural_navigation_coordinated_reference and expressions):
        raise CoreConflict("documentary_coordinated_reference_not_enabled")
    if base_material is not None:
        if not getattr(settings(), "structural_navigation_source_dependencies", False):
            raise CoreConflict("documentary_source_dependency_not_enabled")
        validate_evidence(workspace, scope, base_material)
        declaration = dependency_envelope()
        final_token_limit, serialized_limit = (
            declaration["final_token_proxy_limit"],
            declaration["serialized_character_limit"],
        )
        capacity = []  # The original capacity declaration was checked on its exact base above.
    if capacity:
        profile = settings().structural_navigation_capacity
        declaration = (
            rule_extension_capacity_decision()
            if profile == "rule-extension-v1"
            else whole_rules_capacity_decision()
        )
        unique = [d for d in pack.decisions if d.get("reason") == "explicit_unique_anchor_limit_v1"]
        expected_unique = {k: v for k, v in declaration.items() if k not in {"profile", "parent_expansion"}}
        expected_unique["reason"] = "explicit_unique_anchor_limit_v1"
        anchors = [d for d in pack.decisions if d.get("reason") == "navigation_unique_anchor_selection_v1"]
        if (
            profile not in {"whole-rules-v1", "rule-extension-v1"}
            or capacity != [declaration]
            or unique != [expected_unique]
            or len(anchors) != 1
            or anchors[0].get("actual_anchor_limit") != declaration["anchor_limit"]
            or anchors[0].get("derived_unit_limit") != declaration["derived_unit_limit"]
            or anchors[0].get("actual_anchor_ids") != pack.seed_child_ids
            or len(set(pack.seed_child_ids)) != len(pack.seed_child_ids)
            or len(pack.seed_child_ids) > declaration["anchor_limit"]
            or pack.added_chars != 0
            or pack.seed_spans != len(pack.spans)
            or not 0 <= pack.seed_spans <= declaration["seed_atom_limit"]
            or not 0 <= pack.seed_chars <= declaration["seed_character_limit"]
            or not 0 <= pack.seed_tokens <= declaration["seed_token_proxy_limit"]
        ):
            raise CoreConflict("documentary_capacity_profile_invalid")
        final_token_limit = declaration["final_token_proxy_limit"]
        serialized_limit = declaration["serialized_character_limit"]
    bindings = {b.version_id: b for b in snapshot.bindings}
    if (
        snapshot.workspace_id != str(workspace)
        or snapshot.kb_id != str(scope.kb_id)
        or set(bindings) != {str(v) for v in scope.version_ids}
        or len(bindings) != len(snapshot.bindings)
        or not set(snapshot.requested_documents) <= {b.document_id for b in bindings.values()}
    ):
        raise CoreConflict("documentary_scope_conflict")
    if (
        len(pack.spans) != len(citations)
        or len({s.evidence_id for s in pack.spans}) != len(pack.spans)
        or len(pack.spans)
        > (dependency_envelope()["combined_atom_limit"] if base_material is not None else 96)
        or pack.serialized_chars != len(pack.prompt_json)
        or len(pack.prompt_json) > serialized_limit
        or not 0 <= pack.serialized_tokens <= final_token_limit
        or pack.evidence_mode != snapshot.evidence_mode
    ):
        raise CoreConflict("documentary_pack_invalid")
    versions = list(dict.fromkeys(s.version_id for s in pack.spans))
    labels = {v: f"S{i}" for i, v in enumerate(versions, 1)}
    for i, (span, citation) in enumerate(zip(pack.spans, citations, strict=True), 1):
        binding = bindings.get(span.version_id)
        source = citation.span
        if (
            not binding
            or span.document_id != binding.document_id
            or span.label != f"E{i}"
            or citation.label != span.label
            or str(citation.evidence_id) != span.evidence_id
            or citation.evidence_id != source.id
            or str(citation.document_version_id) != span.version_id
            or source.scope.revision_id != citation.document_version_id
            or source.scope.workspace_id != workspace
            or source.scope.kb_id != scope.kb_id
            or source.source_sha256 != binding.source_sha256
            or citation.filename != binding.filename
            or citation.content_url != f"/v1/document-versions/{span.version_id}/content"
        ):
            raise CoreConflict("documentary_citation_identity_conflict")
    # Verify the exact evidence text/labels seen by generation; a typed pack alone
    # does not establish correspondence between prompt_json and immutable spans.
    expected = dict(
        sources=[prompt_source(bindings[v], labels[v]) for v in versions],
        source_gaps=pack.source_coverage.missing,
        evidence=[
            dict(label=c.label, source=labels[str(c.document_version_id)], text=c.span.quote)
            for c in citations
        ],
    )
    part_receipts = [d for d in pack.decisions if d.get("reason") == PART_IDENTITY_REVISION]
    if part_receipts:
        if part_receipts != [PART_IDENTITY_RECEIPT] or not settings().structural_native_source_identity:
            raise CoreConflict("documentary_part_identity_receipt")
        expected.update(
            prompt_source_parts(
                (c.label, labels[str(c.document_version_id)], c.span.block_id, c.span.normalizer_revision)
                for c in citations
            )
        )
    if json.loads(pack.prompt_json) != expected:
        raise CoreConflict("documentary_pack_content_conflict")
    if capacity and declaration["profile"] == "rule-extension-v1":
        _validate_rule_extension_base(pack, citations, bindings)
    selected = list(dict.fromkeys(s.document_id for s in pack.spans))
    coverage = pack.source_coverage
    if (
        coverage.selected != selected
        or not set(coverage.requested + coverage.eligible) <= {b.document_id for b in bindings.values()}
        or coverage.missing != [d for d in coverage.requested if d not in selected]
        or coverage.coverage_unmet
        != (bool(coverage.missing) or pack.evidence_mode == "compare" and len(selected) < 2)
    ):
        raise CoreConflict("documentary_coverage_conflict")


def _validate_rule_extension_base(pack, citations, bindings):
    """Check the selector receipt against the actual immutable displayed spans.

    This validates internal membership and identity, not semantic relevance or a
    separately executed historical answer. Existing durable source checks apply.
    """
    from citeweave.evidence import digest

    receipts = [d for d in pack.decisions if d.get("reason") == "navigation_rule_extension_base_v1"]
    selected_units = [d for d in pack.decisions if "selected_unit_ids" in d and "units" in d]
    expected_keys = {
        "reason",
        "authority",
        "base_profile",
        "base_prompt_sha256",
        "base_evidence_ids",
        "base_unit_ids",
        "base_anchor_ids",
    }
    if len(receipts) != 1 or len(selected_units) != 1 or set(receipts[0]) != expected_keys:
        raise CoreConflict("documentary_rule_extension_base_invalid")
    base, selected = receipts[0], selected_units[0]
    offered = selected.get("selected_unit_ids")
    material_units = selected.get("units")
    if (
        not isinstance(offered, list)
        or any(not isinstance(i, str) for i in offered)
        or len(set(offered)) != len(offered)
        or len(offered) > 14
        or not isinstance(material_units, list)
        or len(material_units) != len(offered)
        or any(
            not isinstance(u, dict)
            or not isinstance(u.get("unit_id"), str)
            or not isinstance(u.get("anchor_child_id"), str)
            or not isinstance(u.get("evidence_ids"), list)
            or any(not isinstance(i, str) for i in u["evidence_ids"])
            for u in material_units
        )
        or [u["unit_id"] for u in material_units] != offered
    ):
        raise CoreConflict("documentary_rule_extension_base_invalid")
    ids, units, anchors = (base[k] for k in ("base_evidence_ids", "base_unit_ids", "base_anchor_ids"))
    if (
        base["authority"] != "application_selector_receipt_not_source_authority"
        or base["base_profile"] != "whole-rules-v1"
        or any(
            not isinstance(v, list) or any(not isinstance(i, str) for i in v) or len(set(v)) != len(v)
            for v in (ids, units, anchors)
        )
        or len(ids) > 64
        or len(units) > 12
        or len(anchors) > 8
        or not set(ids) <= {s.evidence_id for s in pack.spans}
        or [s.evidence_id for s in pack.spans if s.evidence_id in ids] != ids
        or not set(units) <= set(selected["selected_unit_ids"])
        or not set(anchors) <= set(pack.seed_child_ids)
    ):
        raise CoreConflict("documentary_rule_extension_base_invalid")
    by_unit = {u["unit_id"]: u for u in selected["units"]}
    if (
        not set(units) <= set(by_unit)
        or list(dict.fromkeys(by_unit[u]["anchor_child_id"] for u in units)) != anchors
        or not set(ids) <= {eid for u in units for eid in by_unit[u]["evidence_ids"]}
    ):
        raise CoreConflict("documentary_rule_extension_base_invalid")
    by_id = {str(c.evidence_id): c for c in citations}
    versions = list(dict.fromkeys(str(by_id[eid].document_version_id) for eid in ids))
    labels = {v: f"S{i}" for i, v in enumerate(versions, 1)}
    selected_docs = {bindings[v].document_id for v in versions}
    base_prompt = dict(
        sources=[prompt_source(bindings[v], labels[v]) for v in versions],
        source_gaps=[d for d in pack.source_coverage.requested if d not in selected_docs],
        evidence=[
            dict(
                label=f"E{i}", source=labels[str(by_id[eid].document_version_id)], text=by_id[eid].span.quote
            )
            for i, eid in enumerate(ids, 1)
        ],
    )
    if any(d.get("reason") == PART_IDENTITY_REVISION for d in pack.decisions):
        base_prompt.update(
            prompt_source_parts(
                (
                    f"E{i}",
                    labels[str(by_id[eid].document_version_id)],
                    by_id[eid].span.block_id,
                    by_id[eid].span.normalizer_revision,
                )
                for i, eid in enumerate(ids, 1)
            )
        )
    encoded = json.dumps(base_prompt, ensure_ascii=False, separators=(",", ":"))
    if digest(encoded) != base["base_prompt_sha256"] or len(encoded) > 6400:
        raise CoreConflict("documentary_rule_extension_base_invalid")


def assemble(workspace, run_id, context, decision, evidence, *, max_input_bytes):
    from citeweave.retrieval_planning import actual_retrieval_query

    if decision.mode == "CLARIFY" or not decision.selected_query:
        raise CoreConflict("documentary_query_required")
    validate_evidence(workspace, context.request.scope, evidence)
    history, state = intent_context(context, decision)
    from citeweave.retrieval_planning import lookup_search
    from citeweave.settings import settings

    expected_lookup = (
        settings().turn_lookup_evidence == "document"
        and not context.required
        and lookup_search(decision) is not None
    )
    if expected_lookup != any(d.get("reason") == "bound_lookup_search_v1" for d in evidence.pack.decisions):
        raise CoreConflict("lookup_search_not_enabled_or_missing")

    changes = ()
    withdrawn = ()
    first_named = None
    if (
        not isinstance(decision, IndependentDocument)
        and settings().turn_memory in {"effects-v4", "lifecycle-v4"}
        and settings().interpretation_state_use_profile == "exclusive-return-v2"
    ):
        from citeweave.turn_memory import changes_for

        changes = changes_for(context, decision)
        if settings().turn_memory == "lifecycle-v4":
            from citeweave.turn_memory import delivery_withdrawals

            withdrawn = tuple(x.key for x in delivery_withdrawals(context, decision))
            if settings().turn_first_mention and not changes and not withdrawn:
                from citeweave.first_mention import first_mention

                first_named = first_mention(context, decision)
    args = dict(
        run_id=run_id,
        original_question=context.request.question,
        retrieval_query=actual_retrieval_query(decision, evidence.pack, snapshot=evidence.snapshot),
        interpretation=decision,
        history=history,
        working_state=state,
        evidence=evidence,
    )
    assembled = (
        TurnGenerationContext(
            **args, turn_changes=changes, withdrawn_settings=withdrawn, first_named=first_named
        )
        if changes or withdrawn or first_named
        else GenerationContext(**args)
    )
    from citeweave.generation_context import generation_user_content, record_context_budget

    # Citation geometry and audit lineage are validated above and retained durably;
    # they are not provider input. The runtime separately checks the FULL request,
    # including system instructions, framing and pinned tokenizer, before dispatch.
    user_bytes = len(generation_user_content(assembled).encode("utf-8"))
    record_context_budget(
        stage="assembly",
        internal_dto_bytes=len(assembled.model_dump_json().encode("utf-8")),
        generation_user_bytes=user_bytes,
        evidence_bytes=len(evidence.pack.prompt_json.encode("utf-8")),
        limit_bytes=max_input_bytes,
        accepted=0 < max_input_bytes >= user_bytes,
    )
    if max_input_bytes <= 0 or user_bytes > max_input_bytes:
        raise CoreConflict("conversation_context_overflow")
    return assembled


def make_result(context: GenerationContext, answer: Answer) -> DocumentaryResult:
    answer = Answer.model_validate(answer.model_dump(mode="json"))
    if answer.run_id != context.run_id or not 0 < len(answer.text) <= 8192:
        raise CoreConflict("documentary_answer_identity_conflict")
    citations = validate_citations(answer.text, context.evidence.citations)
    if answer.citations != citations:
        raise CoreConflict("documentary_answer_citation_conflict")
    decision = context.interpretation
    return DocumentaryResult(
        kind="documentary_answer" if citations else "evidence_insufficient",
        pending_clarification=notice(decision, citations),
        text=answer.text,
        answer=answer,
        snapshot=context.evidence.snapshot,
        evidence_pack=context.evidence.pack,
        trace=DocumentaryTrace(
            original_question=context.original_question,
            proposed_rewrite=decision.proposed_rewrite,
            selected_query=context.retrieval_query,
            interpretation_mode=decision.mode,
            interpretation_identity=fingerprint(decision.model_dump(mode="json")),
            history_sources=tuple(h.source for h in context.history),
            state_item_ids=tuple(e.item.id for e in context.working_state),
            scope=decision.scope,
            evidence_identity=fingerprint(context.evidence.pack.model_dump(mode="json")),
        ),
    )


def produce(
    workspace: UUID,
    run_id: UUID,
    context: InterpretationInput,
    *,
    draft: InterpretationDraft | None = None,
    retriever: DocumentaryRetriever,
    generator: AnswerGenerator,
    max_input_bytes: int,
    clarification_profile="strict-v1",
):
    """Pure orchestration seam. Supplied DTO fixtures do not prove PG authority."""
    from citeweave.operational_trace import operational_stage
    from citeweave.settings import settings
    from citeweave.turn_memory import delivery_withdrawals, restore_boundary

    recover_clarification = clarification_recovery_enabled(clarification_profile)
    with operational_stage("interpretation"):
        decision = interpret(
            context, draft=draft, check_replacement_binding=settings().turn_replacement_binding
        )

    if decision.mode == "CLARIFY" or (
        settings().turn_independent_question and restore_boundary(context, decision)
    ):
        decision = plan_delivery(context, draft, decision, delivery_withdrawals(context, decision))
    if decision.mode == "CLARIFY":
        # No documentary generation request exists in this branch. Preserve the
        # complete internal decision for audit; bound the actual control result
        # rather than advisory navigation metadata under the explicit candidate.
        measured = (
            decision.control_result
            if recover_clarification or clarification_profile == "control-payload-v1"
            else decision
        )
        if measured is None:
            raise CoreConflict("clarification_result_missing")
        if max_input_bytes <= 0 or len(measured.model_dump_json().encode("utf-8")) > max_input_bytes:
            raise CoreConflict("conversation_context_overflow")
        return decision.control_result, decision
    with operational_stage("retrieval"):
        query = decision.selected_query
        if query is None:
            raise CoreConflict("documentary_query_required")
        from citeweave.conversation_interpretation import NavigationInterpretationResult

        if isinstance(decision, NavigationInterpretationResult):
            from citeweave.retrieval_planning import lookup_search

            lookup = (
                lookup_search(decision)
                if settings().turn_lookup_evidence == "document" and not context.required
                else None
            )
            evidence = retriever.retrieve(
                workspace,
                context.request.scope,
                query,
                lexical_hint=decision.lexical_hint,
                navigation=decision.navigation,
                **({"lookup": lookup} if lookup else {}),
            )
        elif isinstance(decision, LexicalInterpretationResult):
            evidence = retriever.retrieve(
                workspace, context.request.scope, query, lexical_hint=decision.lexical_hint
            )
        else:
            evidence = retriever.retrieve(workspace, context.request.scope, query)
    with operational_stage("validation"):
        # Detach mutable adapter objects before exposing a copy to generation.
        evidence = CurrentEvidence.model_validate(evidence.model_dump(mode="json"))
        assembled = assemble(workspace, run_id, context, decision, evidence, max_input_bytes=max_input_bytes)
    if evidence.citations and grounded_symbols(decision, evidence.citations):
        with operational_stage("generation"):
            answer = generator.generate(assembled.model_copy(deep=True))
    else:
        answer = Answer(
            run_id=run_id, text=REFUSAL, citations=[], prompt_version="not_invoked", estimated_yuan=0
        )
    with operational_stage("validation"):
        return make_result(assembled, answer), decision


def execute(
    workspace, run: RunView, query: HistoryQuery, *, draft, retriever, generator, max_input_bytes, permit=None
):
    """Admitted Run -> existing history/interpretation -> Evidence -> atomic accept.

    Failure propagates without publication or implicit retries. Existing explicit
    finish/reconciliation owns terminal failure handling and slot fencing.
    """
    from citeweave import conversations as core
    from citeweave.conversation_history_pg import read_history

    request, previous = core.execution_input(workspace, run)
    if query.scope != request.scope or query.expected_head != request.expected_head:
        raise CoreConflict("documentary_history_query_conflict")
    history: HistorySelection = read_history(workspace, run.conversation_id, query, permit=permit)
    context = InterpretationInput(
        conversation_id=run.conversation_id,
        turn_id=run.turn_id,
        request=request,
        previous=previous,
        history=history,
    )
    with bounded_stage((run.deadline - datetime.now(timezone.utc)).total_seconds()):
        result, decision = produce(
            workspace,
            run.id,
            context,
            draft=draft,
            retriever=retriever,
            generator=generator,
            max_input_bytes=max_input_bytes,
        )
    return core.accept(
        workspace,
        run.conversation_id,
        run.turn_id,
        run.id,
        run.owner,
        run.fence,
        result,
        StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=run.expected_head),
        delta=decision.delta,
        interpretation=(context, draft),
    )
