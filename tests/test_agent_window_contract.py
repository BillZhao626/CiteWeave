"""Mutually exclusive physical windows are arguments, never scope authority."""

import json
from copy import deepcopy
from uuid import uuid4

import pytest
from pydantic import Field, ValidationError, create_model
from test_e5b_a0 import response

from citeweave.agent_context import ContextSpanArguments
from citeweave.agent_contract import AgentRequest
from citeweave.agent_required_evidence import NeedSpanArguments, RequiredEvidenceClosureTools
from citeweave.agent_research import ResearchSpanArguments, ResearchTools, research_schemas
from citeweave.agent_runtime import run_loop
from citeweave.answering import REFUSAL
from citeweave.conversation_contract import Scope


def arguments(**windows):
    return dict(document_version_id=str(uuid4()), evidence_id=str(uuid4()), **windows)


def proposal(args):
    return dict(
        id="authored-window-control",
        type="function",
        function=dict(name="read_evidence_span", arguments=json.dumps(args)),
    )


@pytest.mark.parametrize("model", [ResearchSpanArguments, NeedSpanArguments])
def test_typed_and_schema_windows_agree_for_every_original_bounded_integer_combination(model):
    schema = model.model_json_schema()
    assert set(schema) == {"anyOf"}
    for branch in schema["anyOf"]:
        assert branch["type"] == "object" and branch["additionalProperties"] is False
        assert {"document_version_id", "evidence_id"} <= set(branch["required"])
        if model is NeedSpanArguments:
            assert "need_id" in branch["required"]
    base = arguments(**({"need_id": "N1"} if model is NeedSpanArguments else {}))
    # Independent finite evaluation of the emitted JSON Schema properties/enum:
    # an omitted property imposes no condition, matching the original zero default.
    for adjacent in [None, *range(9)]:
        for forward in [None, *range(49)]:
            value = dict(base)
            if adjacent is not None:
                value["adjacent_children"] = adjacent
            if forward is not None:
                value["forward_children"] = forward
            schema_accepts = any(
                all(
                    key not in value or value[key] in declaration["enum"]
                    for key, declaration in branch["properties"].items()
                    if "enum" in declaration
                )
                for branch in schema["anyOf"]
            )
            expected = not (adjacent and forward)
            assert schema_accepts == expected
            if expected:
                parsed = model.model_validate(value)
                assert (parsed.adjacent_children, parsed.forward_children) == (adjacent or 0, forward or 0)
            else:
                with pytest.raises(ValidationError, match="agent_context_window_ambiguous"):
                    model.model_validate(value)


def test_actual_partial_read_wire_is_excluded_by_every_decoder_branch():
    # The real v6 local Agent returned only adjacent_children=0 after a legal
    # search. The old decoder had dropped all three required identity fields.
    partial = dict(adjacent_children=0)
    schema = NeedSpanArguments.model_json_schema()
    assert all(not set(branch["required"]) <= partial.keys() for branch in schema["anyOf"])
    with pytest.raises(ValidationError):
        NeedSpanArguments.model_validate(partial)


@pytest.mark.parametrize(
    "windows",
    [
        {},
        {"adjacent_children": 0, "forward_children": 0},
        {"adjacent_children": 8},
        {"forward_children": 48},
        {"adjacent_children": 0, "forward_children": 48},
        {"adjacent_children": 8, "forward_children": 0},
    ],
)
def test_every_valid_window_keeps_original_canonical_dto_bytes_and_limits(windows):
    original = create_model(
        "OriginalResearchSpanArguments",
        __base__=ContextSpanArguments,
        forward_children=(int, Field(default=0, ge=0, le=48, strict=True)),
    )
    value = arguments(**windows)
    assert (
        ResearchSpanArguments.model_validate(value).model_dump_json()
        == original.model_validate(value).model_dump_json()
    )


@pytest.mark.parametrize(
    "windows",
    [
        {"adjacent_children": 9},
        {"forward_children": 49},
        {"adjacent_children": -1},
        {"forward_children": -1},
        {"adjacent_children": True},
        {"forward_children": "1"},
    ],
)
def test_existing_window_type_and_capacity_guards_stay_strict(windows):
    with pytest.raises(ValidationError):
        ResearchSpanArguments.model_validate(arguments(**windows))


@pytest.mark.parametrize("factory,need", [(ResearchTools, False), (RequiredEvidenceClosureTools, True)])
def test_double_window_is_invalid_before_any_database_read_or_scope_expansion(factory, need, monkeypatch):
    import citeweave.agent_tools as module

    def no_database():
        raise AssertionError("Invalid native arguments must not reach database authorization")

    monkeypatch.setattr(module, "transaction", no_database)
    tools = factory(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), None)
    before = deepcopy(tools.citations)
    args = arguments(adjacent_children=2, forward_children=16, **({"need_id": "N1"} if need else {}))
    result = tools.execute(proposal(args))
    assert result.status == "INVALID_ARGUMENT"
    assert result.error_code == "tool_arguments_invalid"
    assert not result.data and tools.citations == before
    if need:
        assert tools.evidence_needs == {}


def test_existing_tool_names_and_descriptions_are_unchanged_and_schema_uses_documented_anyof():
    schema = next(t["function"] for t in research_schemas() if t["function"]["name"] == "read_evidence_span")
    assert schema["parameters"] == ResearchSpanArguments.model_json_schema()
    assert "Either adjacent_children=1..8" in schema["description"]
    assert not any(k in json.dumps(schema) for k in ['"oneOf"', '"not"', '"if"', '"then"'])
    assert "strict" not in schema


def test_invalid_window_can_use_only_existing_remaining_decisions_without_making_denial_recoverable():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    tools = ResearchTools(uuid4(), scope, None)
    call = proposal(arguments(adjacent_children=2, forward_children=16))
    outputs = iter([response(call), response(content=REFUSAL)])
    trace = []
    result = run_loop(
        AgentRequest(goal="Read the original source.", scope=scope),
        tools,
        lambda body, step: next(outputs),
        trace.append,
        max_decisions=2,
        max_tools=1,
    )
    assert result.status == "REFUSED" and result.answer == REFUSAL
    assert [r["result"]["status"] for r in trace if r["kind"] == "tool_result"] == ["INVALID_ARGUMENT"]
    assert not tools.citations
