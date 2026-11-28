import hashlib
import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_conversation_interpretation import publish_local, span, state_context
from test_history_relevance import candidate_context
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, Scope, StateValue
from citeweave.conversation_interpretation import (
    Ambiguity,
    IntentFact,
    InterpretationDraft,
    NavigationInterpretationDraft,
    interpret,
)
from citeweave.conversation_runtime import apply_independent_after_clarification
from citeweave.independent_after_clarification import REVISION, resolve_independent_after_clarification
from citeweave.navigation_contract import NavigationRoute, NavigationSelection
from citeweave.settings import settings


def pending(ambiguity=None, *, with_entity=False):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    first, _ = candidate_context(scope, question="Which interface?")
    prior = None
    if with_entity:
        prior = publish_local(
            first,
            interpret(
                first,
                draft=InterpretationDraft(
                    dependency="none",
                    topic_relation="shift",
                    facts=(IntentFact(kind="entity", value="interface", span=span(first, "interface")),),
                    put=(StateValue(id=uuid4(), kind="entity", key="interface", value="interface"),),
                ),
            ),
        )
        first = state_context(first.model_copy(update={"turn_id": uuid4()}), prior)
    unresolved = InterpretationDraft(
        dependency="unresolved", topic_relation="continue", ambiguities=(ambiguity,) if ambiguity else ()
    )
    previous = publish_local(first, interpret(first, draft=unresolved))
    question = "Which side controls the checksum?"
    context = state_context(
        first.model_copy(
            update={"turn_id": uuid4(), "request": first.request.model_copy(update={"question": question})}
        ),
        previous,
        *((prior,) if prior else ()),
    )
    outline = catalogue(Fixture(uuid4(), scope))
    draft = NavigationInterpretationDraft(
        topic_relation="return",
        dependency="none",
        lexical_hint="",
        turn_task=IntentFact(kind="task", value=question, span=span(context, question)),
        navigation=NavigationSelection(
            catalogue=outline, routes=(NavigationRoute(alias=outline.nodes[0].alias, query="checksum"),)
        ),
    )
    return context, draft


def test_only_the_unbound_clarification_retires_and_the_exact_current_request_reaches_retrieval():
    context, draft = pending()
    baseline = interpret(context, draft=draft)
    assert baseline.mode == "CLARIFY"
    resolution = resolve_independent_after_clarification(context, draft)
    assert resolution and resolution.draft == draft.model_copy(update={"topic_relation": "shift"})
    effective = interpret(context, draft=resolution.draft)
    assert effective.mode == "USE_ORIGINAL"
    assert effective.selected_query == context.request.question
    assert effective.navigation == draft.navigation and not effective.bindings
    state = publish_local(context, effective).state
    assert len(state.entries) == 1 and not state.entries[0].active
    assert state.entries[0].item.id == resolution.proof.retired_ambiguity_id


@pytest.mark.parametrize("reason", ["unresolved_reference", "multiple_candidates", "pending_ambiguity"])
def test_different_pending_ambiguities_keep_original_behavior(reason):
    context, draft = pending(Ambiguity(reason=reason))
    assert interpret(context, draft=draft).mode == "CLARIFY"
    assert resolve_independent_after_clarification(context, draft) is None


def test_other_active_state_and_new_ambiguities_remain_protected():
    context, draft = pending(with_entity=True)
    assert resolve_independent_after_clarification(context, draft) is None
    context, draft = pending()
    assert (
        resolve_independent_after_clarification(
            context, draft.model_copy(update={"ambiguities": (Ambiguity(reason="unresolved_intent"),)})
        )
        is None
    )
    assert (
        resolve_independent_after_clarification(
            context,
            draft.model_copy(update={"navigation": draft.navigation.model_copy(update={"routes": ()})}),
        )
        is None
    )


def test_runtime_requires_receipt_before_using_new_decision(monkeypatch, tmp_path):
    context, draft = pending()
    run_id = uuid4()
    raw = '{"frozen":"provider reply"}'
    monkeypatch.setattr(settings(), "interpretation_independent_after_clarification", False)
    monkeypatch.setattr("citeweave.conversation_runtime.ROOT", tmp_path)
    assert apply_independent_after_clarification(context, draft, run_id=run_id, raw=raw) is draft
    monkeypatch.setattr(settings(), "interpretation_independent_after_clarification", True)
    converted = apply_independent_after_clarification(context, draft, run_id=run_id, raw=raw)
    path = tmp_path / ".runtime/interpretation-operations" / REVISION / str(run_id) / "receipt.json"
    receipt = json.loads(path.read_bytes())
    assert receipt["original_response_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert receipt["original_draft"] == draft.model_dump(mode="json")
    assert receipt["effective_draft"] == converted.model_dump(mode="json")
    with pytest.raises(CoreConflict, match="interpretation_operation_receipt_unavailable"):
        apply_independent_after_clarification(context, draft, run_id=run_id, raw=raw)
