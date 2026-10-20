"""Versioned wire invariants; authored modes do not prove model answer quality."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_clarification_recovery import pending_context
from test_conversation_history import source, state_step
from test_conversation_interpretation import publish_local
from test_history_relevance import candidate_context, compact_source, historical_fact
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, HistoryRelation, ResolvedSignals, Scope, StateValue
from citeweave.conversation_evidence import intent_context
from citeweave.conversation_history import K
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import RelevanceModeDraft, candidate_messages, resolve_response
from citeweave.settings import settings


@pytest.fixture(autouse=True)
def explicit_contract(monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-mode-v1")


def raw(context, mode="independent", **fields):
    if mode == "independent":
        fields.setdefault("relation", "shift")
    return json.dumps(
        dict(
            turn_task=dict(
                kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
            ),
            request=dict(mode=mode, **fields),
        ),
        ensure_ascii=False,
    )


def resolve(context, candidates, reply):
    outline = catalogue(Fixture(uuid4(), context.request.scope))
    before = context.model_dump_json(), candidates.model_dump_json(), reply
    final, draft, wire = resolve_response(
        reply, context=context, candidates=candidates, run_id=uuid4(), navigation=outline
    )
    decision = interpret(final, draft=draft)
    assert (context.model_dump_json(), candidates.model_dump_json(), reply) == before
    assert isinstance(wire, RelevanceModeDraft) and wire.model_dump(mode="json") == json.loads(reply) | {
        "request": wire.request.model_dump(mode="json")
    }
    return decision, final, wire


def fresh(question="What is a checksum?"):
    return candidate_context(Scope(kb_id=uuid4(), version_ids=(uuid4(),)), question=question)


def test_independent_has_no_redundant_source_or_dependency_decisions():
    context, candidates = fresh()
    decision, final, wire = resolve(context, candidates, raw(context))
    assert decision.mode == "USE_ORIGINAL" and decision.selected_query == context.request.question
    assert not decision.facts and not decision.sources and not final.history.selected
    assert set(wire.model_dump()) == {"turn_task", "request"}


def test_catalogue_empty_disables_contextual_in_model_schema():
    context, candidates = fresh()
    outline = catalogue(Fixture(uuid4(), context.request.scope))
    payload = json.loads(candidate_messages(context, candidates, navigation=outline)[1]["content"])
    assert payload["history_fact_catalogue"] == []
    assert payload["output_schema"]["$defs"]["ContextualRequest"]["not"] == {}
    assert payload["output_schema"]["properties"]["request"]["discriminator"]["propertyName"] == "mode"
    assert "relevant_sources" not in payload["output_schema"]["properties"]
    assert payload["scope"] == context.request.scope.model_dump(mode="json")


def test_independent_requires_explicit_state_relation():
    context, candidates = fresh()
    value = json.loads(raw(context))
    del value["request"]["relation"]
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(context, candidates, json.dumps(value))


def current_fact(value):
    return dict(kind="entity", value=value, origin=dict(type="current", occurrence=0))


def test_two_current_candidates_remain_real_ambiguity_with_empty_history_catalogue():
    context, candidates = fresh("Device A 和 Device B，它应该如何重传？")
    ambiguity = dict(
        reason="multiple_candidates",
        mention=dict(quote="它", occurrence=0),
        candidates=[current_fact("Device A"), current_fact("Device B")],
    )
    decision, final, _ = resolve(context, candidates, raw(context, "clarify", ambiguities=[ambiguity]))
    assert decision.mode == "CLARIFY" and not decision.facts and not decision.sources
    assert len(decision.ambiguities[0].candidates) == 2 and not final.history.selected


def test_current_and_historical_competitors_keep_exact_origins():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="Device B 和它，哪个需要重传？")
    ambiguity = dict(
        reason="multiple_candidates",
        mention=dict(quote="它", occurrence=0),
        candidates=[current_fact("Device B"), historical_fact(old)],
    )
    decision, final, _ = resolve(context, candidates, raw(context, "clarify", ambiguities=[ambiguity]))
    assert decision.mode == "CLARIFY" and not decision.facts
    assert len(decision.ambiguities[0].candidates) == 2 and final.history.selected
    assert {c.source for c in decision.ambiguities[0].candidates} == {None, old.ref}


@pytest.mark.parametrize("fault", ["literal", "occurrence", "duplicate"])
def test_current_ambiguity_does_not_admit_invented_or_duplicate_candidates(fault):
    context, candidates = fresh("Device A 和 Device B，它应该如何重传？")
    first, second = current_fact("Device A"), current_fact("Device B")
    if fault == "literal":
        second["value"] = "Invented"
    elif fault == "occurrence":
        second["origin"]["occurrence"] = 1
    else:
        second = first
    ambiguity = dict(
        reason="multiple_candidates",
        mention=dict(quote="它", occurrence=0),
        candidates=[first, second],
    )
    with pytest.raises(CoreConflict):
        resolve(context, candidates, raw(context, "clarify", ambiguities=[ambiguity]))


@pytest.mark.parametrize("field", ["relevant_sources", "dependency", "topic_relation", "facts"])
def test_old_reply_fields_are_rejected_not_silently_dropped(field):
    context, candidates = fresh()
    value = json.loads(raw(context))
    value[field] = [] if field in {"facts", "relevant_sources"} else "required"
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(context, candidates, json.dumps(value))


@pytest.mark.parametrize(
    "mode,fields",
    [("contextual", {"relation": "continue", "bindings": []}), ("clarify", {"ambiguities": []})],
)
def test_contextual_and_clarify_cannot_encode_empty_justifications(mode, fields):
    context, candidates = fresh()
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(context, candidates, raw(context, mode, **fields))


def test_actual_pronoun_inherits_only_exact_catalogue_fact():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="它如何处理超时？")
    reply = raw(
        context,
        "contextual",
        relation="continue",
        bindings=[dict(fact=historical_fact(old), mention=dict(quote="它", occurrence=0))],
    )
    decision, final, wire = resolve(context, candidates, reply)
    assert decision.mode == "USE_REWRITE" and decision.sources == (old.ref,)
    assert decision.selected_query == context.request.question + "\nDevice A"
    assert decision.bindings and final.history.selected
    assert wire.request.bindings[0].fact.value == "Device A"


def test_current_origin_cannot_satisfy_contextual_inheritance():
    context, candidates = fresh("Explain Device A.")
    reply = raw(
        context,
        "contextual",
        relation="continue",
        bindings=[
            dict(fact=dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0)))
        ],
    )
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(context, candidates, reply)


def test_independent_branch_cannot_smuggle_a_historical_fact():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="Explain Device A.")
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(context, candidates, raw(context, current_facts=[historical_fact(old)]))


def test_return_keeps_a_real_typed_historical_origin():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="Return to that device's timeout.")
    decision, _, _ = resolve(
        context,
        candidates,
        raw(context, "contextual", relation="return", bindings=[dict(fact=historical_fact(old))]),
    )
    assert decision.topic_relation == "return" and decision.mode == "USE_REWRITE"
    assert decision.sources == (old.ref,) and decision.facts[0].value == "Device A"


@pytest.mark.parametrize("reason", ["unresolved_reference", "multiple_candidates"])
def test_real_missing_and_competing_references_remain_clarification(reason):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    first = source(scope, 1, signals=ResolvedSignals(entities=("Device A",)))
    second = source(scope, 2, signals=ResolvedSignals(entities=("Device B",)))
    context, candidates = candidate_context(scope, (first, second), question="它如何处理超时？")
    ambiguity = dict(reason=reason, mention=dict(quote="它", occurrence=0))
    if reason == "multiple_candidates":
        ambiguity["candidates"] = [historical_fact(first), historical_fact(second, "Device B")]
    decision, _, _ = resolve(context, candidates, raw(context, "clarify", ambiguities=[ambiguity]))
    assert decision.mode == "CLARIFY" and decision.selected_query is None
    assert decision.ambiguities[0].reason == reason and not decision.facts


def test_duplicate_candidates_cannot_pretend_to_be_competing():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="它如何处理超时？")
    ambiguity = dict(
        reason="multiple_candidates",
        mention=dict(quote="它", occurrence=0),
        candidates=[historical_fact(old)] * 2,
    )
    with pytest.raises(CoreConflict, match="interpretation_format_schema"):
        resolve(context, candidates, raw(context, "clarify", ambiguities=[ambiguity]))


def test_pending_ambiguity_requires_actual_state_and_uses_actual_correction(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-mode-v1")
    decision, _, _ = resolve(
        context, candidates, raw(context, "clarify", ambiguities=[dict(reason="pending_ambiguity")])
    )
    assert decision.mode == "CLARIFY" and decision.delta.relations[0].target == old.ref
    assert decision.delta.relations[0].kind == "correction"
    other, none = fresh()
    with pytest.raises(CoreConflict, match="pending_ambiguity_unavailable"):
        resolve(other, none, raw(other, "clarify", ambiguities=[dict(reason="pending_ambiguity")]))


def test_independent_retires_old_ambiguity_without_inventing_inheritance(monkeypatch):
    context, candidates, old = pending_context(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-mode-v1")
    decision, _, _ = resolve(context, candidates, raw(context))
    assert decision.mode == "USE_ORIGINAL" and not decision.facts
    assert decision.delta.relations[0].target == old.ref
    assert decision.delta.relations[0].kind == "correction"


def test_independent_preserves_explicit_current_persistence():
    context, candidates = fresh("Remember Device A. How does Device A handle timeouts?")
    identity = str(uuid4())
    decision, _, _ = resolve(
        context,
        candidates,
        raw(
            context,
            current_facts=[dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0))],
            put=[dict(id=identity, kind="entity", key="device", value="Device A", replaces=[])],
        ),
    )
    assert str(decision.delta.put[0].id) == identity and decision.delta.put[0].value == "Device A"


@pytest.mark.parametrize("replacement", [False, True])
def test_current_only_correction_retains_actual_provenance_without_inheriting_old_value(replacement):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old_item = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    previous = state_step(scope, put=(old_item,))
    old = compact_source(previous)
    context, candidates = candidate_context(scope, (old,), previous=previous, question="Use Device B")
    new = StateValue(id=uuid4(), kind="entity", key="device", value="Device B", replaces=(old_item.id,))
    fields = dict(
        relation="continue",
        corrections=[dict(item_id=str(old_item.id), mention=dict(quote="Device B", occurrence=0))],
    )
    if replacement:
        fields.update(
            current_facts=[dict(kind="entity", value="Device B", origin=dict(type="current", occurrence=0))],
            put=[new.model_dump(mode="json")],
        )
    before = previous.model_dump_json()
    decision, final, _ = resolve(context, candidates, raw(context, **fields))
    assert decision.mode == "USE_ORIGINAL" and decision.selected_query == context.request.question
    assert all(f.source is None for f in decision.facts)
    assert any(
        r.kind == "correction" and r.target == old.ref and r.state_item_ids == (old_item.id,)
        for r in decision.delta.relations
    )
    assert intent_context(final, decision) == ((), ())
    accepted = publish_local(final, decision)
    assert not next(e for e in accepted.state.entries if e.item.id == old_item.id).active
    if replacement:
        assert next(e for e in accepted.state.entries if e.item.id == new.id).active
    assert previous.model_dump_json() == before
    current = compact_source(accepted)
    later, later_candidates = candidate_context(
        scope, (old, current), previous=accepted, question="Return to Device A"
    )
    with pytest.raises(CoreConflict, match="state_source_identity"):
        resolve(
            later,
            later_candidates,
            raw(
                later,
                "contextual",
                relation="return",
                bindings=[dict(fact=historical_fact(old, item_id=old_item.id))],
            ),
        )


def test_shift_cannot_disguise_current_correction_as_recoverable_retirement():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old_item = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    previous = state_step(scope, put=(old_item,))
    old = compact_source(previous)
    context, candidates = candidate_context(scope, (old,), previous=previous, question="Use Device B")
    with pytest.raises(CoreConflict, match="shift_correction_requires_separate_resolution"):
        resolve(
            context,
            candidates,
            raw(
                context,
                relation="shift",
                corrections=[dict(item_id=str(old_item.id), mention=dict(quote="Device B", occurrence=0))],
            ),
        )


def test_partial_correction_keeps_group_closure_and_requires_active_item_identity():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    removed = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    keep = StateValue(id=uuid4(), kind="constraint", key="limit", value="only C")
    first = state_step(scope, put=(removed, keep))
    second = state_step(
        scope,
        first,
        deactivate=(removed.id,),
        relations=(
            HistoryRelation(target=first.state.source, kind="correction", state_item_ids=(removed.id,)),
        ),
    )
    old, current = compact_source(first), compact_source(second)
    context, candidates = candidate_context(scope, (old, current), previous=second)
    decision, final, _ = resolve(
        context,
        candidates,
        raw(
            context,
            "contextual",
            relation="continue",
            bindings=[dict(fact=historical_fact(old, "only C", "constraint", item_id=keep.id))],
        ),
    )
    assert decision.facts[0].state_item_id == keep.id and len(final.history.selected[0].sources) == 2
    with pytest.raises(CoreConflict, match="source_superseded"):
        resolve(
            context,
            candidates,
            raw(
                context,
                "contextual",
                relation="continue",
                bindings=[dict(fact=historical_fact(old, "only C", "constraint"))],
            ),
        )
    with pytest.raises(CoreConflict, match="state_source_identity"):
        resolve(
            context,
            candidates,
            raw(
                context,
                "contextual",
                relation="return",
                bindings=[dict(fact=historical_fact(old, item_id=removed.id))],
            ),
        )


def test_declaration_can_be_explicit_unresolved_intent():
    context, candidates = fresh("Next discuss only the client direction.")
    decision, _, _ = resolve(
        context, candidates, raw(context, "clarify", ambiguities=[dict(reason="unresolved_intent")])
    )
    assert decision.mode == "CLARIFY" and decision.control_result.kind == "clarification"


@pytest.mark.parametrize("fault", ["source", "literal", "scope", "head", "correction"])
def test_mode_adapter_retains_existing_source_literal_scope_head_correction_guards(fault):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    old = source(scope, signals=ResolvedSignals(entities=("Device A",)))
    context, candidates = candidate_context(scope, (old,), question="How does Device A handle a timeout?")
    fact = historical_fact(old)
    fields = dict(relation="continue", bindings=[dict(fact=fact)])
    if fault == "source":
        fact["origin"]["source"]["acceptance_id"] = str(uuid4())
    elif fault == "literal":
        fields["current_facts"] = [
            dict(kind="entity", value="Invented", origin=dict(type="current", occurrence=0))
        ]
    elif fault == "correction":
        fields["corrections"] = [dict(item_id=str(uuid4()), mention=dict(quote="Device A", occurrence=0))]
    else:
        changes = (
            {"expected_head": uuid4()}
            if fault == "head"
            else {"scope": Scope(kb_id=scope.kb_id, version_ids=(uuid4(),))}
        )
        context = context.model_copy(update={"request": context.request.model_copy(update=changes)})
    with pytest.raises(CoreConflict):
        resolve(context, candidates, raw(context, "contextual", **fields))


def test_derived_source_groups_still_enforce_K_without_trimming():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    sources = tuple(
        source(scope, n, signals=ResolvedSignals(entities=(f"Device {n}",))) for n in range(1, K + 2)
    )
    context, candidates = candidate_context(scope, sources)
    bindings = [dict(fact=historical_fact(s, f"Device {n}")) for n, s in enumerate(sources, 1)]
    with pytest.raises(CoreConflict, match="relevance_exceeds_K"):
        resolve(context, candidates, raw(context, "contextual", relation="continue", bindings=bindings))
