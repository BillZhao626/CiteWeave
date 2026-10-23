"""Licensed synthetic state witnesses; no protocol answers, Gold or Provider."""

from uuid import uuid4

import pytest
from test_conversation_interpretation import publish_local, span, state_context
from test_history_relevance import candidate_context
from test_partial_correction_retained_facts import partial_correction

from citeweave.active_choice import try_active_choice_resolution
from citeweave.conversation_contract import CoreConflict, Scope, SourceRef, StateValue
from citeweave.conversation_interpretation import (
    Ambiguity,
    AmbiguityBundle,
    IntentFact,
    InterpretationDraft,
    ReferenceDraft,
    RetrievalRewrite,
    StateCorrection,
    interpret,
)


def active_pair(*, relation="return"):
    context, draft, first, second, entities, pending = partial_correction()
    draft = draft.model_copy(update={"topic_relation": relation, "corrections": draft.corrections[:1]})
    return context, draft, first, second, entities, pending


def larger_choice(*, mixed=False):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    initial, _ = candidate_context(scope, question="Keep Device A, Device B and Device C; use standard 1.")
    entities = tuple(
        StateValue(id=uuid4(), kind="entity", key=v, value=v) for v in ("Device A", "Device B", "Device C")
    )
    first = publish_local(
        initial,
        interpret(
            initial,
            draft=InterpretationDraft(
                topic_relation="shift",
                dependency="none",
                facts=tuple(
                    IntentFact(kind="entity", value=e.value, span=span(initial, e.value)) for e in entities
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
                ambiguities=(Ambiguity(reason="unresolved_intent"),) if mixed else (),
            ),
        ),
    )
    context = state_context(
        initial.model_copy(
            update={
                "turn_id": uuid4(),
                "request": initial.request.model_copy(update={"question": "Remove Device B; keep Device A."}),
            }
        ),
        second,
        first,
    )
    draft = InterpretationDraft(
        topic_relation="continue",
        dependency="required",
        facts=(choices[0],),
        corrections=(StateCorrection(item_id=entities[1].id, mention=span(context, "Remove Device B")),),
        rewrite=RetrievalRewrite(text=context.request.question + "\nDevice A", scope=context.request.scope),
    )
    return context, draft


@pytest.mark.parametrize("relation", ["continue", "return"])
def test_explicit_active_choice_is_separate_from_original_clarify_and_retains_other_facts(relation):
    context, draft, _, _, entities, pending = active_pair(relation=relation)
    before = draft.model_dump_json()
    original = interpret(context, draft=draft)
    assert original.mode == "CLARIFY"
    result = try_active_choice_resolution(context, draft, enabled=True)
    assert result is not None
    assert draft.model_dump_json() == before
    assert result.draft.topic_relation == "continue"
    assert result.receipt.original_topic_relation == relation
    assert result.receipt.provider_wire_modified is False
    assert result.decision.mode == "USE_REWRITE"
    assert result.decision.delta.signals.entities == ("Device A",)
    assert result.decision.delta.signals.constraints == ("RFC 9000",)
    assert result.decision.facts == draft.facts
    assert result.draft.rewrite == draft.rewrite
    assert set(result.decision.delta.deactivate) == {entities[1].id, pending.id}
    after = publish_local(context, result.decision)
    active = {e.item.id for e in after.state.entries if e.active}
    assert entities[0].id in active
    assert entities[1].id not in active and pending.id not in active
    assert {p.surviving_state_id for p in result.receipt.proof} == {entities[0].id}
    assert set(result.decision.sources) <= {s.ref for g in context.history.selected for s in g.sources}


def test_disabled_path_never_invokes_extra_interpretation_or_changes_draft(monkeypatch):
    context, draft, *_ = active_pair()
    before = draft.model_dump_json()
    monkeypatch.setattr("citeweave.active_choice.interpret", lambda *_a, **_k: pytest.fail("disabled branch"))
    assert try_active_choice_resolution(context, draft) is None
    assert draft.model_dump_json() == before


def test_duplicate_valid_retained_identity_uses_core_canonicalization_without_editing_raw_facts():
    context, draft, _, _, entities, pending = active_pair()
    original_facts = draft.facts
    draft = draft.model_copy(update={"facts": (*original_facts, original_facts[0])})
    before = draft.model_dump_json()
    assert interpret(context, draft=draft).mode == "CLARIFY"
    result = try_active_choice_resolution(context, draft, enabled=True)
    assert result is not None and result.decision.mode == "USE_REWRITE"
    assert draft.model_dump_json() == before
    assert result.draft.facts == draft.facts
    assert result.decision.facts == original_facts
    assert set(result.decision.delta.deactivate) == {entities[1].id, pending.id}
    assert result.draft.rewrite == draft.rewrite


@pytest.mark.parametrize("fault", ["value", "source", "state_id", "withdrawn_identity"])
def test_additional_different_fact_is_validated_before_canonical_choice_comparison(fault):
    context, draft, first, _, entities, _ = active_pair()
    extra = draft.facts[0]
    if fault == "value":
        extra = extra.model_copy(update={"value": "Invented Device"})
    elif fault == "source":
        extra = extra.model_copy(update={"source": SourceRef(acceptance_id=uuid4(), turn_id=uuid4())})
    elif fault == "state_id":
        extra = extra.model_copy(update={"state_item_id": uuid4()})
    else:
        extra = IntentFact(
            kind="entity", value=entities[1].value, source=first.state.source, state_item_id=entities[1].id
        )
    draft = draft.model_copy(update={"facts": (*draft.facts, extra)})
    before = draft.model_dump_json()
    if fault == "withdrawn_identity":
        assert interpret(context, draft=draft).mode == "CLARIFY"
        assert try_active_choice_resolution(context, draft, enabled=True) is None
    else:
        with pytest.raises(CoreConflict) as original:
            interpret(context, draft=draft)
        with pytest.raises(CoreConflict) as actual:
            try_active_choice_resolution(context, draft, enabled=True)
        assert str(actual.value) == str(original.value)
    assert draft.model_dump_json() == before


@pytest.mark.parametrize(
    "problem",
    [
        "no_correction",
        "no_selected_fact",
        "withdrawn_fact",
        "current_entity_without_state",
        "new_intent",
        "new_reference",
        "new_put",
        "new_topic",
        "scope_rewrite",
        "zero_survivors",
    ],
)
def test_ineligible_operation_keeps_original_clarify_instead_of_raising(problem):
    context, draft, first, _, entities, _ = active_pair()
    if problem == "no_correction":
        draft = draft.model_copy(update={"corrections": ()})
    elif problem == "no_selected_fact":
        draft = draft.model_copy(update={"facts": draft.facts[1:]})
    elif problem == "withdrawn_fact":
        draft = draft.model_copy(
            update={
                "facts": (
                    IntentFact(
                        kind="entity",
                        value=entities[1].value,
                        source=first.state.source,
                        state_item_id=entities[1].id,
                    ),
                    *draft.facts[1:],
                )
            }
        )
    elif problem == "current_entity_without_state":
        draft = draft.model_copy(
            update={
                "facts": (
                    IntentFact(kind="entity", value=entities[0].value, span=span(context, entities[0].value)),
                    *draft.facts[1:],
                )
            }
        )
    elif problem == "new_intent":
        draft = draft.model_copy(update={"ambiguities": (Ambiguity(reason="unresolved_intent"),)})
    elif problem == "new_reference":
        draft = draft.model_copy(
            update={
                "references": (
                    ReferenceDraft(mention=span(context, "Device A"), candidates=(draft.facts[0],)),
                )
            }
        )
    elif problem == "new_put":
        draft = draft.model_copy(
            update={"put": (StateValue(id=uuid4(), kind="entity", key="one", value="Device A"),)}
        )
    elif problem == "new_topic":
        draft = draft.model_copy(
            update={
                "facts": (
                    *draft.facts,
                    IntentFact(kind="topic", value="Device A", span=span(context, "Device A")),
                )
            }
        )
    elif problem == "scope_rewrite":
        draft = draft.model_copy(
            update={
                "rewrite": draft.rewrite.model_copy(
                    update={"scope": Scope(kb_id=uuid4(), version_ids=context.request.scope.version_ids)}
                )
            }
        )
    elif problem == "zero_survivors":
        draft = draft.model_copy(
            update={
                "corrections": (
                    *draft.corrections,
                    StateCorrection(item_id=entities[0].id, mention=span(context, "Device A")),
                )
            }
        )
    assert interpret(context, draft=draft).mode == "CLARIFY"
    assert try_active_choice_resolution(context, draft, enabled=True) is None
    assert interpret(context, draft=draft).mode == "CLARIFY"


@pytest.mark.parametrize("mixed", [False, True])
def test_actual_valid_persisted_multi_survivor_or_mixed_ambiguity_is_not_resolved(mixed):
    context, draft = larger_choice(mixed=mixed)
    assert interpret(context, draft=draft).mode == "CLARIFY"
    assert try_active_choice_resolution(context, draft, enabled=True) is None


@pytest.mark.parametrize(
    "problem", ["unknown_state", "unknown_source", "return_correction_without_pending", "shift_correction"]
)
def test_existing_structural_failures_are_propagated_with_same_original_code(problem):
    context, draft, *_ = active_pair()
    if problem == "unknown_state":
        draft = draft.model_copy(
            update={"facts": (draft.facts[0].model_copy(update={"state_item_id": uuid4()}), *draft.facts[1:])}
        )
    elif problem == "unknown_source":
        draft = draft.model_copy(
            update={
                "facts": (
                    draft.facts[0].model_copy(
                        update={"source": SourceRef(acceptance_id=uuid4(), turn_id=uuid4())}
                    ),
                    *draft.facts[1:],
                )
            }
        )
    elif problem == "return_correction_without_pending":
        context, draft, *_ = partial_correction()
        draft = draft.model_copy(update={"topic_relation": "return"})
    else:
        draft = draft.model_copy(update={"topic_relation": "shift"})
    with pytest.raises(CoreConflict) as original:
        interpret(context, draft=draft)
    with pytest.raises(CoreConflict) as recovered:
        try_active_choice_resolution(context, draft, enabled=True)
    assert str(recovered.value) == str(original.value)


def test_ordinary_true_inactive_return_remains_the_original_core_operation():
    context, draft, first, second, entities, _ = partial_correction()
    shift_context = state_context(context.model_copy(update={"turn_id": uuid4()}), second, first)
    shifted = publish_local(
        shift_context,
        interpret(
            shift_context,
            draft=InterpretationDraft(topic_relation="shift", dependency="none"),
        ),
    )
    # The existing source relationship guard, rather than the new capability,
    # decides whether this return is legal. The capability must not clear state.
    return_context = state_context(context.model_copy(update={"turn_id": uuid4()}), shifted, first, second)
    return_draft = InterpretationDraft(
        topic_relation="return",
        dependency="required",
        facts=(IntentFact(kind="entity", value=entities[0].value, source=first.state.source),),
        rewrite=RetrievalRewrite(
            text=return_context.request.question + "\n" + entities[0].value,
            scope=return_context.request.scope,
        ),
    )
    expected = interpret(return_context, draft=return_draft)
    assert expected.mode == "USE_REWRITE"
    assert try_active_choice_resolution(return_context, return_draft, enabled=True) is None
    assert interpret(return_context, draft=return_draft).model_dump_json() == expected.model_dump_json()


def test_runtime_operation_records_original_and_effective_drafts_before_use(tmp_path, monkeypatch):
    import hashlib
    import json

    import citeweave.conversation_runtime as runtime
    from citeweave.settings import settings

    context, draft, *_ = active_pair()
    run_id = uuid4()
    monkeypatch.setattr(settings(), "interpretation_active_choice", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    raw = '{"actual_response":"unchanged"}'
    actual = runtime.apply_active_choice(context, draft, run_id=run_id, raw=raw)
    path = tmp_path / ".runtime/interpretation-operations" / str(run_id) / "receipt.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["original_draft"] == draft.model_dump(mode="json")
    assert saved["effective_draft"] == actual.model_dump(mode="json")
    assert saved["original_response_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert saved["operation"]["provider_wire_modified"] is False
    assert saved["decision_delta_identity"] == interpret(context, draft=actual).delta_identity
    assert draft.topic_relation == "return" and actual.topic_relation == "continue"
    before = path.read_bytes()
    with pytest.raises(CoreConflict, match="active_choice_receipt_unavailable"):
        runtime.apply_active_choice(context, draft, run_id=run_id, raw=raw)
    assert path.read_bytes() == before


def test_runtime_operation_audit_failure_cannot_publish_effective_draft(tmp_path, monkeypatch):
    import citeweave.conversation_runtime as runtime
    from citeweave.settings import settings

    context, draft, *_ = active_pair()
    monkeypatch.setattr(settings(), "interpretation_active_choice", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    (tmp_path / ".runtime").write_text("unwritable-parent", encoding="utf-8")
    with pytest.raises(CoreConflict, match="active_choice_receipt_unavailable"):
        runtime.apply_active_choice(context, draft, run_id=uuid4(), raw="actual raw")
    assert interpret(context, draft=draft).mode == "CLARIFY"


def test_runtime_disabled_operation_has_no_new_files_or_draft_changes(tmp_path, monkeypatch):
    import citeweave.conversation_runtime as runtime
    from citeweave.settings import settings

    context, draft, *_ = active_pair()
    monkeypatch.setattr(settings(), "interpretation_active_choice", False)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    assert runtime.apply_active_choice(context, draft, run_id=uuid4(), raw="raw") is draft
    assert list(tmp_path.iterdir()) == []


def history_alias_pair():
    context, draft, first, second, entities, pending = active_pair()
    entry = next(e for e in second.state.entries if e.item.id == pending.id)
    bundle = AmbiguityBundle.model_validate_json(entry.item.value)
    aliases = bundle.model_copy(
        update={
            "items": tuple(
                a.model_copy(
                    update={
                        "candidates": tuple(
                            f.model_copy(update={"state_item_id": None}) for f in a.candidates
                        )
                    }
                )
                for a in bundle.items
            )
        }
    )
    item = pending.model_copy(update={"value": aliases.model_dump_json()})
    state = second.state.model_copy(
        update={
            "entries": tuple(
                e.model_copy(update={"item": item}) if e.item.id == pending.id else e
                for e in second.state.entries
            ),
            "delta": second.state.delta.model_copy(update={"put": (item,)}),
        }
    )
    second = second.model_copy(update={"state": state})
    return state_context(context, second, first), draft, first, second, entities, item


def test_history_aliases_use_unique_active_ids_only_in_audited_proof_without_editing_bundle():
    context, draft, _, _, entities, pending = history_alias_pair()
    before = context.model_dump_json()
    assert interpret(context, draft=draft).mode == "CLARIFY"
    result = try_active_choice_resolution(context, draft, enabled=True)
    assert result is not None and result.decision.mode == "USE_REWRITE"
    assert context.model_dump_json() == before
    assert result.draft.facts == draft.facts and result.draft.rewrite == draft.rewrite
    assert set(result.decision.delta.deactivate) == {entities[1].id, pending.id}
    mappings = result.receipt.proof[0].history_identity_resolutions
    assert {(m.value, m.resolved_state_id) for m in mappings} == {(e.value, e.id) for e in entities}
    assert all(m.resolution == "unique_active_source_value_identity" for m in mappings)
    bundle = AmbiguityBundle.model_validate_json(pending.value)
    assert all(f.state_item_id is None for a in bundle.items for f in a.candidates)


def test_duplicate_active_source_value_match_does_not_select_a_state_identity():
    context, draft, first, second, entities, _ = history_alias_pair()
    entry = next(e for e in second.state.entries if e.item.id == entities[0].id)
    duplicate = entry.model_copy(
        update={"item": entry.item.model_copy(update={"id": uuid4(), "key": "another.device"})}
    )
    changed = second.model_copy(
        update={"state": second.state.model_copy(update={"entries": (*second.state.entries, duplicate)})}
    )
    context = state_context(context, changed, first)
    assert interpret(context, draft=draft).mode == "CLARIFY"
    assert try_active_choice_resolution(context, draft, enabled=True) is None


@pytest.mark.parametrize("fault", ["source", "scope", "inactive"])
def test_history_alias_zero_legal_active_match_confers_no_resolution(fault):
    context, draft, first, second, entities, _ = history_alias_pair()
    chosen = next(e for e in second.state.entries if e.item.id == entities[1].id)
    if fault == "source":
        changed = chosen.model_copy(
            update={"introduced_by": SourceRef(acceptance_id=uuid4(), turn_id=uuid4())}
        )
    elif fault == "scope":
        changed = chosen.model_copy(
            update={"scope": Scope(kb_id=uuid4(), version_ids=context.request.scope.version_ids)}
        )
    else:
        changed = chosen.model_copy(update={"active": False})
    second = second.model_copy(
        update={
            "state": second.state.model_copy(
                update={
                    "entries": tuple(
                        changed if e.item.id == chosen.item.id else e for e in second.state.entries
                    )
                }
            )
        }
    )
    context = state_context(context, second, first)
    # Original provenance/projection/correction errors must stay errors. If
    # the original draft is structurally valid, the operation must stay absent.
    try:
        interpret(context, draft=draft)
    except CoreConflict as original:
        with pytest.raises(CoreConflict) as actual:
            try_active_choice_resolution(context, draft, enabled=True)
        assert str(actual.value) == str(original)
    else:
        assert try_active_choice_resolution(context, draft, enabled=True) is None
