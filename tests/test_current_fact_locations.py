"""Unique current-literal positioning only; no Provider calls or answer fixtures."""

import copy
import json
from uuid import uuid4

import pytest
from test_history_relevance import candidate_context

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.current_fact_locations import normalize_current_fact_locations
from citeweave.interpretation_format import quote_span
from citeweave.state_fact_writes import materialize_state_writes


def wire(value="RFC 9293", occurrence=1):
    return {
        "facts": [
            {"kind": "document", "value": value, "origin": {"type": "current", "occurrence": occurrence}}
        ],
        "put": [{"fact_index": 0, "key": "allowed_document"}],
        "state_actions": [],
    }


def test_observed_ordinal_one_to_zero_has_exact_audit_and_no_other_edits():
    question = "Keep current Device A and use standard 1."
    value = wire("standard 1")
    raw = json.dumps(value)
    effective, audits = normalize_current_fact_locations(raw, question, enabled=True)
    expected = copy.deepcopy(value)
    expected["facts"][0]["origin"]["occurrence"] = 0
    assert json.loads(effective) == expected and json.loads(raw) == value
    assert len(audits) == 1
    audit = audits[0]
    assert audit.path == "/facts/0/origin/occurrence"
    assert audit.original_occurrence == 1 and audit.effective_occurrence == 0
    assert audit.value == "standard 1" and audit.kind == "document"
    assert question[audit.current_span.start : audit.current_span.end] == "standard 1"


def test_disabled_mode_returns_exact_invalid_raw_without_parse():
    raw = "not even json"
    effective, audits = normalize_current_fact_locations(raw, "question")
    assert effective is raw and audits == ()


@pytest.mark.parametrize(
    "value,question,occurrence",
    [
        ("A", "A", 0),
        ("A", "A A", 1),
        ("A", "A A", 2),
        ("aa", "aaa", 1),
        ("aa", "aaa", 2),
        ("absent", "current question", 1),
        ("A", "A", 2),
        ("A", "A", 999999),
    ],
)
def test_other_ordinals_missing_text_and_multiple_overlapping_locations_are_not_rewritten(
    value, question, occurrence
):
    raw = json.dumps(wire(value, occurrence))
    effective, audits = normalize_current_fact_locations(raw, question, enabled=True)
    assert effective is raw and audits == ()


@pytest.mark.parametrize("occurrence", [-1, True, False, "1", 1.0, None])
def test_invalid_ordinal_types_are_rejected_not_normalized(occurrence):
    with pytest.raises(CoreConflict, match="current_fact_location_schema"):
        normalize_current_fact_locations(json.dumps(wire(occurrence=occurrence)), "RFC 9293", enabled=True)


@pytest.mark.parametrize("index", [True, -1, "0", 0.0, 1])
def test_only_a_valid_original_declared_fact_index_can_enable_normalization(index):
    value = wire()
    value["put"][0]["fact_index"] = index
    with pytest.raises(CoreConflict, match="current_fact_location_schema"):
        normalize_current_fact_locations(json.dumps(value), "RFC 9293", enabled=True)


def test_no_put_does_not_touch_unreferenced_current_facts_or_other_mentions():
    value = wire()
    value.update(
        put=[],
        turn_task=copy.deepcopy(value["facts"][0]),
        references=[{"candidates": copy.deepcopy(value["facts"])}],
        ambiguities=[{"candidates": copy.deepcopy(value["facts"])}],
        corrections=[{"mention": {"quote": "RFC 9293", "occurrence": 1}}],
        state_actions=[{"mention": {"quote": "RFC 9293", "occurrence": 1}}],
    )
    raw = json.dumps(value)
    assert normalize_current_fact_locations(raw, "RFC 9293", enabled=True) == (raw, ())


