"""Audited unique-location recovery still passes through the original core."""

import json
from hashlib import sha256
from uuid import uuid4

import pytest
from test_state_fact_writes import current, draft_wire, setup

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import resolve_response
from citeweave.settings import settings


def scenario(monkeypatch, tmp_path, *, question="Remember Device A"):
    import citeweave.history_relevance as relevance

    context, candidates, navigation = setup(monkeypatch, question=question)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    fact = current("Device A")
    fact["origin"]["occurrence"] = 1
    value = json.loads(draft_wire(context, facts=[fact], put=[dict(fact_index=0, key="device")]))
    value["state_actions"] = []
    return context, candidates, navigation, json.dumps(value), uuid4()


def resolve(values):
    context, candidates, navigation, raw, run_id = values
    return resolve_response(raw, context=context, candidates=candidates, navigation=navigation, run_id=run_id)


def test_unique_written_fact_recovers_exact_span_with_mandatory_original_hash(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path)
    context, _, _, original, run_id = values
    final, draft, _ = resolve(values)
    decision = interpret(final, draft=draft)
    assert decision.mode == "USE_ORIGINAL"
    assert decision.delta.put[0].value == "Device A"
    span = draft.facts[0].span
    assert context.request.question[span.start : span.end] == "Device A"
    receipt = json.loads(
        (tmp_path / ".runtime/interpretation-location-operations" / str(run_id) / "receipt.json").read_text()
    )
    assert receipt["provider_response_sha256"] == sha256(original.encode("utf8")).hexdigest()
    assert receipt["conversion_input_sha256"] != receipt["conversion_output_sha256"]
    assert len(receipt["repairs"]) == 1
    assert json.loads(original)["facts"][0]["origin"]["occurrence"] == 1


def test_multiple_occurrences_are_not_reinterpreted(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path, question="Remember Device A and Device A")
    final, draft, _ = resolve(values)
    assert draft.facts[0].span.start == values[0].request.question.rindex("Device A")
    assert interpret(final, draft=draft).delta.put[0].value == "Device A"
    assert not (tmp_path / ".runtime/interpretation-location-operations").exists()


def test_conversion_without_durable_proof_cannot_be_accepted(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path)
    blocked = tmp_path / ".runtime/interpretation-location-operations"
    blocked.parent.mkdir()
    blocked.write_text("not a directory")
    with pytest.raises(CoreConflict, match="interpretation_location_receipt_unavailable"):
        resolve(values)


def test_same_occurrence_remains_strict_with_actions_off(monkeypatch, tmp_path):
    values = list(scenario(monkeypatch, tmp_path))
    monkeypatch.setattr(settings(), "interpretation_state_actions", False)
    value = json.loads(values[3])
    del value["state_actions"]
    values[3] = json.dumps(value)
    with pytest.raises(CoreConflict, match="interpretation_state_write_reference"):
        resolve(values)
    assert not (tmp_path / ".runtime/interpretation-location-operations").exists()
