"""Native JSON is an explicit conservative profile, never a silent recipe change."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from citeweave.llm import completion_payload
from citeweave.provider_accounting import (
    ConservativeJsonAccounting,
    ConservativeTextAccounting,
    DeepSeekAccounting,
    request_hash,
    serialize_request,
)


def counter(cls):
    instance = cls.__new__(cls)
    instance.reserved = ("<｜User｜>",)
    instance.tokenizer = SimpleNamespace(
        encode=lambda text, **kwargs: SimpleNamespace(ids=list(text.encode("utf8")))
    )
    return instance


def body():
    value = completion_payload(
        [
            dict(role="system", content="Return JSON observations"),
            dict(role="user", content="实际中文原文"),
        ],
        "deepseek-flash",
        100,
    )
    value["response_format"] = {"type": "json_object"}
    return value


def test_actual_json_wire_hash_and_conservative_risk_are_preserved():
    value = body()
    measured = counter(ConservativeJsonAccounting).measure(value)
    assert measured["request_hash"] == request_hash(value)
    stripped = {k: v for k, v in value.items() if k != "response_format"}
    assert measured["request_hash"] != request_hash(stripped)
    assert measured["input_tokens"] >= len(serialize_request(value)) + 2048
    assert measured["input_tokens"] >= measured["text_pair_tokenizer_count"] + 2048
    assert "not_exact" in measured["kind"]
    with pytest.raises(ValueError, match="request_unsupported"):
        counter(DeepSeekAccounting).measure(value)


def test_updated_alias_text_risk_is_conservative_and_does_not_enable_json():
    value = {k: v for k, v in body().items() if k != "response_format"}
    measured = counter(ConservativeTextAccounting).measure(value)
    assert measured["request_hash"] == request_hash(value)
    assert measured["input_tokens"] >= len(serialize_request(value)) + 2048
    assert measured["input_tokens"] >= measured["text_pair_tokenizer_count"] + 2048
    assert measured["identity"] != counter(DeepSeekAccounting).measure(value)["identity"]
    assert "not_exact_updated_alias" in measured["kind"]
    with pytest.raises(ValueError, match="request_unsupported"):
        counter(ConservativeTextAccounting).measure(body())


@pytest.mark.parametrize("mutation", ["schema", "extra", "messages", "special", "thinking"])
def test_unsupported_json_extensions_and_reserved_literals_still_fail_closed(mutation):
    value = body()
    if mutation == "schema":
        value["response_format"] = {"type": "json_schema"}
    elif mutation == "extra":
        value["tools"] = []
    elif mutation == "messages":
        value["messages"].append(dict(role="assistant", content="extra"))
    elif mutation == "special":
        value["messages"][1]["content"] = "<｜User｜>"
    else:
        value["thinking"] = {"type": "enabled"}
    with pytest.raises(ValueError):
        counter(ConservativeJsonAccounting).measure(value)


def test_native_json_actual_transport_requires_explicit_profile_and_exact_one_send(monkeypatch):
    from test_provider_reliability import CircuitStub

    from citeweave import llm
    from citeweave.settings import Settings

    config = Settings(_env_file=None, deepseek_api_key=SecretStr("authored-local-test"))
    monkeypatch.setattr(llm, "settings", lambda: config)
    value = body()
    raw = '{"slots":{}}'
    sent, wire = [], []

    def handle(request):
        wire.append(request.content)
        event = dict(
            model="deepseek-flash",
            choices=[dict(delta=dict(content=raw), finish_reason="stop")],
            usage=dict(prompt_tokens=10, completion_tokens=3),
        )
        return httpx.Response(200, content=("data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n").encode())

    async def collect(provider):
        provider.max_attempts = 1
        return [part async for part in provider.stream_request(value, before_send=lambda: sent.append(True))]

    default = llm.DeepSeekProvider(httpx.MockTransport(handle), CircuitStub())
    with pytest.raises(ValueError, match="request_unsupported"):
        asyncio.run(collect(default))
    assert sent == wire == []
    native = llm.DeepSeekProvider(
        httpx.MockTransport(handle), CircuitStub(), request_profile="native-json-object-v1"
    )
    observed = asyncio.run(collect(native))
    assert len(sent) == len(wire) == len(native.attempts) == 1
    assert wire[0] == serialize_request(value)
    assert json.loads(wire[0])["response_format"] == {"type": "json_object"}
    assert "".join(part.get("text", "") for part in observed) == raw
    assert native.attempts[0]["status"] == "COMPLETED"
