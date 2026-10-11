"""Native envelope counterexamples; synthetic outputs are never real completion evidence."""

from copy import deepcopy

import httpx
import pytest
from test_e5b_a0 import call, loop, response

from citeweave.agent_service import DeepSeekFunctions
from citeweave.agent_tools import ReadOnlyTools
from citeweave.answering import REFUSAL
from citeweave.conversation_contract import Scope


def test_multiple_native_indices_and_exact_observation_order():
    calls = [dict(call("a"), index=0), dict(call("b"), index=1)]
    outcome, events, requests, tools = loop([response(*calls), response(content=REFUSAL)])
    assert outcome.status == "REFUSED" and tools.calls == calls
    normalized = next(e["calls"] for e in events if e["kind"] == "normalized_tool_calls")
    assert normalized == [call("a"), call("b")]
    assert requests[1]["messages"][2]["tool_calls"] == normalized
    assert [m["tool_call_id"] for m in requests[1]["messages"] if m["role"] == "tool"] == ["a", "b"]


@pytest.mark.parametrize("mutation", ["extra", "position", "bool", "id", "args", "function", "type"])
def test_invalid_second_envelope_rejects_entire_batch_before_tools(mutation):
    first, second = dict(call("a"), index=0), dict(call("b"), index=1)
    if mutation == "extra":
        second["unknown"] = 1
    elif mutation == "position":
        second["index"] = 0
    elif mutation == "bool":
        second["index"] = True
    elif mutation == "id":
        second["id"] = "a"
    elif mutation == "args":
        second["function"]["arguments"] = {}
    elif mutation == "function":
        second["function"]["extra"] = 1
    else:
        second["type"] = "other"
    result, _, _, tools = loop([response(first, second)])
    assert result.error == "agent_call_identity_invalid" and not tools.calls


def test_duplicate_call_id_across_decisions_never_executes_twice():
    result, _, _, tools = loop([response(call("a")), response(call("a"))])
    assert result.error == "agent_call_identity_invalid" and len(tools.calls) == 1


@pytest.mark.parametrize("raw", ['{"query":"a","query":"b"}', "not-json", '{"query":null}'])
def test_ambiguous_or_invalid_json_rejected_before_authority_access(raw):
    from uuid import uuid4

    tools = ReadOnlyTools(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), None)
    proposal = call()
    proposal["function"]["arguments"] = raw
    assert tools.execute(proposal).status == "INVALID_ARGUMENT"


def test_original_provider_bytes_preserved(monkeypatch):
    from pydantic import SecretStr

    from citeweave.settings import settings

    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-never-real"))
    raw = b'{ "choices": [], "usage": {"prompt_tokens": 1} }\n'
    provider = DeepSeekFunctions(httpx.MockTransport(lambda r: httpx.Response(200, content=raw)))
    provider.complete({}, before_send=lambda: None, timeout=1)
    assert provider.last_wire_response.encode() == raw


@pytest.mark.parametrize("mutation", ["choices", "message", "finish"])
def test_malformed_provider_decision_safely_fails(mutation):
    raw = deepcopy(response(call()))
    if mutation == "choices":
        raw["choices"] = {}
    elif mutation == "message":
        raw["choices"][0]["message"] = None
    else:
        raw["choices"][0]["finish_reason"] = "stop"
    result, _, _, tools = loop([raw])
    assert result.status == "FAILED" and not tools.calls
