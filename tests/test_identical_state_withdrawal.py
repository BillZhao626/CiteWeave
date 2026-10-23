"""One validated withdrawal represented twice is not two state changes."""

import copy
import json
from hashlib import sha256
from uuid import uuid4

import pytest
from test_state_actions import materialize, resolve, setup

from citeweave.conversation_contract import CoreConflict
from citeweave.history_relevance import resolve_response
from citeweave.settings import settings
from citeweave.state_actions import materialize_state_actions


def duplicate(raw):
    action = raw["state_actions"][1]
    raw["corrections"] = [dict(item_id=action["item_id"], mention=copy.deepcopy(action["mention"]))]


def test_exact_duplicate_preserves_original_facts_and_correction_and_same_decision(monkeypatch):
    context, candidates, payload, raw, navigation, *_ = setup(monkeypatch)
    expected = materialize(raw, context, payload)
    duplicate(raw)
    original = copy.deepcopy(raw)
    audit = []
    out = materialize_state_actions(
        json.dumps(raw), context=context, payload=payload, enabled=True, audit=audit
    )
    assert json.loads(out) == json.loads(expected)
    assert raw == original
    assert len(audit) == 1 and audit[0]["original_correction_preserved"] is True
    assert resolve(out, context, candidates, navigation)[2].mode == "CLARIFY"


def test_duplicate_withdraw_does_not_erase_a_contradictory_retained_fact(monkeypatch):
    context, _, payload, raw, _, entities, *_ = setup(monkeypatch)
    duplicate(raw)
    entry = next(e for e in payload.working_state if e.item.id == entities[1].id)
    raw["facts"].append(
        dict(
            kind="entity",
            value=entry.item.value,
            origin=dict(
                type="state",
                source=entry.introduced_by.model_dump(mode="json"),
                state_item_id=str(entry.item.id),
            ),
        )
    )
    with pytest.raises(CoreConflict, match="state_actions_withdrawn_binding"):
        materialize(raw, context, payload)


def test_product_conversion_requires_durable_original_bound_receipt(monkeypatch, tmp_path):
    import citeweave.history_relevance as module

    context, candidates, _, raw, navigation, *_ = setup(monkeypatch)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    duplicate(raw)
    original = json.dumps(raw)
    run = uuid4()
    resolve_response(original, context=context, candidates=candidates, run_id=run, navigation=navigation)
    value = json.loads(
        (
            tmp_path / ".runtime/interpretation-state-action-representations" / str(run) / "receipt.json"
        ).read_text()
    )
    assert value["provider_response_sha256"] == sha256(original.encode()).hexdigest()
    assert value["revision"] == "identical-state-withdrawal-v1"
    assert len(value["repairs"]) == 1
    with pytest.raises(CoreConflict, match="state_action_receipt_unavailable"):
        resolve_response(original, context=context, candidates=candidates, run_id=run, navigation=navigation)


def test_different_mentions_are_not_chosen_or_dropped(monkeypatch):
    context, _, payload, raw, *_ = setup(monkeypatch)
    duplicate(raw)
    raw["corrections"][0]["mention"]["quote"] = "Device B"
    with pytest.raises(CoreConflict, match="state_actions_legacy_correction_conflict"):
        materialize(raw, context, payload)


def test_same_id_cannot_be_both_legacy_withdraw_and_retain(monkeypatch):
    context, _, payload, raw, *_ = setup(monkeypatch)
    duplicate(raw)
    raw["state_actions"][1]["action"] = "retain"
    with pytest.raises(CoreConflict, match="state_actions_legacy_correction_conflict"):
        materialize(raw, context, payload)
