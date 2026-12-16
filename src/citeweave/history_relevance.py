"""Product-only candidate inspection followed by explicit, validated relevance.

Legacy experiments and selected-history guards remain unchanged. Candidates
are contextual intent only; no answer, EvidencePack or PDF geometry is exposed.
"""

import json
import logging
import os
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, ValidationError, model_validator

from citeweave.catalog import fingerprint
from citeweave.conversation_contract import (
    CoreConflict,
    DurableDTO,
    HistoryRelation,
    ResolvedSignals,
    Scope,
    SourceRef,
    StateEntry,
    StateValue,
)
from citeweave.conversation_history import (
    MAX_BYTES,
    MAX_ROWS,
    MAX_TRIPS,
    C,
    HistoryQuery,
    HistorySelection,
    K,
    Rejection,
    select_history,
)
from citeweave.conversation_interpretation import (
    InterpretationInput,
    LexicalInterpretationDraft,
    NavigationInterpretationDraft,
    clarification_recovery_enabled,
    interpret,
    selected_sources,
)
from citeweave.interpretation_format import (
    CurrentOrigin,
    FormatCorrection,
    FormatDraft,
    FormatFact,
    HistoryOrigin,
    Mention,
    StateOrigin,
    decode_format,
)
from citeweave.interpretation_response import record_interpretation_failure
from citeweave.navigation_contract import NavigationRoute, NavigationSelection
from citeweave.settings import ROOT, settings


class CandidateSource(DurableDTO):
    source: SourceRef
    original_question: str
    scope: Scope
    signals: ResolvedSignals
    relations: tuple[HistoryRelation, ...]


class CandidateGroup(DurableDTO):
    identity: tuple[UUID, ...]
    sources: tuple[CandidateSource, ...]
    superseded: tuple[SourceRef, ...]
    partially_superseded: tuple[SourceRef, ...]


class CandidateInput(DurableDTO):
    authority: Literal["contextual_intent_candidates_not_selected_not_evidence"] = (
        "contextual_intent_candidates_not_selected_not_evidence"
    )
    groups: tuple[CandidateGroup, ...] = Field(max_length=C)
    working_state: tuple[StateEntry, ...]


class RelevanceDraft(FormatDraft):
    # Required even for []: omission cannot masquerade as an explicit decision.
    relevant_sources: tuple[SourceRef, ...]


class RelevanceTurnDraft(RelevanceDraft):
    turn_task: FormatFact


class RelevanceLexicalDraft(RelevanceTurnDraft):
    lexical_hint: str = Field(max_length=120, pattern=r"^[\x20-\x7e]*$")


class RelevanceNavigationDraft(RelevanceLexicalDraft):
    navigation_queries: tuple[NavigationRoute, ...] = Field(max_length=3)


class RelevanceRouteOnlyDraft(RelevanceTurnDraft):
    # v10 emits only the vocabulary actually used by published-node retrieval.
    # There is no redundant lexical_hint field to truncate or silently ignore.
    navigation_queries: tuple[NavigationRoute, ...] = Field(max_length=3)


class NavigationFallbackReceipt(DurableDTO):
    """An application decision beside a rejected advisory, not a repaired wire."""

    provider_wire_status: Literal["REJECTED_NAVIGATION_ADVISORY_COUNT"] = "REJECTED_NAVIGATION_ADVISORY_COUNT"
    original_raw_sha256: str
    original_validation_errors: tuple[dict, ...]
    rejected_navigation_queries: tuple[NavigationRoute, ...]
    application_fallback: Literal[
        "independent-original-question-same-scope-v1", "offered-source-balanced-routes-v1"
    ] = "independent-original-question-same-scope-v1"
    application_wire: RelevanceRouteOnlyDraft


