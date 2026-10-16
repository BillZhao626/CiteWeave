import copy
import json
from uuid import uuid4

import pytest

from citeweave.evaluation.foundation.recovery_intent import reuse_single_intent


def inputs():
    question = "Compare ceramic and steel at 300 C."
    scope = dict(kb_id=str(uuid4()), version_ids=[str(uuid4())])
    baseline = dict(
        accepted=True,
        input=dict(model_input=dict(history=[])),
        turns=[
            dict(expected_head=None, readback=dict(turn=dict(request=dict(question=question, scope=scope))))
        ],
    )
    intent = dict(
        original_question=question,
        validated_query=question,
        history=[],
        working_state=[],
        interpretation=dict(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
    )
    generation = dict(messages=[{}, dict(content=json.dumps(intent))])
    wire = dict(
        topic_relation="shift",
        dependency="none",
        relevant_sources=[],
        facts=[],
        turn_task=dict(kind="task", value=question, origin=dict(type="current", occurrence=0)),
    )
    return baseline, generation, wire, question, scope


def test_reuse_preserves_real_typed_current_task_and_records_missing_new_call():
    baseline, generation, wire, question, scope = inputs()
    draft, receipt = reuse_single_intent(baseline, generation, json.dumps(wire), question, scope)
    assert draft.turn_task.value == question and draft.turn_task.span.end == len(question)
    assert receipt["new_interpretation_provider_calls"] == 0
    assert receipt["human_reviewed"] is receipt["gold_used"] is False
    assert receipt["draft"] == draft.model_dump(mode="json")


@pytest.mark.parametrize(
    "change", ["history", "head", "question", "scope", "not_accepted", "inherited", "omitted_task"]
)
def test_reuse_rejects_unproven_or_changed_single_intent(change):
    baseline, generation, wire, question, scope = inputs()
    if change == "history":
        baseline["input"]["model_input"]["history"] = ["past"]
    elif change == "head":
        baseline["turns"][0]["expected_head"] = str(uuid4())
    elif change == "question":
        question += " New task."
    elif change == "scope":
        scope = copy.deepcopy(scope)
        scope["version_ids"] = [str(uuid4())]
    elif change == "not_accepted":
        baseline["accepted"] = False
    elif change == "inherited":
        wire["dependency"] = "required"
    else:
        wire["turn_task"]["value"] = "Compare"
    with pytest.raises(ValueError):
        reuse_single_intent(baseline, generation, json.dumps(wire), question, scope)
