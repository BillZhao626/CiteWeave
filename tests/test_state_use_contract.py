"""Authored role declarations, not edited real outputs or product quality."""

import copy
import json
from uuid import uuid4

import pytest
from test_conversation_interpretation import publish_local
from test_state_fact_writes import current
from test_state_replacements import replacement_case

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import ROOT, settings


def use_case(monkeypatch, tmp_path):
    context, candidates, navigation, item, value, _ = replacement_case(monkeypatch, tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_use_profile", "exclusive-v1")
    action = value.pop("state_actions")[0]
    del action["action"]
    value["state_uses"] = [dict(action, use="replace_target")]
    value["dependency"] = "none"
    return context, candidates, navigation, item, value


def resolve(values):
    context, candidates, navigation, _, value = values
    final, draft, _ = resolve_response(
        json.dumps(value), context=context, candidates=candidates, navigation=navigation, run_id=uuid4()
    )
    return final, draft, interpret(final, draft=draft)


def test_identity_only_target_does_not_become_inherited_old_fact(monkeypatch, tmp_path):
    values = use_case(monkeypatch, tmp_path)
    before = copy.deepcopy(values[4])
    final, draft, decision = resolve(values)
    assert values[4] == before
    assert decision.selected_query == values[0].request.question
    assert decision.delta.put[0].key == values[3].key
    assert decision.delta.put[0].replaces == (values[3].id,)
    assert decision.delta.put[0].value == "Probe A to mode Y"
    assert all(f.value != values[3].value for f in draft.facts)
    after = publish_local(final, decision)
    assert not next(e for e in after.state.entries if e.item.id == values[3].id).active


@pytest.mark.parametrize("origin", ["state", "history"])
def test_replacement_plus_old_factual_inheritance_remains_a_conflict(monkeypatch, tmp_path, origin):
    context, candidates, navigation, item, value = use_case(monkeypatch, tmp_path)
    old_origin = dict(type=origin, source=context.previous.state.source.model_dump(mode="json"))
    if origin == "state":
        old_origin["state_item_id"] = str(item.id)
    value["facts"] = [dict(kind=item.kind, value=item.value, origin=old_origin)]
    before = copy.deepcopy(value)
    with pytest.raises(CoreConflict, match="direct_state_fact_forbidden"):
        resolve((context, candidates, navigation, item, value))
    assert value == before


def test_inherit_and_replace_same_id_cannot_be_resolved_by_order(monkeypatch, tmp_path):
    values = use_case(monkeypatch, tmp_path)
    values[4]["state_uses"].append(
        dict(item_id=str(values[3].id), use="inherit_value", mention=dict(quote="Probe A", occurrence=0))
    )
    with pytest.raises(CoreConflict, match="conflicting_roles"):
        resolve(values)


@pytest.mark.parametrize("location", ["references", "ambiguities"])
def test_conflict_hidden_in_reference_or_ambiguity_candidate_is_not_dropped(monkeypatch, tmp_path, location):
    values = use_case(monkeypatch, tmp_path)
    context, _, _, item, value = values
    fact = dict(
        kind=item.kind,
        value=item.value,
        origin=dict(
            type="state",
            state_item_id=str(item.id),
            source=context.previous.state.source.model_dump(mode="json"),
        ),
    )
    entry = dict(mention=dict(quote="Probe A", occurrence=0), candidates=[fact])
    if location == "ambiguities":
        entry["reason"] = "multiple_candidates"
    value[location] = [entry]
    with pytest.raises(CoreConflict, match="withdrawn_binding"):
        resolve(values)


def test_inheritance_and_invalidation_have_distinct_queries_and_deltas(monkeypatch, tmp_path):
    values = list(use_case(monkeypatch, tmp_path))
    context, _, _, item, value = values
    question = "How does Probe A behave?"
    values[0] = context.model_copy(
        update={"request": context.request.model_copy(update={"question": question})}
    )
    value["turn_task"] = current(question, "task")
    value["dependency"] = "required"
    value["state_uses"] = [
        dict(item_id=str(item.id), use="inherit_value", mention=dict(quote="Probe A", occurrence=0))
    ]
    _, _, inherited = resolve(values)
    assert inherited.selected_query == question + "\n" + item.value
    assert not inherited.delta.put and not inherited.delta.deactivate
    question = "Withdraw the Probe A setting. Explain receiver behavior."
    values[0] = context.model_copy(
        update={"request": context.request.model_copy(update={"question": question})}
    )
    value["turn_task"] = current(question, "task")
    value["dependency"] = "none"
    value["state_uses"] = [
        dict(
            item_id=str(item.id),
            use="invalidate_target",
            mention=dict(quote="Withdraw the Probe A setting", occurrence=0),
        )
    ]
    final, _, invalidated = resolve(values)
    assert invalidated.selected_query == question and not invalidated.delta.put
    assert invalidated.delta.deactivate == (item.id,)
    assert not any(e.active for e in publish_local(final, invalidated).state.entries)


def test_old_response_is_not_inferred_into_new_version(monkeypatch, tmp_path):
    values = list(use_case(monkeypatch, tmp_path))
    action = values[4].pop("state_uses")[0]
    del action["use"]
    values[4]["state_actions"] = [dict(action, action="replace")]
    with pytest.raises(CoreConflict, match="explicit_versioned_interface"):
        resolve(values)


@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing_source", "source_not_selected"),
        ("invented_target", "unavailable_target"),
        ("direct_replacement_put", "direct_write_namespace"),
    ],
)
def test_explicit_role_never_supplies_missing_authority(monkeypatch, tmp_path, fault, code):
    values = use_case(monkeypatch, tmp_path)
    if fault == "missing_source":
        values[4]["relevant_sources"] = []
    elif fault == "invented_target":
        values[4]["state_uses"][0]["item_id"] = str(uuid4())
    elif fault == "direct_replacement_put":
        values[4]["facts"] = [current("Probe A to mode Y", "constraint")]
        values[4]["put"] = [dict(fact_index=0, key=values[3].key, replaces=[str(values[3].id)])]
    with pytest.raises(CoreConflict, match=code):
        resolve(values)


def test_schema_and_input_distinguish_identity_and_inheritance(monkeypatch, tmp_path):
    context, candidates, navigation, _, _ = use_case(monkeypatch, tmp_path)
    import citeweave.history_relevance as relevance

    monkeypatch.setattr(relevance, "ROOT", ROOT)
    wire = json.loads(candidate_messages(context, candidates, navigation=navigation)[1]["content"])
    schema = wire["output_schema"]
    assert "state_actions" not in schema["properties"]
    assert "state_uses" in schema["required"]
    assert wire["state_use_roles"]["identity_only"] == ["replace_target", "invalidate_target"]
    assert wire["state_use_roles"]["factual_inheritance"] == ["inherit_value"]
    assert "state_actions" not in wire["memory_lifecycle_contract"]


def test_new_version_cannot_silently_run_without_its_adapter(monkeypatch, tmp_path):
    values = use_case(monkeypatch, tmp_path)
    monkeypatch.setattr(settings(), "interpretation_state_replacements", False)
    with pytest.raises(CoreConflict, match="requires_replacement_profile"):
        resolve(values)
