"""Authored replacement wires and original guards; no real-model quality claim."""

import copy
import json
from uuid import uuid4

import pytest
from test_conversation_interpretation import publish_local
from test_memory_lifecycle import scenario
from test_state_fact_writes import current

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import ROOT, settings
from citeweave.state_replacements import REVISION, expand_replacements


def replacement_case(monkeypatch, tmp_path):
    values = scenario(monkeypatch, tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_actions", True)
    monkeypatch.setattr(settings(), "interpretation_state_replacements", True)
    import citeweave.history_relevance as relevance

    monkeypatch.setattr(relevance, "ROOT", tmp_path)
    context, candidates, navigation, item, legacy = values
    value = copy.deepcopy(legacy)
    value.update(
        facts=[],
        put=[],
        corrections=[],
        state_actions=[
            dict(
                item_id=str(item.id),
                action="replace",
                mention=legacy["corrections"][0]["mention"],
                replacement=dict(quote="Probe A to mode Y", occurrence=0),
            )
        ],
    )
    return context, candidates, navigation, item, value, legacy


def resolve(values, *, run_id=None):
    context, candidates, navigation, _, value, _ = values
    return resolve_response(
        json.dumps(value),
        context=context,
        candidates=candidates,
        navigation=navigation,
        run_id=run_id or uuid4(),
    )


def test_one_operation_keeps_key_origin_correction_and_atomic_reducer(monkeypatch, tmp_path):
    values = replacement_case(monkeypatch, tmp_path)
    original = copy.deepcopy(values[4])
    run_id = uuid4()
    final, draft, _ = resolve(values, run_id=run_id)
    decision = interpret(final, draft=draft)
    assert decision.selected_query == values[0].request.question
    assert draft.dependency == "none"  # Existing identity-only control, not old value inheritance.
    assert decision.delta.put[0].key == values[3].key
    assert decision.delta.put[0].replaces == (values[3].id,)
    assert decision.delta.put[0].value == "Probe A to mode Y"
    assert values[4] == original
    after = publish_local(final, decision)
    assert not next(e for e in after.state.entries if e.item.id == values[3].id).active
    new = next(e for e in after.state.entries if e.item.id == decision.delta.put[0].id)
    assert new.active and new.introduced_by == after.state.source
    assert new.item.key == values[3].key
    receipt = json.loads(
        (
            tmp_path / ".runtime/interpretation-state-action-representations" / str(run_id) / "receipt.json"
        ).read_bytes()
    )
    assert receipt["revision"] == REVISION
    assert receipt["authority"] == "representation_conversion_not_fact_or_state_acceptance"
    assert receipt["repairs"][0]["original_model_reply_preserved"]
    # A second distinct evaluation receives the same turn-scoped proposed ID.
    again = resolve(values)
    assert interpret(again[0], draft=again[1]).delta.put == decision.delta.put


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("invented_literal", "format_quote_occurrence"),
        ("invented_target", "unavailable_target"),
        ("duplicate_target", "duplicate_identity"),
        ("legacy_correction", "exclusive_correction_interface"),
        ("legacy_replacement_write", "original_write_namespace"),
        ("future_fact_index", "original_write_namespace"),
        ("missing_source", "source_not_selected"),
        ("old_value_binding", "withdrawn_binding"),
    ],
)
def test_invalid_outputs_are_rejected_not_repaired(monkeypatch, tmp_path, fault, expected):
    values = replacement_case(monkeypatch, tmp_path)
    context, _, _, item, value, legacy = values
    if fault == "invented_literal":
        value["state_actions"][0]["replacement"]["quote"] = "a paraphrased setting"
    elif fault == "invented_target":
        value["state_actions"][0]["item_id"] = str(uuid4())
    elif fault == "duplicate_target":
        value["state_actions"].append(copy.deepcopy(value["state_actions"][0]))
    elif fault == "legacy_correction":
        value["corrections"] = legacy["corrections"]
    elif fault == "legacy_replacement_write":
        value["facts"] = [current("Probe A to mode Y", "constraint")]
        value["put"] = [dict(fact_index=0, key=item.key, replaces=[str(item.id)])]
    elif fault == "future_fact_index":
        value["put"] = [dict(fact_index=0, key="unrelated")]
    elif fault == "missing_source":
        value["relevant_sources"] = []
    elif fault == "old_value_binding":
        value["facts"] = [
            dict(
                kind=item.kind,
                value=item.value,
                origin=dict(
                    type="state",
                    state_item_id=str(item.id),
                    source=context.previous.state.source.model_dump(mode="json"),
                ),
            )
        ]
    before = copy.deepcopy(value)
    with pytest.raises(CoreConflict, match=expected):
        resolve(values)
    assert value == before