def independent_navigation_fallback(raw, original_raw, error, *, navigation):
    """Discard an unusable advisory only; all intent and source guards still run."""
    errors = error.errors(include_input=False, include_context=False, include_url=False)
    if (
        not settings().interpretation_route_fallback
        or settings().interpretation_contract != "relevance-v10"
        or len(errors) != 1
        or errors[0]["type"] != "too_long"
        or errors[0]["loc"] != ("navigation_queries",)
        or len(raw.encode("utf-8")) > MAX_BYTES
        or len(original_raw.encode("utf-8")) > MAX_BYTES
        or navigation is None
    ):
        raise CoreConflict("interpretation_format_schema") from error

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise CoreConflict("interpretation_format_schema")
            result[key] = value
        return result

    try:
        json.loads(original_raw, object_pairs_hook=unique_object)
        value = json.loads(raw, object_pairs_hook=unique_object)
        # Pydantic may report too_long without examining later elements. Validate
        # EVERY proposed route, including aliases, duplicates and the tail.
        routes = tuple(NavigationRoute.model_validate(r) for r in value["navigation_queries"])
        available = {n.alias for n in navigation.nodes}
        if (
            len(routes) <= 3
            or any(r.alias not in available for r in routes)
            or len({(r.alias, r.query) for r in routes}) != len(routes)
        ):
            raise ValueError("invalid_unavailable_navigation_advisory")
        wire = RelevanceRouteOnlyDraft.model_validate(dict(value, navigation_queries=[]))
    except (ValueError, KeyError, TypeError) as exc:
        raise CoreConflict("interpretation_format_schema") from exc
    # This first candidate handles a current independent question only. It never
    # suppresses ambiguity, source use, correction, return or state writes.
    if (
        wire.topic_relation != "shift"
        or wire.dependency != "none"
        or wire.relevant_sources
        or wire.references
        or wire.ambiguities
        or wire.put
        or wire.corrections
        or any(f.origin.type != "current" for f in wire.facts)
    ):
        raise CoreConflict("interpretation_format_schema") from error
    profile = "independent-original-question-same-scope-v1"
    if settings().interpretation_source_balanced_routes:
        by_alias = {node.alias: node.source_index for node in navigation.nodes}
        # Select only verbatim, fully validated proposals. Keep the first route
        # for every proposed source, then different locators in proposal order.
        per_source = {}
        per_locator = {}
        for route in routes:
            per_source.setdefault(by_alias[route.alias], route)
            per_locator.setdefault(route.alias, route)
        if len(per_source) <= 3:
            chosen = list(per_source.values())
            for route in per_locator.values():
                if route not in chosen and len(chosen) < 3:
                    chosen.append(route)
            wire = RelevanceRouteOnlyDraft.model_validate(
                dict(value, navigation_queries=[r.model_dump() for r in chosen])
            )
            profile = "offered-source-balanced-routes-v1"
    return wire, NavigationFallbackReceipt(
        application_fallback=profile,
        original_raw_sha256=sha256(original_raw.encode("utf-8")).hexdigest(),
        original_validation_errors=tuple(errors),
        rejected_navigation_queries=routes,
        application_wire=wire,
    )


class ModeCurrentFact(FormatFact):
    origin: CurrentOrigin


class ModeInheritedFact(FormatFact):
    origin: Annotated[HistoryOrigin | StateOrigin, Field(discriminator="type")]


class ModeBinding(DurableDTO):
    fact: ModeInheritedFact
    # An absent mention means a direct contextual fact, not a resolved reference.
    mention: Mention | None = None


class IndependentRequest(DurableDTO):
    mode: Literal["independent"]
    # Query inheritance and conversation-state transition are distinct. A
    # current-only correction may continue the context without borrowing facts.
    relation: Literal["shift", "continue"]
    current_facts: tuple[ModeCurrentFact, ...] = ()
    put: tuple[StateValue, ...] = ()
    corrections: tuple[FormatCorrection, ...] = ()
    navigation_queries: tuple[NavigationRoute, ...] = Field(default=(), max_length=3)


class ContextualRequest(DurableDTO):
    mode: Literal["contextual"]
    relation: Literal["continue", "return"]
    bindings: tuple[ModeBinding, ...] = Field(min_length=1)
    current_facts: tuple[ModeCurrentFact, ...] = ()
    put: tuple[StateValue, ...] = ()
    corrections: tuple[FormatCorrection, ...] = ()
    navigation_queries: tuple[NavigationRoute, ...] = Field(default=(), max_length=3)


class IntentAmbiguity(DurableDTO):
    reason: Literal["unresolved_intent"]


class MissingReferenceAmbiguity(DurableDTO):
    reason: Literal["unresolved_reference"]
    mention: Mention


