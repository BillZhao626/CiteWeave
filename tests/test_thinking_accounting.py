"""Opt-in thinking wire/answer separation; no live provider or quality labels."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr
from test_json_accounting import counter
from test_provider_reliability import CircuitStub

from citeweave.conversation_runtime import PhasePlan, RuntimeCalls
from citeweave.llm import DeepSeekProvider, completion_payload
from citeweave.provider_accounting import (
    ConservativeTextAccounting,
    ConservativeThinkingAccounting,
    request_hash,
    serialize_request,
)


def body():
    return completion_payload(
        [dict(role="system", content="Original prompt"), dict(role="user", content="Actual source")],
        "deepseek-flash",
        8192,
    ) | dict(thinking={"type": "enabled"}, reasoning_effort="high")


def test_actual_thinking_wire_is_reserved_and_legacy_accounting_does_not_admit_it():
    value = body()
    measured = counter(ConservativeThinkingAccounting).measure(value)
    assert measured["request_hash"] == request_hash(value)
    assert measured["input_tokens"] >= len(serialize_request(value)) + 2048
    assert measured["output_tokens"] == 8192 and "not_exact_thinking" in measured["kind"]
    with pytest.raises(ValueError):
        counter(ConservativeTextAccounting).measure(value)
    for update in (
        dict(tools=[]),
        dict(response_format={"type": "json_object"}),
        dict(reasoning_effort="unknown"),
    ):
        with pytest.raises(ValueError):
            counter(ConservativeThinkingAccounting).measure(value | update)


def test_generation_profile_is_compiled_before_hashing_and_does_not_change_interpretation():
    calls = object.__new__(RuntimeCalls)
    calls.local_backend = None
    calls.policy = SimpleNamespace(
        generation_reasoning_effort="high",
        context_max_bytes=65536,
        phases=(
            PhasePlan(purpose="interpretation", input_tokens=10000, output_tokens=512),
            PhasePlan(purpose="generation", input_tokens=10000, output_tokens=8192, timeout_seconds=120),
        ),
    )
    calls.accounting = counter(ConservativeThinkingAccounting)
    messages = body()["messages"]
    generation, measured = calls.request("generation", messages)
    assert generation == body() and measured["request_hash"] == request_hash(generation)
    interpretation, _ = calls.request("interpretation", messages)
    assert interpretation == completion_payload(messages, "deepseek-flash", 512)


def test_stream_keeps_reasoning_out_of_answer_and_sends_exactly_one_bound_request(monkeypatch):
    from citeweave import llm
    from citeweave.settings import Settings

    config = Settings(_env_file=None, deepseek_api_key=SecretStr("authored-local-test"))
    monkeypatch.setattr(llm, "settings", lambda: config)
    wire, sent = [], []

    def handle(request):
        wire.append(request.content)
        events = [
            dict(choices=[dict(delta=dict(reasoning_content="Private model deliberation"))]),
            dict(
                choices=[dict(delta=dict(content="Visible supported answer [E1]"), finish_reason="stop")],
                usage=dict(prompt_tokens=10, completion_tokens=20, total_tokens=30),
            ),
        ]
        data = "".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n"
        return httpx.Response(200, content=data.encode())

    async def collect(provider):
        provider.max_attempts = 1
        return [e async for e in provider.stream_request(body(), before_send=lambda: sent.append(True))]

    with pytest.raises(ValueError):
        asyncio.run(collect(DeepSeekProvider(httpx.MockTransport(handle), CircuitStub())))
    assert wire == sent == []
    provider = DeepSeekProvider(
        httpx.MockTransport(handle), CircuitStub(), request_profile="thinking-text-pair-v1"
    )
    result = asyncio.run(collect(provider))
    assert len(sent) == len(wire) == 1 and wire[0] == serialize_request(body())
    assert "".join(e.get("text", "") for e in result) == "Visible supported answer [E1]"
    assert result[-2]["usage"]["completion_tokens"] == 20
