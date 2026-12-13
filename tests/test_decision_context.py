"""Representation safeguards, not autonomous-model or answer-quality evidence."""

import copy
import json

import pytest
from test_state_restoration import retired_case

import citeweave.history_relevance as relevance
from citeweave.conversation_contract import CoreConflict
from citeweave.decision_context import DECISION_INSTRUCTIONS, decision_first_messages
from citeweave.settings import ROOT, settings


@pytest.mark.parametrize("withdrawal", [False, True])
def test_default_wire_and_all_state_capabilities_survive_organization(monkeypatch, tmp_path, withdrawal):
    context, candidates, navigation, _, _ = retired_case(monkeypatch, tmp_path, withdrawal=withdrawal)
    monkeypatch.setattr(relevance, "ROOT", ROOT)
    legacy = relevance.candidate_messages(context, candidates, navigation=navigation)
    before = copy.deepcopy(legacy)
    monkeypatch.setattr(settings(), "interpretation_context_profile", "decision-first-v1")
    organized = relevance.candidate_messages(context, candidates, navigation=navigation)
    assert organized[0]["content"] == legacy[0]["content"] + "\n\n" + DECISION_INSTRUCTIONS
    assert json.loads(organized[1]["content"]) == json.loads(legacy[1]["content"])
    assert legacy == before
    keys = list(json.loads(organized[1]["content"]))
    assert keys.index("effective_state_status") < keys.index("candidate_history")
    assert keys[-1] == "output_schema"
    # Turning off the opt-in returns the exact old bytes, not just equivalent JSON.
    monkeypatch.setattr(settings(), "interpretation_context_profile", "legacy-v1")
    assert relevance.candidate_messages(context, candidates, navigation=navigation) == legacy


def test_unknown_fields_conflicting_values_and_unavailable_facts_are_not_filtered():
    value = dict(
        output_schema={"const": "unchanged"},
        candidate_history=[{"value": True}, {"value": False}],
        unavailable_historical_state_facts=[{"value": "withdrawn"}],
        effective_state_status={"active_ids": [], "restoration_ids": []},
        state_restoration_catalogue=[],
        question="A complete question",
        future_field={"arbitrary": [None, False, 3]},
    )
    messages = [{"role": "system", "content": "original"}, {"role": "user", "content": json.dumps(value)}]
    assert json.loads(decision_first_messages(messages)[1]["content"]) == value


def test_incompatible_input_is_rejected_before_dispatch():
    with pytest.raises(CoreConflict, match="requires_lifecycle_input"):
        decision_first_messages([{"role": "system", "content": "x"}, {"role": "user", "content": "{}"}])
