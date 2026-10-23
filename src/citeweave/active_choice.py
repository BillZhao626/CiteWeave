"""Optional active-entity choice operation; no provider, database or text inference.

The original draft is first validated under the unchanged interpreter. Only a
closed, durable multiple-candidate set can be reduced by explicit active-item
corrections. An application operation is recorded separately from the raw draft.
"""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from citeweave.conversation_contract import CoreConflict, DurableDTO, Scope, SourceRef, WorkingState
from citeweave.conversation_interpretation import (
    AmbiguityBundle,
    InterpretationDraft,
    InterpretationInput,
    InterpretationResult,
    StateCorrection,
    TextSpan,
    interpret,
    selected_sources,
)


class HistoryCandidateIdentityProof(DurableDTO):
    source: SourceRef
    kind: Literal["entity"] = "entity"
    value: str
    resolved_state_id: UUID
    resolution: Literal["unique_active_source_value_identity"] = "unique_active_source_value_identity"


class CandidateReductionProof(DurableDTO):
    ambiguity_item_id: UUID
    original_candidate_ids: tuple[UUID, ...]
    explicitly_withdrawn_ids: tuple[UUID, ...]
    surviving_state_id: UUID
    history_identity_resolutions: tuple[HistoryCandidateIdentityProof, ...] = ()


class ActiveChoiceReceipt(DurableDTO):
    revision: Literal["active-entity-choice-partial-correction-v1"] = (
        "active-entity-choice-partial-correction-v1"
    )
    original_draft_result: Literal["CLARIFY"] = "CLARIFY"
    original_topic_relation: Literal["continue", "return"]
    application_topic_relation: Literal["continue"] = "continue"
    chosen_existing_state_id: UUID
    current_mention: TextSpan
    scope: Scope
    proof: tuple[CandidateReductionProof, ...]
    explicitly_withdrawn_ids: tuple[UUID, ...]
    retired_ambiguity_ids: tuple[UUID, ...]
    facts_preserved: Literal[True] = True
    rewrite_preserved: Literal[True] = True
    provider_wire_modified: Literal[False] = False


@dataclass(frozen=True)
class ActiveChoiceResolution:
    draft: InterpretationDraft
    decision: InterpretationResult
    receipt: ActiveChoiceReceipt


