"""No provider calls: strict representation and unchanged argument authority."""

import copy
import json

import pytest

from citeweave.local_tool_envelope import project_response


def response(content, **message):
    return dict(
        choices=[dict(finish_reason="stop", message=dict(role="assistant", content=content, **message))]
    )


def request():
    return dict(tools=[dict(type="function", function=dict(name="read_source_location"))], tool_choice="auto")


def test_complete_native_envelope_keeps_actual_arguments_and_raw_reasoning_separate():
    content = '<think>Need the actual source.</think>\n<tool_call>{"name":"read_source_location","arguments":{"location_ref":"N7","need":{"id":"N1","user_excerpt":"wrong translation"}}}</tool_call>'
    original = response(content, reasoning_content="Need the actual source.")
    before = copy.deepcopy(original)
    raw = json.dumps(original)
    projected = project_response(original, request(), raw)
    assert original == before
    message = projected["choices"][0]["message"]
    assert projected["choices"][0]["finish_reason"] == "tool_calls"
    assert message["content"] is None and message["reasoning_content"] == "Need the actual source."
    arguments = json.loads(message["tool_calls"][0]["function"]["arguments"])
    # Representation cannot repair this invalid proposal into an authorized need.
    assert arguments["need"]["user_excerpt"] == "wrong translation"
    assert project_response(projected, request(), raw) == projected
    assert project_response(before, request(), raw) == projected


@pytest.mark.parametrize(
    "content",
    [
        '<tool_call>{"name":"read_source_location","arguments":{}}',
        'Example: <tool_call>{"name":"read_source_location","arguments":{}}</tool_call>',
        '<tool_call>{"name":"read_source_location","arguments":{},"extra":true}</tool_call>',
        '<tool_call>{"name":"read_source_location","name":"other","arguments":{}}</tool_call>',
        '<tool_call>{"name":"unoffered_tool","arguments":{}}</tool_call>',
        '<tool_call>{"name":"read_source_location","arguments":"{}"}</tool_call>',
        '<think>Incomplete reasoning <tool_call>{"name":"read_source_location","arguments":{}}</tool_call>',
    ],
)
def test_prose_partial_unknown_duplicate_and_non_object_proposals_are_never_calls(content):
    original = response(content)
    assert project_response(original, request(), json.dumps(original)) == original


def test_final_phase_and_conflicting_reasoning_are_not_reinterpreted():
    original = response('<tool_call>{"name":"read_source_location","arguments":{}}</tool_call>')
    assert project_response(original, request() | dict(tool_choice="none"), "raw") == original
    conflict = response(
        "<think>one</think>" + original["choices"][0]["message"]["content"], reasoning_content="two"
    )
    assert project_response(conflict, request(), "raw") == conflict
