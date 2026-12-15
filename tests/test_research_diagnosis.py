"""Diagnostic boundaries and authored falsy-value controls, not model scores."""

import json

import pytest
from test_state_restoration import retired_case

from benchmarks.research_diagnosis import objects, present, require_checkout
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.history_relevance import CandidateHistory, resolve_response


def test_actual_writer_projection_has_two_distinct_json_authorities():
    intent = dict(authority="contextual_intent_not_evidence", original_question="complete question")
    pack = dict(evidence=[dict(label="E1", text="source condition")])
    assert objects(json.dumps(intent) + "\n" + json.dumps(pack)) == [intent, pack]
    with pytest.raises(json.JSONDecodeError):
        objects(json.dumps(intent) + "\nnot captured")


def test_group_presence_requires_every_condition_and_is_not_an_answer_score():
    group = dict(needles=["no further tasks", "after a child fails"])
    assert not present(group, ["no further tasks"])
    assert present(group, ["No  further tasks", "after a child fails"])


def test_shared_environment_cannot_silently_use_another_checkout(monkeypatch, tmp_path):
    import importlib

    module = importlib.import_module("citeweave.settings")
    monkeypatch.setattr(module, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="wrong_citeweave_checkout"):
        require_checkout()


@pytest.mark.parametrize("value", ["Canary enabled=False", "Canary retries=0", "Canary cache=disabled"])
@pytest.mark.parametrize("withdrawal", [False, True])
def test_falsy_value_restores_original_key_only_with_valid_lifecycle(
    monkeypatch, tmp_path, value, withdrawal
):
    context, candidates, navigation, item, raw = retired_case(monkeypatch, tmp_path, withdrawal=withdrawal)
    # Authored fixture transformation across every provenance-bearing field;
    # never edit a historical native response or count this as model selection.
    context = InterpretationInput.model_validate_json(context.model_dump_json().replace(item.value, value))
    candidates = CandidateHistory.model_validate_json(candidates.model_dump_json().replace(item.value, value))

    def resolve():
        from uuid import uuid4

        final, draft, _ = resolve_response(
            json.dumps(raw), context=context, candidates=candidates, navigation=navigation, run_id=uuid4()
        )
        return interpret(final, draft=draft)

    if withdrawal:
        with pytest.raises(CoreConflict, match="unavailable_target"):
            resolve()
    else:
        result = resolve()
        assert result.delta.put[0].key == item.key
        assert result.delta.put[0].value == value
        assert result.selected_query == context.request.question + "\n" + value
