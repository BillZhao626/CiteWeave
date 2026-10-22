import asyncio

import httpx
import pytest
from pydantic import SecretStr

from citeweave import llm, model_client
from citeweave.settings import Settings


class CircuitStub:
    def __init__(self):
        self.actions = []

    def change(self, action, permit=None):
        self.actions.append(action)
        return 0


@pytest.fixture
def config(monkeypatch):
    value = Settings(_env_file=None, DEEPSEEK_API_KEY=SecretStr("test"), retry_backoff_seconds=0)
    monkeypatch.setattr(llm, "settings", lambda: value)
    monkeypatch.setattr(model_client, "settings", lambda: value)
    return value


@pytest.mark.parametrize("status,count", [(429, 2), (503, 2), (401, 1), (400, 1)])
def test_retry_limits_and_failed_attempt_cost(config, status, count):
    calls, circuit = [], CircuitStub()

    def handler(request):
        calls.append(1)
        return httpx.Response(status)

    provider = llm.DeepSeekProvider(httpx.MockTransport(handler), circuit)

    async def collect():
        return [p async for p in provider.stream([])]

    with pytest.raises(llm.ProviderError, match=f"llm_http_{status}"):
        asyncio.run(collect())
    assert len(calls) == len(provider.attempts) == count
    assert all(a["estimated_yuan"] == (None if status >= 500 else 0) for a in provider.attempts)
    assert ("failure" in circuit.actions) == (status in (429, 503))


@pytest.mark.parametrize(
    "exception,count,code,phase",
    [
        (httpx.ConnectTimeout, 2, "llm_connection_failed", "connect"),
        (httpx.ReadTimeout, 1, "llm_timeout", "response_headers"),
        (httpx.WriteTimeout, 1, "llm_timeout", "request_write"),
        (httpx.PoolTimeout, 1, "llm_timeout", "connection_pool"),
    ],
)
def test_connection_retry_vs_unknown_read_outcome(config, exception, count, code, phase):
    def handler(request):
        raise exception("private upstream message must not escape")

    provider = llm.DeepSeekProvider(httpx.MockTransport(handler), CircuitStub())

    async def collect():
        return [p async for p in provider.stream([])]

    with pytest.raises(llm.ProviderError, match=code):
        asyncio.run(collect())
    assert len(provider.attempts) == count
    assert provider.attempts[-1]["timeout_phase"] == phase
    assert "private upstream" not in str(provider.attempts)


@pytest.mark.parametrize("failed_phase", ["connect_tcp", "start_tls"])
def test_connection_trace_distinguishes_tcp_and_tls_without_exporting_private_info(config, failed_phase):
    async def handler(request):
        callback = request.extensions["trace"]
        private = {"request": request, "authorization": "private-token", "exception": "private-message"}
        await callback("connection.connect_tcp.started", private)
        if failed_phase == "start_tls":
            await callback("connection.connect_tcp.complete", private)
            await callback("connection.start_tls.started", private)
        await callback("connection." + failed_phase + ".failed", private)
        await callback("http11.send_request_headers.started", private)
        raise httpx.ConnectTimeout("private-message")

    provider = llm.DeepSeekProvider(httpx.MockTransport(handler), CircuitStub())
    provider.max_attempts = 1

    async def collect():
        return [part async for part in provider.stream([])]

    with pytest.raises(llm.ProviderError, match="llm_connection_failed"):
        asyncio.run(collect())
    assert len(provider.attempts) == 1
    attempt = provider.attempts[0]
    assert attempt["outcome"] == "not_connected"
    assert not attempt["response_headers_received"]
    assert attempt["connection_events"][-1]["event"] == "connection." + failed_phase + ".failed"
    assert all(set(row) == {"event", "elapsed_ms"} for row in attempt["connection_events"])
    assert "private-" not in str(attempt)


def test_client_cancellation_closes_upstream_no_retry_and_retains_usage(config):
    async def scenario():
        waiting, closed = asyncio.Event(), asyncio.Event()

        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":1}}\n\n'
                waiting.set()
                await asyncio.Event().wait()

            async def aclose(self):
                closed.set()

        provider = llm.DeepSeekProvider(
            httpx.MockTransport(lambda req: httpx.Response(200, stream=Body())), CircuitStub()
        )

        async def consume():
            return [p async for p in provider.stream([])]

        task = asyncio.create_task(consume())
        await asyncio.wait_for(waiting.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed.is_set()
        assert len(provider.attempts) == 1
        assert provider.attempts[0]["status"] == "CANCELLED"
        assert provider.attempts[0]["usage"]["completion_tokens"] == 1

    asyncio.run(scenario())


def test_model_gateway_retries_capacity_and_rejects_nonfinite_output(config):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429) if len(calls) == 1 else httpx.Response(200, json={"scores": [1.2]})

    client = model_client.ModelGateway(httpx.MockTransport(handler), CircuitStub())
    assert client.rerank("question", ["text"]) == [1.2]
    assert len(calls) == 2
    bad = model_client.ModelGateway(
        httpx.MockTransport(lambda req: httpx.Response(200, text='{"scores":[NaN]}')), CircuitStub()
    )
    with pytest.raises(ValueError):
        bad.rerank("question", ["text"])
