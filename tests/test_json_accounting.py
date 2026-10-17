"""Native JSON is an explicit conservative profile, never a silent recipe change."""

from types import SimpleNamespace

import pytest

from citeweave.llm import completion_payload
from citeweave.provider_accounting import (
    ConservativeJsonAccounting,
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
