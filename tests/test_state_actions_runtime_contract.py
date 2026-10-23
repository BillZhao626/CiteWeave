"""Integrated wire-to-verified-operation checks; no Provider or protocol Gold."""

import copy
import json
from uuid import uuid4

import pytest
from test_state_actions import setup
from test_state_fact_writes import draft_wire
from test_state_fact_writes import setup as fresh_context

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_interpretation import interpret
from citeweave.conversation_runtime import apply_active_choice
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import settings


def test_actual_wire_path_preserves_corrected_object_as_operation_not_inherited_fact(monkeypatch, tmp_path):
    import citeweave.conversation_runtime as runtime

    context, candidates, _, raw, navigation, entities, pending = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_active_choice", True)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    original = copy.deepcopy(raw)
    messages = candidate_messages(context, candidates, navigation=navigation)
    offered = json.loads(messages[1]["content"])
    assert "state_actions" in offered["output_schema"]["required"]
    assert offered["state_action_contract"] in messages[0]["content"]
    actual_raw = json.dumps(raw)
    final, draft, _ = resolve_response(
        actual_raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    assert interpret(final, draft=draft).mode == "CLARIFY"
    effective = apply_active_choice(final, draft, run_id=uuid4(), raw=actual_raw)
    result = interpret(final, draft=effective)
    assert result.mode == "USE_REWRITE"
    assert result.delta.signals.entities == ("Device A",)
    assert result.delta.signals.constraints == ("RFC 9000",)
    assert set(result.delta.deactivate) == {entities[1].id, pending.id}
    assert not any(f.state_item_id == entities[1].id for f in result.facts)
    assert raw == original


def test_actions_do_not_invent_a_missing_selected_source(monkeypatch):
    context, candidates, _, raw, navigation, *_ = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    raw["relevant_sources"] = []
    with pytest.raises(CoreConflict, match="interpretation_relevance_origin_conflict"):
        resolve_response(
            json.dumps(raw), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
        )


def test_new_empty_actions_keep_current_writes_identical_and_disabled_messages_exact(monkeypatch):
    context, candidates, navigation = fresh_context(monkeypatch)
    raw = draft_wire(
        context,
        facts=[dict(kind="entity", value="Device A", origin=dict(type="current", occurrence=0))],
        put=[dict(fact_index=0, key="device")],
    )
    original_messages = candidate_messages(context, candidates, navigation=navigation)
    final, draft, _ = resolve_response(
        raw, context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    expected = interpret(final, draft=draft)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    wire = dict(json.loads(raw), state_actions=[])
    final, draft, _ = resolve_response(
        json.dumps(wire), context=context, candidates=candidates, run_id=uuid4(), navigation=navigation
    )
    assert interpret(final, draft=draft) == expected
    monkeypatch.setattr(settings(), "interpretation_state_actions", False)
    assert candidate_messages(context, candidates, navigation=navigation) == original_messages