def test_v2_recovers_unwritten_unique_current_fact_without_creating_a_state_write():
    # Shape observed in the real fact-return failure; the version fact was not put.
    value = wire("TCP零窗口探测", 0)
    value["facts"].append(
        {"kind": "version", "value": "RFC 9293", "origin": {"type": "current", "occurrence": 1}}
    )
    question = "请将“TCP零窗口探测”记为本会话主题，后续只用RFC 9293。"
    raw = json.dumps(value, ensure_ascii=False)
    effective, audits = normalize_current_fact_locations(raw, question, enabled=True, include_unwritten=True)
    expected = copy.deepcopy(value)
    expected["facts"][1]["origin"]["occurrence"] = 0
    assert json.loads(effective) == expected
    assert json.loads(raw) == value and json.loads(effective)["put"] == value["put"]
    assert len(audits) == 1 and audits[0].revision == "unique-current-fact-location-v2"
    assert audits[0].path == "/facts/1/origin/occurrence"
    with pytest.raises(CoreConflict, match="format_quote_occurrence"):
        quote_span(question, "RFC 9293", 1)


@pytest.mark.parametrize("question", ["RFC 9293 RFC 9293", "No such source"])
def test_v2_does_not_guess_between_repeated_or_absent_unwritten_facts(question):
    value = wire()
    value["put"] = []
    raw = json.dumps(value)
    assert normalize_current_fact_locations(raw, question, enabled=True, include_unwritten=True) == (raw, ())


def test_referenced_current_fact_does_not_change_unreferenced_current_fact():
    value = wire()
    value["facts"].append(copy.deepcopy(value["facts"][0]))
    raw = json.dumps(value)
    effective, audit = normalize_current_fact_locations(raw, "RFC 9293", enabled=True)
    assert json.loads(effective)["facts"][1] == value["facts"][1]
    assert len(audit) == 1


@pytest.mark.parametrize("origin", ["history", "state"])
def test_history_and_state_fact_identities_are_never_rewritten(origin):
    value = wire()
    value["facts"][0]["origin"] = {
        "type": origin,
        "source": {"acceptance_id": str(uuid4()), "turn_id": str(uuid4())},
    }
    if origin == "state":
        value["facts"][0]["origin"]["state_item_id"] = str(uuid4())
    raw = json.dumps(value)
    assert normalize_current_fact_locations(raw, "RFC 9293", enabled=True) == (raw, ())


def test_duplicate_keys_cannot_hide_current_ordinal_or_original_write():
    raw = json.dumps(wire())[:-1] + ',"put":[]}'
    with pytest.raises(CoreConflict, match="current_fact_location_duplicate_key"):
        normalize_current_fact_locations(raw, "RFC 9293", enabled=True)


def test_duplicate_valid_write_indices_have_one_audit_but_are_not_removed():
    value = wire()
    value["put"].append(copy.deepcopy(value["put"][0]))
    effective, audit = normalize_current_fact_locations(json.dumps(value), "RFC 9293", enabled=True)
    assert len(audit) == 1 and json.loads(effective)["put"] == value["put"]


def test_original_quote_guard_is_unchanged_and_validated_write_still_uses_actual_value():
    question = "Use standard 1 for this session."
    context, candidates = candidate_context(Scope(kb_id=uuid4(), version_ids=(uuid4(),)), question=question)
    payload = candidates.validate_for(context)
    raw = json.dumps(wire("standard 1"))
    with pytest.raises(CoreConflict, match="state_write_reference|format_quote_occurrence"):
        materialize_state_writes(raw, context=context, payload=payload)
    effective, audit = normalize_current_fact_locations(raw, question, enabled=True)
    result = json.loads(materialize_state_writes(effective, context=context, payload=payload))
    assert result["put"][0]["value"] == "standard 1" and len(audit) == 1
    with pytest.raises(CoreConflict, match="format_quote_occurrence"):
        quote_span(question, "standard 1", 1)


@pytest.mark.parametrize("occurrence,question", [(2, "standard 1"), (1, "other text")])
def test_unrecovered_missing_location_still_fails_existing_state_write_guard(occurrence, question):
    context, candidates = candidate_context(Scope(kb_id=uuid4(), version_ids=(uuid4(),)), question=question)
    raw = json.dumps(wire("standard 1", occurrence))
    effective, audit = normalize_current_fact_locations(raw, question, enabled=True)
    assert effective is raw and audit == ()
    with pytest.raises(CoreConflict, match="state_write_reference|format_quote_occurrence"):
        materialize_state_writes(effective, context=context, payload=candidates.validate_for(context))