def test_two_conflicting_interfaces_from_old_failure_stay_rejected(monkeypatch, tmp_path):
    values = list(replacement_case(monkeypatch, tmp_path))
    values[4] = copy.deepcopy(values[5])
    values[4]["state_actions"] = [
        dict(item_id=str(values[3].id), action="withdraw", mention=dict(quote="mode Y", occurrence=0))
    ]
    with pytest.raises(CoreConflict, match="legacy_correction_conflict"):
        resolve(values)


def test_disabled_profile_keeps_legacy_decision_identical(monkeypatch, tmp_path):
    values = list(replacement_case(monkeypatch, tmp_path))
    values[4] = copy.deepcopy(values[5])
    values[4]["state_actions"] = []
    first = resolve(values)
    monkeypatch.setattr(settings(), "interpretation_state_replacements", False)
    second = resolve(values)
    assert interpret(first[0], draft=first[1]) == interpret(second[0], draft=second[1])


def test_no_new_operation_preserves_exact_old_wire_bytes(monkeypatch, tmp_path):
    context, candidates, _, _, value, _ = replacement_case(monkeypatch, tmp_path)
    value["state_actions"] = []
    del value["corrections"]
    raw = json.dumps(value, ensure_ascii=False, indent=2)
    assert (
        expand_replacements(
            raw, context=context, payload=candidates.validate_for(context), original_raw=raw, audit=[]
        )
        == raw
    )


def test_original_index_space_cannot_reference_application_added_fact(monkeypatch, tmp_path):
    context, candidates, _, _, value, _ = replacement_case(monkeypatch, tmp_path)
    value["put"] = [dict(fact_index=0, key="other-setting")]
    with pytest.raises(CoreConflict, match="original_write_namespace"):
        expand_replacements(
            json.dumps(value),
            context=context,
            payload=candidates.validate_for(context),
            original_raw=json.dumps(value),
            audit=[],
        )


def test_profile_requires_all_existing_lifecycle_interfaces(monkeypatch, tmp_path):
    values = replacement_case(monkeypatch, tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_writes", False)
    with pytest.raises(CoreConflict, match="requires_lifecycle_interfaces"):
        resolve(values)


def test_offered_schema_uses_one_replacement_interface_and_original_ids(monkeypatch, tmp_path):
    context, candidates, navigation, item, _, _ = replacement_case(monkeypatch, tmp_path)
    import citeweave.history_relevance as relevance

    monkeypatch.setattr(relevance, "ROOT", ROOT)
    messages = candidate_messages(context, candidates, navigation=navigation)
    offered = json.loads(messages[1]["content"])
    schema = offered["output_schema"]
    assert schema["properties"]["corrections"]["maxItems"] == 0
    assert "corrections" in schema["required"]
    assert schema["properties"]["put"]["items"]["properties"]["replaces"]["maxItems"] == 0
    replacement = schema["properties"]["state_actions"]["items"]["oneOf"][1]
    assert replacement["properties"]["item_id"]["enum"] == [str(item.id)]
    assert replacement["additionalProperties"] is False
    assert "under the SAME key with replaces=" not in offered["memory_lifecycle_contract"]
    assert offered["memory_lifecycle_revision"] == REVISION
    assert offered["state_action_contract"] in messages[0]["content"]