class CompetingReferenceAmbiguity(DurableDTO):
    reason: Literal["multiple_candidates"]
    mention: Mention
    candidates: tuple[ModeCurrentFact | ModeInheritedFact, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def distinct_candidates(self):
        if len(set(self.candidates)) < 2:
            raise ValueError("distinct_reference_candidates_required")
        return self


class PendingAmbiguity(DurableDTO):
    reason: Literal["pending_ambiguity"]


class ClarifyRequest(DurableDTO):
    mode: Literal["clarify"]
    ambiguities: tuple[
        Annotated[
            IntentAmbiguity | MissingReferenceAmbiguity | CompetingReferenceAmbiguity | PendingAmbiguity,
            Field(discriminator="reason"),
        ],
        ...,
    ] = Field(min_length=1)


class RelevanceModeDraft(DurableDTO):
    turn_task: ModeCurrentFact
    request: Annotated[IndependentRequest | ContextualRequest | ClarifyRequest, Field(discriminator="mode")]

    def legacy_draft(self, candidates):
        """Versioned representation conversion, never repair a legacy raw reply."""
        request = self.request
        facts, references, ambiguities, corrections, put, navigation = [], [], [], [], [], []
        if isinstance(request, IndependentRequest):
            relation, dependency = request.relation, "none"
            facts = list(request.current_facts)
            put, corrections, navigation = request.put, request.corrections, request.navigation_queries
        elif isinstance(request, ContextualRequest):
            relation, dependency = request.relation, "required"
            facts = list(request.current_facts)
            for binding in request.bindings:
                if binding.mention is None:
                    facts.append(binding.fact)
                else:
                    references.append(dict(mention=binding.mention, candidates=(binding.fact,)))
            put, corrections, navigation = request.put, request.corrections, request.navigation_queries
        else:
            relation, dependency = "continue", "unresolved"
            active_pending = any(
                e.active and e.item.kind == "ambiguity" for e in candidates.history.state_projection
            )
            for ambiguity in request.ambiguities:
                if isinstance(ambiguity, PendingAmbiguity) and not active_pending:
                    raise CoreConflict("interpretation_pending_ambiguity_unavailable")
                ambiguities.append(ambiguity.model_dump(mode="json"))
        origins = {
            f.origin.source
            for f in (*facts, *(f for reference in references for f in reference["candidates"]))
            if f.origin.type != "current"
        }
        if isinstance(request, ClarifyRequest):
            origins.update(
                f.origin.source
                for ambiguity in request.ambiguities
                for f in getattr(ambiguity, "candidates", ())
                if f.origin.type != "current"
            )
        items = {e.item.id: e for e in candidates.history.state_projection}
        origins.update(items[c.item_id].introduced_by for c in corrections if c.item_id in items)
        return RelevanceRouteOnlyDraft.model_validate(
            dict(
                turn_task=self.turn_task,
                topic_relation=relation,
                dependency=dependency,
                relevant_sources=sorted(origins, key=lambda r: (r.acceptance_id, r.turn_id)),
                facts=facts,
                references=references,
                ambiguities=ambiguities,
                put=put,
                corrections=corrections,
                navigation_queries=navigation,
            )
        )


def response_type():
    contract = settings().interpretation_contract
    if contract == "relevance-mode-v1":
        return RelevanceModeDraft
    if contract in {"relevance-v10", "relevance-v11", "relevance-v12"}:
        return RelevanceRouteOnlyDraft
    if contract in {"relevance-v8", "relevance-v9"}:
        return RelevanceNavigationDraft
    if contract == "relevance-v7":
        return RelevanceLexicalDraft
    return (
        RelevanceTurnDraft
        if contract in {"relevance-v3", "relevance-v4", "relevance-v5", "relevance-v6"}
        else RelevanceDraft
    )


class CandidateHistory(DurableDTO):
    query: HistoryQuery
    history: HistorySelection

    def validate_for(self, context: InterpretationInput) -> CandidateInput:
        h = self.history
        if (
            context.history != h
            or self.query.scope != context.request.scope
            or self.query.expected_head != h.head
        ):
            raise CoreConflict("interpretation_candidate_input_conflict")
        if h.selected or len(h.candidates) > C:
            raise CoreConflict("interpretation_candidate_bound")
        if h.payload_bytes > MAX_BYTES or h.materialized_rows > MAX_ROWS or h.round_trips > MAX_TRIPS:
            raise CoreConflict("interpretation_candidate_bound")
        if any(len(g.sources) > self.query.group_member_cap for g in h.candidates):
            raise CoreConflict("interpretation_candidate_bound")
        # The existing guard checks failure/incompleteness, head, conversation,
        # scope, full correction closure and active-state projection before send.
        visible = context.model_copy(update={"history": h.model_copy(update={"selected": h.candidates})})
        sources = selected_sources(visible)
        if len({g.identity for g in h.candidates}) != len(h.candidates):
            raise CoreConflict("interpretation_candidate_identity_conflict")
        refs = {s.ref for s in sources}
        required = set(self.query.explicit + self.query.mandatory) | {
            e.introduced_by for e in h.state_projection
        }
        if not required <= refs:
            raise CoreConflict("interpretation_candidate_source_unavailable")
        for g in h.candidates:
            if g.identity != tuple(sorted(s.acceptance.id for s in g.sources)):
                raise CoreConflict("interpretation_candidate_identity_conflict")
        # Group boundaries and correction/mandatory metadata are derived from
        # source relations and active state, never trusted as caller assertions.
        # Recompute locally over the bounded visible set without another search.
        canonical = select_history(
            tuple(s for g in h.candidates for s in g.sources),
            self.query,
            h.state_projection,
            candidate_mode=True,
        )
        if canonical.failure or canonical.candidates != h.candidates:
            raise CoreConflict("interpretation_candidate_group_conflict")
        payload = CandidateInput(
            groups=tuple(
                CandidateGroup(
                    identity=g.identity,
                    sources=tuple(
                        CandidateSource(
                            source=s.ref,
                            original_question=s.request.question,
                            scope=s.request.scope,
                            signals=s.signals,
                            relations=s.relations,
                        )
                        for s in g.sources
                    ),
                    superseded=g.superseded,
                    partially_superseded=g.partially_superseded,
                )
                for g in h.candidates
            ),
            working_state=h.state_projection,
        )
        if len(payload.model_dump_json().encode("utf-8")) > MAX_BYTES:
            raise CoreConflict("interpretation_candidate_payload_cap")
        return payload


def candidate_history_input(payload, profile):
    """Project semantic inputs only; authoritative history remains unmodified.

    original_question is an audit field, never a legal origin for an inherited
    fact. Keep the full validated payload locally; this opt-in removes only
    that redundant field from each provider-visible candidate source. Every
    typed signal, state, provenance group, relation and source scope survives.
    """
    if profile not in {"audit-and-signals-v1", "typed-signals-v1"}:
        raise CoreConflict("interpretation_history_input_profile_invalid")
    value = payload.model_dump(mode="json")
    if profile == "typed-signals-v1":
        for group in value["groups"]:
            for source in group["sources"]:
                del source["original_question"]
    return value


def candidate_messages(
    context: InterpretationInput, candidates: CandidateHistory, *, navigation=None, lexical_guidance=False
):
    # The unchanged validation and full-payload bounds run before projection.
    payload = candidates.validate_for(context)
    history_profile = settings().interpretation_history_input
    if history_profile != "audit-and-signals-v1" and settings().interpretation_contract != "relevance-v10":
        raise CoreConflict("interpretation_history_input_requires_v10")
    value = dict(
        authority=payload.authority,
        question=context.request.question,
        scope=context.request.scope.model_dump(mode="json"),
        required=[r.model_dump(mode="json") for r in context.required],
        candidate_history=candidate_history_input(payload, history_profile),
        output_schema=response_type().model_json_schema(),
    )
    if lexical_guidance and history_profile == "audit-and-signals-v1":
        matches = [
            source.ref.model_dump(mode="json")
            for group in candidates.history.candidates
            for source in group.sources
            if "lexical" in source.origins
        ]
        if matches:
            value["history_retrieval_guidance"] = dict(
                lexical_matches=matches,
                instruction=(
                    "When the request refers back to a named task or scenario, compare its name "
                    "with the supplied original user questions. Prefer the same named scenario "
                    "over a recent turn that shares generic vocabulary. If the current request "
                    "is self-contained, use no history. Lexical matches can be wrong. Use only "
                    "authorized typed signals and active state, preserve corrections, and "
                    "clarify if more than one referent remains plausible."
                ),
            )
    prompt_name = "conversation-interpretation-" + settings().interpretation_contract + ".txt"
    if settings().interpretation_contract in {
        "relevance-v2",
        "relevance-v3",
        "relevance-v4",
        "relevance-v5",
        "relevance-v6",
        "relevance-v7",
        "relevance-v8",
        "relevance-v9",
        "relevance-v10",
        "relevance-v11",
        "relevance-v12",
        "relevance-mode-v1",
    }:
        value["identity_namespaces"] = dict(
            active_correction_item_ids=[str(e.item.id) for e in payload.working_state if e.active],
            history_source_pairs=[
                s.source.model_dump(mode="json") for g in payload.groups for s in g.sources
            ],
            acceptance_ids_are_not_state_item_ids=True,
        )
        value["task_contract"] = dict(
            maximum_distinct_task_signals=1,
            compound_current_task_literal=context.request.question,
            current_values_are_verbatim=True,
        )
        if settings().interpretation_contract in {
            "relevance-v3",
            "relevance-v4",
            "relevance-v5",
            "relevance-v6",
            "relevance-v7",
            "relevance-v8",
            "relevance-v9",
            "relevance-v10",
            "relevance-v11",
            "relevance-v12",
            "relevance-mode-v1",
        }:
            value["task_contract"]["current_instruction_field"] = "turn_task"
            value["task_contract"]["contextual_task_facts_keep_legacy_conflict_guard"] = True
    if settings().interpretation_contract in {
        "relevance-v4",
        "relevance-v5",
        "relevance-v6",
        "relevance-v7",
        "relevance-v8",
        "relevance-v9",
        "relevance-v10",
        "relevance-v11",
        "relevance-v12",
        "relevance-mode-v1",
    }:
        catalogue = []
        for group in payload.groups:
            for source in group.sources:
                signals = source.signals
                for kind, values in (
                    ("topic", (signals.topic,)),
                    ("task", (signals.task,)),
                    ("entity", signals.entities),
                    ("constraint", signals.constraints),
                ):
                    for literal in values:
                        if literal is not None:
                            catalogue.append(
                                dict(
                                    kind=kind,
                                    value=literal,
                                    origin=dict(type="history", source=source.source.model_dump(mode="json")),
                                )
                            )
        for entry in payload.working_state:
            if entry.active and entry.item.kind in {"topic", "task", "entity", "constraint"}:
                catalogue.append(
                    dict(
                        kind=entry.item.kind,
                        value=entry.item.value,
                        origin=dict(
                            type="state",
                            source=entry.introduced_by.model_dump(mode="json"),
                            state_item_id=str(entry.item.id),
                        ),
                    )
                )
        value["history_fact_catalogue"] = catalogue
        # Prompt Schema constrains literal typed origins; semantic validation is
        # still authoritative even when a provider ignores the supplied Schema.
        historical_choices = [
            {"properties": {key: {"const": fact[key]} for key in ("kind", "value", "origin")}}
            for fact in catalogue
        ]
        definitions = value["output_schema"]["$defs"]
        if settings().interpretation_contract == "relevance-mode-v1":
            definitions["ModeInheritedFact"]["allOf"] = [
                {"anyOf": historical_choices} if historical_choices else {"not": {}}
            ]
            if not historical_choices:
                # The typed catalogue has no fact the contextual branch could
                # legally bind. This is a capability restriction, not a guess
                # about the question's natural-language self-containedness.
                definitions["ContextualRequest"]["not"] = {}
        else:
            definitions["FormatFact"]["allOf"] = [
                {
                    "anyOf": [
                        {"properties": {"origin": {"properties": {"type": {"const": "current"}}}}},
                        *historical_choices,
                    ]
                }
            ]
    if settings().interpretation_contract in {
        "relevance-v8",
        "relevance-v9",
        "relevance-v10",
        "relevance-v11",
        "relevance-v12",
        "relevance-mode-v1",
    }:
        if navigation is None or navigation.scope != context.request.scope:
            raise CoreConflict("navigation_catalogue_required")
        value["published_outline"] = navigation.model_payload()
        value["output_schema"]["$defs"]["NavigationRoute"]["properties"]["alias"]["enum"] = [
            n.alias for n in navigation.nodes
        ]
    if settings().interpretation_fact_selection:
        from citeweave.history_fact_selection import offer_selection

        if settings().interpretation_contract != "relevance-v10":
            raise CoreConflict("interpretation_fact_selection_requires_v10")
        offer_selection(value)
    if settings().interpretation_state_writes:
        from citeweave.state_fact_writes import offer_state_writes

        if settings().interpretation_contract != "relevance-v10":
            raise CoreConflict("interpretation_state_writes_requires_v10")
        offer_state_writes(value)
    if settings().interpretation_state_actions:
        from citeweave.state_actions import offer_state_actions

        if settings().interpretation_contract != "relevance-v10":
            raise CoreConflict("interpretation_state_actions_requires_v10")
        offer_state_actions(value)
    if settings().interpretation_memory_lifecycle:
        from citeweave.memory_lifecycle import offer_lifecycle

        if not (settings().interpretation_state_writes and settings().interpretation_state_actions):
            raise CoreConflict("memory_lifecycle_requires_state_interfaces")
        offer_lifecycle(value, payload.working_state)
    if (
        settings().interpretation_state_use_profile != "legacy-v1"
        and not settings().interpretation_state_replacements
    ):
        raise CoreConflict("state_use_requires_replacement_profile")
    if settings().interpretation_state_replacements:
        from citeweave.state_replacements import offer_replacements

        offer_replacements(value, context=context, payload=payload)
    no_routes = (
        (settings().turn_memory == "lifecycle-v4" or settings().interpretation_empty_catalogue)
        and settings().interpretation_contract == "relevance-v10"
        and navigation is not None
        and not navigation.nodes
    )
    if no_routes:
        # An empty catalogue cannot offer a locator. Keep the field explicit
        # and the decoder unchanged; any nonempty proposal must still fail.
        value["output_schema"]["properties"]["navigation_queries"] = {
            "type": "array",
            "const": [],
            "maxItems": 0,
        }
        value["output_schema"]["$defs"].pop("NavigationRoute", None)
    messages = [
        {
            "role": "system",
            "content": (ROOT / "prompts" / prompt_name).read_text("utf8")
            + (
                "\n\nFact selection wire interface: the preceding kind/value/origin rules describe the "
                "application-materialized facts. In this interface ONLY, each non-current fact in facts or "
                'reference/ambiguity candidates MUST instead be exactly {"fact_id":"offered F-id"} from '
                "history_fact_choices. The application supplies that exact fact, then applies ALL original "
                "provenance and state guards. Current facts and turn_task retain the original complete "
                "kind/value/current-origin form. No changes to correction IDs, relevant_sources, dependency, "
                "ambiguity, return or navigation semantics. Follow the supplied output_schema."
                if settings().interpretation_fact_selection
                else ""
            )
            + ("\n\n" + value["state_write_contract"] if settings().interpretation_state_writes else "")
            + ("\n\n" + value["state_action_contract"] if settings().interpretation_state_actions else "")
            + (
                "\n\n" + value["memory_lifecycle_contract"]
                if settings().interpretation_memory_lifecycle
                else ""
            ),
        },
        {"role": "user", "content": json.dumps(value, ensure_ascii=False, separators=(",", ":"))},
    ]
    if no_routes:
        messages[0]["content"] += (
            "\n\nThere are no published outline rows for this turn. "
            "Return navigation_queries=[] exactly. Do not propose any locator. "
            "Always include state_uses, even for clarifications with no action."
        )
    if no_routes and (
        settings().turn_lookup_topic
        or settings().turn_scenario_reference
        or settings().turn_note_intent
        or settings().turn_subject_offer
        or settings().turn_owner_change
        or settings().turn_parallel_quotes
    ):
        from citeweave.lookup_topic import hints

        if extra := hints(value, context, settings()):
            messages[0]["content"] += "\n" + extra
            if any(
                k in value
                for k in (
                    "current_subject_choice",
                    "reference_option",
                    "property_options",
                    "current_clauses",
                    "illustration_choices",
                    "substitution_option",
                    "available_history",
                )
            ):
                messages[1]["content"] = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if settings().turn_replacement_binding and settings().turn_memory == "lifecycle-v4":
        from citeweave.replacement_binding import DISTINCT_COUNT, separate_count

        if separate_count(context.request.question, payload.working_state):
            messages[0]["content"] += "\n\n" + DISTINCT_COUNT
    if settings().turn_topic_echo and settings().turn_memory == "lifecycle-v4":
        from citeweave.turn_memory import explicit_subject

        if explicit_subject(value):
            messages[0]["content"] += (
                "\n\nA demonstrative repeating a topic already spelled out in the current request "
                "is not itself a missing antecedent. When the technical task can be answered "
                "from the current text alone, use the current task with shift, no references, "
                "no relevant_sources, dependency none. Do not reactivate retired settings "
                "or select their retiring source merely for repeating words. Retain real ambiguity "
                "and explicit requests to restore settings under the existing contract."
            )
    if settings().interpretation_context_profile == "decision-first-v1":
        from citeweave.decision_context import decision_first_messages

        if (
            settings().interpretation_contract != "relevance-v10"
            or settings().interpretation_state_use_profile != "exclusive-return-v2"
        ):
            raise CoreConflict("decision_context_requires_exclusive_return_v2")
        return decision_first_messages(messages)
    return messages


def resolve_response(
    raw: str,
    *,
    context: InterpretationInput,
    candidates: CandidateHistory,
    run_id: UUID,
    navigation=None,
    clarification_profile="strict-v1",
):
    original_raw = raw
    try:
        recover_clarification = clarification_recovery_enabled(clarification_profile)
        payload = candidates.validate_for(context)
        if settings().interpretation_fact_selection:
            from citeweave.history_fact_selection import materialize_selection

            if settings().interpretation_contract != "relevance-v10":
                raise CoreConflict("interpretation_fact_selection_requires_v10")
            raw = materialize_selection(raw, payload)
        if (
            settings().interpretation_state_use_profile != "legacy-v1"
            and not settings().interpretation_state_replacements
        ):
            raise CoreConflict("state_use_requires_replacement_profile")
        if settings().interpretation_state_replacements:
            from citeweave.state_replacements import REVISION as REPLACEMENT_REVISION
            from citeweave.state_replacements import expand_replacements

            replacement_input, replacement_operations = raw, []
            raw = expand_replacements(
                raw,
                context=context,
                payload=payload,
                original_raw=original_raw,
                audit=replacement_operations,
            )
            if replacement_operations:
                record_representation_operation(
                    run_id,
                    original_raw=original_raw,
                    location_input=replacement_input,
                    effective_raw=raw,
                    question=context.request.question,
                    repairs=replacement_operations,
                    operation=REPLACEMENT_REVISION,
                )
        if settings().interpretation_state_actions:
            from citeweave.state_actions import materialize_state_actions

            if settings().interpretation_contract != "relevance-v10":
                raise CoreConflict("interpretation_state_actions_requires_v10")
            action_input, action_repairs = raw, []
            raw = materialize_state_actions(
                raw,
                context=context,
                payload=payload,
                enabled=True,
                original_raw=original_raw,
                audit=action_repairs,
                bind_reads=settings().turn_lookup_evidence != "off"
                and settings().interpretation_state_use_profile == "exclusive-return-v2",
            )
            if action_repairs:
                record_representation_operation(
                    run_id,
                    original_raw=original_raw,
                    location_input=action_input,
                    effective_raw=raw,
                    question=context.request.question,
                    repairs=action_repairs,
                    operation=(
                        "validated-independent-empty-actions-v1"
                        if {r["kind"] for r in action_repairs} == {"independent_empty_state_actions"}
                        else "validated-candidate-free-empty-actions-v1"
                        if {r["kind"] for r in action_repairs} == {"candidate_free_empty_state_actions"}
                        else "identical-state-withdrawal-v1"
                    ),
                )
        if settings().interpretation_state_writes:
            from citeweave.state_fact_writes import materialize_state_writes

            if settings().interpretation_contract != "relevance-v10":
                raise CoreConflict("interpretation_state_writes_requires_v10")
            if settings().interpretation_state_actions:
                from citeweave.current_fact_locations import normalize_current_fact_locations

                location_input = raw
                raw, repairs = normalize_current_fact_locations(
                    raw, context.request.question, enabled=True, include_unwritten=True
                )
                if repairs:
                    record_representation_operation(
                        run_id,
                        original_raw=original_raw,
                        location_input=location_input,
                        effective_raw=raw,
                        question=context.request.question,
                        repairs=repairs,
                        operation="unique-current-fact-location-v2",
                    )
            raw = materialize_state_writes(raw, context=context, payload=payload)
        fallback = None
        try:
            wire = response_type().model_validate_json(raw)
        except ValidationError as exc:
            wire, fallback = independent_navigation_fallback(raw, original_raw, exc, navigation=navigation)
        declared_wire = fallback or wire
        if isinstance(wire, RelevanceModeDraft):
            wire = wire.legacy_draft(candidates)
        chosen = set(wire.relevant_sources)
        if len(chosen) != len(wire.relevant_sources):
            raise CoreConflict("interpretation_relevance_duplicate_source")
        available = {s.ref for g in candidates.history.candidates for s in g.sources}
        if not chosen <= available:
            raise CoreConflict("interpretation_relevance_source_unavailable")
        # Selecting a source expands its whole provenance group. Mandatory state
        # groups remain available for existing ambiguity/correction guards, but
        # they confer no permission to inherit an unchosen source fact.
        groups = tuple(
            g for g in candidates.history.candidates if g.mandatory or any(s.ref in chosen for s in g.sources)
        )
        if len(groups) > K:
            raise CoreConflict("interpretation_relevance_exceeds_K")
        facts = (
            *wire.facts,
            *(f for r in wire.references for f in r.candidates),
            *(f for a in wire.ambiguities for f in a.candidates),
        )
        origins = {f.origin.source for f in facts if f.origin.type != "current"}
        if isinstance(wire, RelevanceTurnDraft) and wire.turn_task.origin.type != "current":
            raise CoreConflict("interpretation_turn_task_origin")
        items = {e.item.id: e for e in candidates.history.state_projection}
        correction_sources = {items[c.item_id].introduced_by for c in wire.corrections if c.item_id in items}
        if recover_clarification and wire.ambiguities and clarification_profile != "validated-provenance-v3":
            # The authoritative CLARIFY branch retires every active old ambiguity
            # and validates a correction relation to each actual source. Count
            # that existing provenance use; it grants no factual inheritance.
            correction_sources.update(
                e.introduced_by for e in items.values() if e.active and e.item.kind == "ambiguity"
            )
        validate_corrections = clarification_profile == "validated-provenance-v3"
        unexplained_choices = chosen - origins - correction_sources
        prove_active_choice = bool(
            unexplained_choices and not validate_corrections and settings().interpretation_active_choice
        )
        if not origins <= chosen or (
            unexplained_choices and not validate_corrections and not prove_active_choice
        ):
            raise CoreConflict("interpretation_relevance_origin_conflict")
        h = candidates.history
        resolved = h.model_copy(
            update={
                "selected": groups,
                "rejected": h.rejected
                + tuple(
                    Rejection(identity=g.identity, reason="model_no_relevance")
                    for g in h.candidates
                    if g not in groups
                ),
            }
        )
        final_context = context.model_copy(update={"history": resolved})
        # Strip only the declared relevance field; the existing converter and
        # semantic validator still reject unsupported facts/rewrites/corrections.
        draft = decode_format(
            wire.model_dump_json(exclude={"relevant_sources", "lexical_hint", "navigation_queries"}),
            final_context,
            turn_tasks=isinstance(wire, RelevanceTurnDraft),
        )
        if isinstance(wire, RelevanceLexicalDraft):
            draft = LexicalInterpretationDraft.model_validate(
                dict(
                    draft.model_dump(mode="json"),
                    lexical_hint=wire.lexical_hint,
                )
            )
        if isinstance(wire, (RelevanceNavigationDraft, RelevanceRouteOnlyDraft)):
            if navigation is None or navigation.scope != context.request.scope:
                raise CoreConflict("navigation_catalogue_required")
            selection = NavigationSelection(catalogue=navigation, routes=wire.navigation_queries)
            draft = NavigationInterpretationDraft.model_validate(
                dict(
                    draft.model_dump(mode="json"),
                    lexical_hint=wire.lexical_hint if isinstance(wire, RelevanceNavigationDraft) else "",
                    navigation=selection,
                )
            )
        selected_sources(final_context)
        if settings().interpretation_memory_lifecycle:
            from citeweave.memory_lifecycle import apply_identity_only_dependency

            draft = apply_identity_only_dependency(
                final_context, draft, run_id=run_id, raw=original_raw, declared_sources=wire.relevant_sources
            )
        if prove_active_choice:
            # A selected ambiguity source may be used by the existing closed-set
            # application operation, without supplying an inherited fact. Prove
            # that exact operation under all core guards before counting its
            # actual correction relations as provenance use. Return the original
            # draft: runtime must still record and apply the operation before use.
            from citeweave.active_choice import try_active_choice_resolution

            resolution = try_active_choice_resolution(final_context, draft, enabled=True)
            if resolution is None or not chosen <= origins | {
                relation.target
                for relation in resolution.decision.delta.relations
                if relation.kind == "correction"
            }:
                raise CoreConflict("interpretation_relevance_origin_conflict")
        if validate_corrections and unexplained_choices:
            # References and pending state can create ambiguity only in the
            # authoritative interpreter. Prove the actual correction use there;
            # never manufacture facts or drop a model-selected source to pass.
            decision = interpret(final_context, draft=draft)
            validated_corrections = {
                relation.target for relation in decision.delta.relations if relation.kind == "correction"
            }
            if not chosen <= origins | validated_corrections:
                raise CoreConflict("interpretation_relevance_origin_conflict")
        if fallback is not None:
            # The raw provider wire stays rejected. The application separately
            # proves that [] selects exactly the complete current question and
            # scope, with no inherited fact, correction or unresolved control.
            decision = interpret(final_context, draft=draft)
            if (
                decision.mode != "USE_ORIGINAL"
                or decision.selected_query != context.request.question
                or decision.scope != context.request.scope
                or decision.sources
                or decision.bindings
                or decision.ambiguities
                or any(f.source is not None for f in decision.facts)
            ):
                raise CoreConflict("interpretation_navigation_fallback_not_independent")
        return final_context, draft, declared_wire
    except ValueError as exc:
        record_interpretation_failure(original_raw, run_id=run_id, exc=exc)
        raise


def record_representation_operation(
    run_id,
    *,
    original_raw,
    location_input,
    effective_raw,
    question,
    repairs,
    operation="unique-current-written-fact-location-v1",
):
    """Persist a conversion proof before use; it grants no acceptance authority."""
    receipt = dict(
        revision=operation,
        authority="representation_conversion_not_fact_or_state_acceptance",
        run_id=str(UUID(str(run_id))),
        provider_response_sha256=sha256(original_raw.encode("utf8")).hexdigest(),
        conversion_input_sha256=sha256(location_input.encode("utf8")).hexdigest(),
        conversion_output_sha256=sha256(effective_raw.encode("utf8")).hexdigest(),
        question_sha256=sha256(question.encode("utf8")).hexdigest(),
        repairs=[r.model_dump(mode="json") if hasattr(r, "model_dump") else r for r in repairs],
    )
    location = operation in {"unique-current-written-fact-location-v1", "unique-current-fact-location-v2"}
    folder = (
        ROOT
        / (
            ".runtime/interpretation-location-operations"
            if location
            else ".runtime/interpretation-state-action-representations"
        )
        / str(UUID(str(run_id)))
    )
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "receipt.json").open("xb") as stream:
            stream.write(json.dumps(receipt, ensure_ascii=False, separators=(",", ":")).encode("utf8"))
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        raise CoreConflict(
            "interpretation_location_receipt_unavailable"
            if location
            else "interpretation_state_action_receipt_unavailable"
        ) from exc