def try_active_choice_resolution(
    context: InterpretationInput,
    draft: InterpretationDraft,
    *,
    enabled: bool = False,
) -> ActiveChoiceResolution | None:
    """None preserves the original decision; never convert unresolved intent to failure.

    Original structural/provenance failures propagate unchanged. Subsequent
    eligibility failures confer no new mutation or permission. This capability
    is NOT an inactive-topic return and never runs return bulk-deactivation.
    """
    if not enabled:
        return None
    baseline = interpret(context, draft=draft)
    if (
        baseline.mode != "CLARIFY"
        or draft.dependency != "required"
        or draft.topic_relation not in {"continue", "return"}
        or draft.ambiguities
        or draft.references
        or draft.put
        or any(f.kind in {"topic", "task"} for f in draft.facts)
        or context.previous is None
        or not isinstance(context.previous.state, WorkingState)
        or context.previous.state.delta.topic_relation in {"shift", "return"}
    ):
        return None
    active = {e.item.id: e for e in context.history.state_projection if e.active}
    current = {e.item.id: e for e in context.previous.state.entries if e.active}
    corrected = {c.item_id for c in draft.corrections}
    pending = tuple(e for e in active.values() if e.item.kind == "ambiguity")
    if (
        not corrected
        or len(corrected) != len(draft.corrections)
        or not corrected <= active.keys()
        or not pending
        or any(active[i].item.kind != "entity" for i in corrected)
    ):
        return None
    available = {s.ref for s in selected_sources(context)}
    candidates, choices, proofs, proof_facts = set(), set(), [], []
    for entry in pending:
        if (
            entry != current.get(entry.item.id)
            or entry.introduced_by not in available
            or entry.scope != context.request.scope
        ):
            return None
        try:
            bundle = AmbiguityBundle.model_validate_json(entry.item.value)
        except ValueError:
            return None  # Older free-text ambiguity remains unresolved.
        if not bundle.items:
            return None
        for ambiguity in bundle.items:
            if ambiguity.reason != "multiple_candidates":
                return None
            ids, history_resolutions = set(), []
            for fact in ambiguity.candidates:
                if fact.state_item_id is None:
                    # A history-origin alias does not invent a state identity.
                    # Resolve it only when the actual active projection contains
                    # exactly one source/kind/value match. Preserve the original
                    # ambiguity and validate its original provenance below.
                    matches = [
                        e
                        for e in active.values()
                        if fact.kind == "entity"
                        and e.item.kind == "entity"
                        and e.item.value == fact.value
                        and e.introduced_by == fact.source
                        and e.scope == context.request.scope
                        and e == current.get(e.item.id)
                    ]
                    if len(matches) != 1:
                        return None
                    item = matches[0]
                    history_resolutions.append(
                        HistoryCandidateIdentityProof(
                            source=fact.source,
                            value=fact.value,
                            resolved_state_id=item.item.id,
                        )
                    )
                else:
                    item = active.get(fact.state_item_id)
                if (
                    fact.kind != "entity"
                    or item is None
                    or item != current.get(item.item.id)
                    or item.item.kind != "entity"
                    or item.item.value != fact.value
                    or fact.source not in available
                    or fact.source != item.introduced_by
                    or item.scope != context.request.scope
                    or item.item.id in ids
                ):
                    return None
                ids.add(item.item.id)
                proof_facts.append(fact)
            survivors = ids - corrected
            if len(ids) < 2 or len(survivors) != 1 or not ids & corrected:
                return None
            survivor = next(iter(survivors))
            candidates.update(ids)
            choices.add(survivor)
            proofs.append(
                CandidateReductionProof(
                    ambiguity_item_id=entry.item.id,
                    original_candidate_ids=tuple(sorted(ids)),
                    explicitly_withdrawn_ids=tuple(sorted(ids & corrected)),
                    surviving_state_id=survivor,
                    history_identity_resolutions=tuple(history_resolutions),
                )
            )
    if not corrected <= candidates or len(choices) != 1:
        return None
    chosen = active[next(iter(choices))]
    entities = tuple(f for f in draft.facts if f.kind == "entity")
    if not entities or any(
        f.state_item_id != chosen.item.id or f.source != chosen.introduced_by or f.value != chosen.item.value
        for f in entities
    ):
        return None
    if context.request.question.count(chosen.item.value) != 1:
        return None
    for fact in draft.facts:
        if fact.state_item_id is not None and fact.state_item_id not in current:
            return None
        if (
            fact.source is not None
            and fact.state_item_id is None
            and any(not e.active and e.introduced_by == fact.source for e in context.previous.state.entries)
        ):
            return None
    # Recheck every stored alternative under the original provenance validator,
    # including the explicitly withdrawn alternative. Nothing is silently hidden
    # by narrowing to the surviving choice. Pending ambiguity keeps this local
    # validation from publishing any resolution or rewritten query.
    try:
        interpret(
            context,
            draft=draft.model_copy(update={"facts": tuple(proof_facts), "corrections": ()}),
        )
    except CoreConflict:
        return None
    start = context.request.question.index(chosen.item.value)
    mention = TextSpan(start=start, end=start + len(chosen.item.value))
    proposed = draft.model_copy(
        update={
            "topic_relation": "continue",
            "corrections": (
                *draft.corrections,
                *(StateCorrection(item_id=e.item.id, mention=mention) for e in pending),
            ),
        }
    )
    try:
        decision = interpret(context, draft=proposed)  # Includes authoritative reduce_state.
    except CoreConflict:
        return None
    ambiguity_ids = {e.item.id for e in pending}
    if (
        decision.mode != "USE_REWRITE"
        or set(decision.delta.deactivate) != corrected | ambiguity_ids
        # The core validates every original fact before preserving its first
        # occurrence. A declared fact plus an explicit retain action can name
        # the exact same identity twice; compare using that same canonical form.
        or decision.facts != tuple(dict.fromkeys(draft.facts))
        or decision.delta.put != draft.put
        or proposed.rewrite != draft.rewrite
        or decision.scope != context.request.scope
    ):
        return None
    receipt = ActiveChoiceReceipt(
        original_topic_relation=draft.topic_relation,
        chosen_existing_state_id=chosen.item.id,
        current_mention=mention,
        scope=context.request.scope,
        proof=tuple(proofs),
        explicitly_withdrawn_ids=tuple(sorted(corrected)),
        retired_ambiguity_ids=tuple(sorted(ambiguity_ids)),
    )
    return ActiveChoiceResolution(draft=proposed, decision=decision, receipt=receipt)
