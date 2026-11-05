"""Declared local final encoding; exact evidence and publication guards remain."""

import copy
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_a12_research import citation

from citeweave.agent_closure import validate_closure
from citeweave.agent_context import budget_message
from citeweave.agent_contract import AgentRequest
from citeweave.agent_source_acquisition import SourceAcquisitionTools
from citeweave.conversation_contract import Scope
from citeweave.llm import ProviderError
from citeweave.local_model import MODEL, VerifiedLocalModel, closure_output_schema
from citeweave.provider_accounting import serialize_request


def backend():
    value = object.__new__(VerifiedLocalModel)
    value.spec = SimpleNamespace(model=MODEL, agent_final_schema="closure-v1", context_tokens=24576)
    return value


def final_body(exact=False):
    return dict(
        model="deepseek-flash",
        thinking={"type": "disabled"},
        messages=[
            dict(role="system", content="existing protocol"),
            dict(role="user", content="unchanged original question"),
            dict(
                role="user",
                content="CITEWEAVE_TRUSTED_RUNTIME_BUDGET_A13\n"
                + json.dumps(dict(final_phase=True, exact_quote_required=exact)),
            ),
        ],
        tool_choice="none",
        response_format=dict(type="json_object"),
        max_tokens=3072,
    )


def test_plain_final_uses_existing_answer_only_representation_and_keeps_citation_checks():
    original = final_body()
    snapshot = copy.deepcopy(original)
    request = backend().agent_request(original)
    assert original == snapshot and request["messages"] == original["messages"]
    assert backend().agent_request(request) == request
    schema = request["response_format"]["schema"]
    assert schema["required"] == ["answer"] and set(schema["properties"]) == {"answer"}
    assert schema["additionalProperties"] is False
    assert validate_closure(json.dumps(dict(answer="Supported summary. [E1]")), (citation(),))[0].endswith(
        "[E1]"
    )
    with pytest.raises(ValueError, match="CITATION_ID_INVALID"):
        validate_closure(json.dumps(dict(answer="Unobserved claim. [E2]")), (citation(),))


def test_verbatim_final_keeps_the_exact_existing_quote_contract():
    schema = backend().agent_request(final_body(True))["response_format"]["schema"]
    refusal, quoted = schema["anyOf"]
    assert refusal["properties"]["answer"]["const"] == "证据不足，无法回答。"
    assert set(quoted["required"]) == {"answer", "quotes"}
    assert quoted["properties"]["quotes"]["minItems"] == 1
    assert "citations" not in quoted["properties"]
    assert schema["$defs"]["NativeQuote"]["properties"]["pages"]["maxItems"] == 0
    with pytest.raises(ValueError, match="VERBATIM_QUOTE_INVALID"):
        validate_closure('{"answer":"Supported. [E1]"}', (citation(),), exact_required=True)


def test_decoder_cannot_be_activated_by_an_unbound_or_tool_phase():
    body = final_body()
    body["messages"][2]["content"] = (
        'CITEWEAVE_TRUSTED_RUNTIME_BUDGET_A13\n{"final_phase":false,"exact_quote_required":false}'
    )
    with pytest.raises(ProviderError, match="final_contract_unbound"):
        backend().agent_request(body)
    body = final_body()
    body["tools"] = []
    with pytest.raises(ProviderError, match="final_contract_unbound"):
        backend().agent_request(body)
    body = final_body()
    body["tool_choice"] = "auto"
    assert backend().agent_request(body)["response_format"] == {"type": "json_object"}


def test_explicit_text_mode_override_is_measured_wire_and_does_not_change_agent_mode():
    local = backend()
    original = final_body()
    local.spec.text_non_thinking = True
    actual = local.normal_request(original)
    assert actual["chat_template_kwargs"] == {"enable_thinking": False}
    assert "chat_template_kwargs" not in original
    assert "chat_template_kwargs" not in local.agent_request(original)


@pytest.mark.parametrize("profile", ["a13-3072", "a13-4096", "a13-6144", "a13-8192"])
def test_working_set_accounts_for_the_actual_local_schema_before_the_model_request(profile):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    tools = SourceAcquisitionTools(uuid4(), scope, None)
    tools.request_adapter = backend().agent_request
    request = AgentRequest(goal="Explain the original rule.", scope=scope)
    body = final_body()
    body["max_tokens"] = int(profile.rsplit("-", 1)[1])
    body["messages"][2] = budget_message(3, 0, 4, 6, profile=profile)
    body["messages"].append(tools.inventory_message())
    body["tools"] = tools.schemas()
    events = []
    actual = tools.prepare(body, request, 3, events.append, profile)
    assert actual["model"] == MODEL and "thinking" not in actual and "tools" not in actual
    assert actual["response_format"]["schema"] == closure_output_schema(False)
    event = next(e for e in events if e["kind"] == "evidence_working_set")
    assert event["actual_conservative_bytes"] == len(serialize_request(actual)) + 2048
    assert event["actual_conservative_bytes"] <= event["hard_limit"] - event["required_headroom"]
    assert actual["max_tokens"] == body["max_tokens"]
    assert not tools.citations and not tools.receipts  # Decoder declaration performs no source read.


def test_explicit_read_floor_offers_only_actual_read_capabilities_inside_the_same_budget():
    from citeweave.agent_tools import excerpt

    c = citation()
    scope = Scope(kb_id=c.span.scope.kb_id, version_ids=(c.document_version_id,))
    tools = SourceAcquisitionTools(c.span.scope.workspace_id, scope, None)
    tools.request_adapter = backend().agent_request
    tools.require_read_before_final = True
    tools.inventory.add(str(c.document_version_id), c.filename, c.span.source_sha256)
    tools.offered_locations.add("N7")
    tools.citations[str(c.evidence_id)] = c
    goal = "Read the governing rule and its actual conditions."
    need = dict(id="N1", user_excerpt=goal, document_version_id=str(c.document_version_id), source_ref="S1")
    tools.evidence_needs["N1"] = need
    request = AgentRequest(goal=goal, scope=scope)

    def prepare(step):
        value = final_body()
        value["tool_choice"] = "auto"
        value["messages"][2] = budget_message(step, 1, 4, 6, profile="a13-3072")
        value["messages"].append(tools.inventory_message())
        value["tools"] = tools.schemas()
        events = []
        actual = tools.prepare(value, request, step, events.append, "a13-3072")
        event = next(e for e in events if e["kind"] == "evidence_working_set")
        assert event["actual_conservative_bytes"] == len(serialize_request(actual)) + 2048
        return actual

    actual = prepare(1)
    assert actual["tool_choice"] == "required"
    assert {t["function"]["name"] for t in actual["tools"]} == {"read_evidence_span", "read_source_location"}
    location = next(t for t in actual["tools"] if t["function"]["name"] == "read_source_location")
    assert location["function"]["parameters"]["properties"]["location_ref"]["enum"] == ["N7"]
    tools.receipts.append(
        dict(
            result=dict(
                status="OK", tool="read_evidence_span", data=dict(evidence_need=need, evidence=[excerpt(c)])
            )
        )
    )
    assert prepare(2)["tool_choice"] == "auto"
    # A missing read never creates an extra decision beyond the finite final slot.
    tools.receipts.clear()
    assert prepare(3)["tool_choice"] == "none"
