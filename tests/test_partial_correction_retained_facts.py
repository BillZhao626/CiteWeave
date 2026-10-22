"""Current item-specific correction must not revoke unrelated typed source facts."""

from uuid import uuid4

import pytest
from test_conversation_interpretation import publish_local, span, state_context
from test_history_relevance import candidate_context

from citeweave.conversation_contract import CoreConflict, Scope, StateValue
from citeweave.conversation_interpretation import (
    IntentFact,
    InterpretationDraft,
    ReferenceDraft,
    RetrievalRewrite,
    StateCorrection,
    interpret,
)


def partial_correction(*, constraint="RFC 9000"):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    initial, _ = candidate_context(scope, question=f"Keep Device A and Device B; use {constraint}.")
    entities = tuple(
        StateValue(id=uuid4(), kind="entity", key="device." + value, value=value)
        for value in ("Device A", "Device B")
    )
    first = publish_local(
        initial,
        interpret(
            initial,
            draft=InterpretationDraft(
                topic_relation="shift",
                dependency="none",
                facts=tuple(
                    IntentFact(kind=kind, value=value, span=span(initial, value))
                    for kind, value in (
                        ("entity", "Device A"),
                        ("entity", "Device B"),
                        ("constraint", constraint),
                    )
                ),
                put=entities,
            ),
        ),
    )
    second_context = state_context(
        initial.model_copy(
            update={
                "turn_id": uuid4(),
                "request": initial.request.model_copy(update={"question": "Which is it?"}),
            }
        ),
        first,
    )
    choices = tuple(
        IntentFact(kind="entity", value=e.value, source=first.state.source, state_item_id=e.id)
        for e in entities
    )
    second = publish_local(
        second_context,
        interpret(
            second_context,
            draft=InterpretationDraft(
                topic_relation="continue",
                dependency="unresolved",
                references=(ReferenceDraft(mention=span(second_context, "it"), candidates=choices),),
            ),
        ),
    )
    context = state_context(
        initial.model_copy(
            update={
                "turn_id": uuid4(),
                "request": initial.request.model_copy(
                    update={"question": f"Remove Device B; keep Device A under {constraint}."}
                ),
            }
        ),
        second,
        first,
    )
    pending = next(e.item for e in second.state.entries if e.item.kind == "ambiguity")
    facts = (choices[0], IntentFact(kind="constraint", value=constraint, source=first.state.source))
    draft = InterpretationDraft(
        topic_relation="continue",
        dependency="required",
        facts=facts,
        corrections=(
            StateCorrection(item_id=entities[1].id, mention=span(context, "Remove Device B")),
            StateCorrection(item_id=pending.id, mention=span(context, "keep Device A")),
        ),
        rewrite=RetrievalRewrite(
            text=context.request.question + "\n" + "\n".join(f.value for f in facts), scope=scope
        ),
    )
    return context, draft, first, second, entities, pending


@pytest.mark.parametrize("constraint", ["RFC 9000", "Device B"])
def test_partial_correction_retains_unrelated_verified_typed_fact_from_same_source(constraint):
    context, draft, _, _, entities, pending = partial_correction(constraint=constraint)
    result = interpret(context, draft=draft)
    assert result.mode == "USE_REWRITE"
    assert result.delta.signals.entities == ("Device A",)
    assert result.delta.signals.constraints == (constraint,)
    assert set(result.delta.deactivate) == {entities[1].id, pending.id}
    after = publish_local(context, result)
    active = {e.item.id for e in after.state.entries if e.active}
    assert entities[0].id in active and entities[1].id not in active and pending.id not in active


@pytest.mark.parametrize("state_id", [True, False])
def test_corrected_explicit_state_and_same_kind_value_history_binding_still_fail(state_id):
    context, draft, first, _, entities, _ = partial_correction()
    facts = (
        IntentFact(
            kind="entity",
            value="Device B",
            source=first.state.source,
            state_item_id=entities[1].id if state_id else None,
        ),
    )
    draft = draft.model_copy(
        update={
            "facts": facts,
            "rewrite": RetrievalRewrite(
                text=context.request.question + "\nDevice B", scope=context.request.scope
            ),
        }
    )
    with pytest.raises(CoreConflict, match="corrected_binding_cannot_reactivate"):
        interpret(context, draft=draft)


def test_unresolved_old_ambiguity_is_not_silently_cleared_by_unrelated_partial_correction():
    context, draft, _, _, _, _ = partial_correction()
    draft = draft.model_copy(update={"corrections": draft.corrections[:1]})
    assert interpret(context, draft=draft).mode == "CLARIFY"


def test_previous_committed_source_supersession_guard_is_unchanged():
    context, draft, first, second, _, _ = partial_correction()
    after = publish_local(context, interpret(context, draft=draft))
    later = state_context(context.model_copy(update={"turn_id": uuid4()}), after, first, second)
    fact = IntentFact(kind="constraint", value="RFC 9000", source=first.state.source)
    draft = InterpretationDraft(
        topic_relation="continue",
        dependency="required",
        facts=(fact,),
        rewrite=RetrievalRewrite(text=later.request.question + "\nRFC 9000", scope=later.request.scope),
    )
    with pytest.raises(CoreConflict, match="interpretation_source_superseded"):
        interpret(later, draft=draft)