def record_context_receipt(run_id, *, messages, candidates, context, wire, raw, draft=None):
    if os.environ.get("CW_INTERPRETATION_CONTEXT_RECEIPTS") == "1":
        try:
            folder = ROOT / ".runtime/interpretation-context" / str(UUID(str(run_id)))
            folder.mkdir(parents=True, exist_ok=True)
            value = dict(
                kind="interpretation_context_not_evidence",
                candidate_input=messages,
                candidate_input_identity=fingerprint(messages),
                candidate_history_identity=fingerprint(candidates.model_dump(mode="json")),
                resolved_history=context.history.model_dump(mode="json"),
                resolved_history_identity=fingerprint(context.history.model_dump(mode="json")),
                relevance_decision=wire.model_dump(mode="json"),
                raw_interpretation_response=raw,
                provider_response_sha256=sha256(raw.encode("utf-8")).hexdigest(),
            )
            if isinstance(draft, NavigationInterpretationDraft) and isinstance(
                wire, (RelevanceNavigationDraft, RelevanceRouteOnlyDraft)
            ):
                value["navigation_draft"] = draft.model_dump(mode="json")
            with (folder / "receipt.json").open("x", encoding="utf8") as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2)
        except Exception:
            logging.warning("interpretation_context_receipt_write_failed run=%s", run_id)
