"""Finite grant and geometry controls; these supplied labels prove no answer quality."""

import asyncio
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from synthetic_grants import synthetic_campaign_grant

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from real_e2e_execution import PilotBudget, paired_interpretation
from real_e2e_scoring import MQTT_SHA, margin_label_valid
from real_e2e_wire import RecordingTransport

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked


def budget(tmp_path):
    return PilotBudget(
        tmp_path,
        synthetic_campaign_grant(
            id="test-only",
            manifest_sha256="a" * 64,
            journal_directory=tmp_path,
            owned_database="cw_conversation_test_" + "a" * 32,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            rag_calls=180,
            judge_calls=30,
            input_tokens=100000,
            output_tokens=100000,
            max_yuan=Decimal(50),
            judge_yuan=Decimal(10),
            pilot_calls=48,
            pilot_yuan=Decimal(10),
        ),
    )


def send(b, n):
    call = "call-" + str(n)
    b.reserve(
        call_id=call,
        task_id="prefix-turn-does-not-reset-logical-case",
        request_sha256="b" * 64,
        input_tokens=100,
        output_tokens=100,
        pilot=False,
    )
    b.transition(call, "DISPATCHED")
    return call


def test_eight_requests_across_prefix_turns_and_no_ninth(tmp_path):
    b = budget(tmp_path)
    b.active_case = "pool20:case-1"
    for n in range(8):
        b.transition(send(b, n), "COMPLETED")
    with pytest.raises(BudgetBlocked, match="logical_case_request_limit"):
        send(b, 8)
    b.active_case = "pool60:case-1"
    b.transition(send(b, 9), "COMPLETED")
    assert b.summary()["rag_calls"] == 9


def test_unknown_keeps_existing_campaign_guard_closed(tmp_path):
    b = budget(tmp_path)
    b.active_case = "pool20:case-1"
    b.transition(send(b, 0), "UNKNOWN")
    b.active_case = "pool20:case-2"
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        send(b, 1)


def test_numbers_in_body_cannot_be_margin_labels():
    piece = dict(source_sha256=MQTT_SHA, page_number=97, quote_sha256=hashlib.sha256(b"2878").hexdigest())
    box = dict(left=0.052, right=0.093, page_index=96)
    assert margin_label_valid(piece, "2878", [box])
    assert not margin_label_valid(piece, "2879", [box])
    assert not margin_label_valid(piece, "2878", [dict(box, left=0.2, right=0.24)])
    assert not margin_label_valid(piece, "2878", [dict(box, page_index=95)])
    assert not margin_label_valid(dict(piece, source_sha256="0" * 64), "2878", [box])
    assert not margin_label_valid(piece, "2878", [])


def test_pair_reuses_actual_original_intent_and_rejects_different_questions():
    baseline = dict(arm="pool20", accepted=True, turns=[{}])
    intent = dict(
        original_question="Original question?",
        validated_query="Original question?",
        history=[],
        working_state=[],
        interpretation=dict(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
    )
    body = dict(
        messages=[
            dict(role="system", content="unchanged"),
            dict(role="user", content=json.dumps(intent) + "\n[]"),
        ]
    )
    draft, receipt = paired_interpretation(baseline, body, "Original question?")
    assert draft.topic_relation == "shift" and not draft.facts and receipt["gold_used"] is False
    with pytest.raises(ValueError, match="identical_single_intent"):
        paired_interpretation(baseline, body, "Changed question?")
    intent["history"] = [dict(fabricated="history")]
    body["messages"][1]["content"] = json.dumps(intent) + "\n[]"
    with pytest.raises(ValueError, match="identical_single_intent"):
        paired_interpretation(baseline, body, "Original question?")


def test_raw_transport_retains_exact_response_bytes_without_headers(tmp_path):
    class Store:
        root = tmp_path

        def write(self, name, value):
            (self.root / (name + ".json")).write_text(json.dumps(value))

    payload = b'data: {"id":"synthetic","choices":[]}\n\ndata: [DONE]\n\n'

    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield payload[:17]
            yield payload[17:]

    async def exercise():
        transport = RecordingTransport(
            Store(),
            httpx.MockTransport(
                lambda r: httpx.Response(
                    200,
                    stream=Chunks(),
                    headers={"content-type": "text/event-stream", "x-private": "synthetic-secret"},
                )
            ),
        )
        async with httpx.AsyncClient(transport=transport) as client:
            async with client.stream(
                "POST", "https://synthetic.invalid/completions", content=b"request"
            ) as response:
                assert await response.aread() == payload

    asyncio.run(exercise())
    metadata = json.loads(next(tmp_path.glob("response-wire-*.json")).read_bytes())
    assert metadata["body_complete"] is True
    assert (tmp_path / metadata["file"]).read_bytes() == payload
    assert metadata["sha256"] == hashlib.sha256(payload).hexdigest()
    assert "synthetic-secret" not in json.dumps(metadata)


def test_raw_observer_preserves_existing_provider_stop_and_usage(tmp_path, monkeypatch):
    from pydantic import SecretStr

    from citeweave.llm import DeepSeekProvider, completion_payload
    from citeweave.settings import settings

    class Store:
        root = tmp_path

        def write(self, name, value):
            (self.root / (name + ".json")).write_text(json.dumps(value))

    events = [
        dict(id="synthetic", choices=[dict(delta=dict(content="Actual synthetic text"), finish_reason=None)]),
        dict(id="synthetic", choices=[dict(delta={}, finish_reason="stop")]),
        dict(
            id="synthetic",
            model="deepseek-flash",
            choices=[],
            usage=dict(prompt_tokens=20, completion_tokens=4, total_tokens=24),
        ),
    ]
    payload = ("".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n").encode()

    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield payload

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, stream=Chunks(), headers={"content-type": "text/event-stream"})

    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-key-never-sent"))

    async def exercise():
        provider = DeepSeekProvider(
            transport=RecordingTransport(Store(), httpx.MockTransport(handler)),
            circuit=type("Circuit", (), {"change": lambda *args: None})(),
        )
        provider.max_attempts = 1
        return [
            p
            async for p in provider.stream_request(
                completion_payload(
                    [dict(role="system", content="Synthetic test only"), dict(role="user", content="test")],
                    "deepseek-flash",
                    32,
                ),
                before_send=lambda: None,
            )
        ]

    parts = asyncio.run(exercise())
    assert "".join(p.get("text", "") for p in parts) == "Actual synthetic text" and len(calls) == 1
    assert any(p.get("usage", {}).get("completion_tokens") == 4 for p in parts)
    assert next(tmp_path.glob("response-wire-*.bin")).read_bytes() == payload
