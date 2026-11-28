"""Separate a new documentary request from an unbound pending clarification."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import ValidationError

from citeweave.conversation_contract import DurableDTO, Scope, SourceRef, WorkingState
from citeweave.conversation_interpretation import (
    Ambiguity,
    AmbiguityBundle,
    InterpretationDraft,
    InterpretationInput,
    NavigationInterpretationDraft,
    interpret,
)

REVISION = "independent-after-unbound-clarification-v1"


class IndependentClarificationReceipt(DurableDTO):
    prior_source: SourceRef
    retired_ambiguity_id: UUID
    scope: Scope
    original_delta_identity: str
    effective_delta_identity: str


@dataclass(frozen=True)
class IndependentClarificationResolution:
    draft: NavigationInterpretationDraft
    proof: IndependentClarificationReceipt


def resolve_independent_after_clarification(
    context: InterpretationInput, draft: InterpretationDraft
) -> IndependentClarificationResolution | None:
    previous = context.previous
    if (
        not isinstance(draft, NavigationInterpretationDraft)
        or draft.topic_relation != "return"
        or draft.dependency != "none"
        or draft.facts
        or draft.references
        or draft.ambiguities
        or draft.put
        or draft.corrections
        or draft.rewrite is not None
        or not draft.navigation.routes
        or previous is None
        or previous.result.kind != "clarification"
        or not isinstance(previous.state, WorkingState)
        or previous.state.scope != context.request.scope
    ):
        return None

    active = tuple(entry for entry in previous.state.entries if entry.active)
    if len(active) != 1 or active != context.history.state_projection:
        return None
    entry = active[0]
    if (
        entry.item.kind != "ambiguity"
        or entry.item.key != "interpretation"
        or entry.introduced_by != previous.state.source
        or entry.scope != context.request.scope
    ):
        return None
    try:
        pending = AmbiguityBundle.model_validate_json(entry.item.value)
    except ValidationError:
        return None
    if pending.items != (Ambiguity(reason="unresolved_intent"),):
        return None

    original = interpret(context, draft=draft)
    if original.mode != "CLARIFY" or original.ambiguities != (Ambiguity(reason="pending_ambiguity"),):
        return None
    effective = draft.model_copy(update={"topic_relation": "shift"})
    decision = interpret(context, draft=effective)
    if (
        decision.mode != "USE_ORIGINAL"
        or decision.selected_query != context.request.question
        or decision.delta.deactivate != (entry.item.id,)
    ):
        return None
    return IndependentClarificationResolution(
        draft=effective,
        proof=IndependentClarificationReceipt(
            prior_source=entry.introduced_by,
            retired_ambiguity_id=entry.item.id,
            scope=decision.scope,
            original_delta_identity=original.delta_identity,
            effective_delta_identity=decision.delta_identity,
        ),
    )
