"""Real loopback HTTP timing; no external service or paid request."""

import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from test_provider_reliability import CircuitStub
from test_provider_reliability import config as config

from citeweave import conversation_runtime, llm

HEADERS = b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n"
COMPLETE = (
    b'data: {"id":"local","choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}\n\n'
    b'data: {"choices":[],"usage":{"prompt_tokens":2,"completion_tokens":1}}\n\n'
    b"data: [DONE]\n\n"
)


class LoopbackTransport(httpx.AsyncBaseTransport):
    def __init__(self, port):
        self.url = httpx.URL(f"http://127.0.0.1:{port}/")
        self.delegate = httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, request):
        # Keep the genuine HTTPX timeout extensions and socket I/O, changing only
        # the destination. The config fixture supplies a synthetic key.
        request.url = self.url
        return await self.delegate.handle_async_request(request)

    async def aclose(self):
        await self.delegate.aclose()


@asynccontextmanager
async def server(exchange):
    tasks = []

    async def handle(reader, writer):
        try:
            headers = await reader.readuntil(b"\r\n\r\n")
            length = next(
                int(line.split(b":", 1)[1])
                for line in headers.split(b"\r\n")
                if line.lower().startswith(b"content-length:")
            )
            await reader.readexactly(length)
            await exchange(writer)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass  # A timeout/cancellation is expected to close the client socket.
        finally:
            writer.close()
            with suppress(ConnectionError):
                await writer.wait_closed()

    def connected(reader, writer):
        tasks.append(asyncio.create_task(handle(reader, writer)))

    listener = await asyncio.start_server(connected, "127.0.0.1", 0)
    try:
        yield listener.sockets[0].getsockname()[1]
    finally:
        listener.close()
        await listener.wait_closed()
        for task in tasks:
            if not task.done():
                task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                raise result


@pytest.mark.parametrize("read_limit", [25, 35])
def test_delayed_response_headers_use_the_existing_call_window(config, monkeypatch, read_limit):
    config.deepseek_read_timeout_seconds = read_limit
    # Accelerate the real socket timeouts 100x: response at 30s-equivalent,
    # after the former 25s cap but before the existing 35s call envelope.
    monkeypatch.setattr(llm, "network_timeout", lambda limit: limit / 100)

    async def exchange(writer):
        await asyncio.sleep(0.30)
        writer.write(HEADERS + COMPLETE)
        await writer.drain()

    async def scenario():
        async with server(exchange) as port:
            provider = llm.DeepSeekProvider(LoopbackTransport(port), CircuitStub())
            if read_limit == 25:
                with pytest.raises(llm.ProviderError, match="llm_timeout"):
                    _ = [part async for part in provider.stream([])]
                assert provider.attempts[0]["timeout_phase"] == "response_headers"
                assert provider.attempts[0]["response_headers_received"] is False
            else:
                parts = [part async for part in provider.stream([])]
                assert "".join(p.get("text", "") for p in parts) == "ok"
                assert provider.attempts[0]["outcome"] == "complete"
                assert provider.attempts[0]["response_headers_received"] is True
            assert len(provider.attempts) == 1

    asyncio.run(scenario())


def test_sse_comments_and_blank_keepalives_reset_read_idle_wait(config, monkeypatch):
    monkeypatch.setattr(llm, "network_timeout", lambda limit: 0.15)

    async def exchange(writer):
        writer.write(HEADERS)
        await writer.drain()
        for _ in range(4):
            await asyncio.sleep(0.06)
            writer.write(b": keep-alive\n\n\n")
            await writer.drain()
        writer.write(COMPLETE)
        await writer.drain()

    async def scenario():
        async with server(exchange) as port:
            provider = llm.DeepSeekProvider(LoopbackTransport(port), CircuitStub())
            parts = [part async for part in provider.stream([])]
            assert "".join(p.get("text", "") for p in parts) == "ok"
            assert provider.attempts[0]["first_content_ms"] >= 200
            assert provider.attempts[0]["outcome"] == "complete"

    asyncio.run(scenario())


def test_stream_idle_after_headers_stays_unknown_and_does_not_retry(config, monkeypatch):
    monkeypatch.setattr(llm, "network_timeout", lambda limit: 0.1)

    async def exchange(writer):
        writer.write(HEADERS + b": keep-alive\n\n")
        await writer.drain()
        await asyncio.sleep(0.4)

    async def scenario():
        async with server(exchange) as port:
            provider = llm.DeepSeekProvider(LoopbackTransport(port), CircuitStub())
            with pytest.raises(llm.ProviderError, match="llm_timeout"):
                _ = [part async for part in provider.stream([])]
            assert len(provider.attempts) == 1
            assert provider.attempts[0]["timeout_phase"] == "stream_read"
            assert provider.attempts[0]["response_headers_received"] is True
            assert provider.attempts[0]["outcome"] == "unknown"

    asyncio.run(scenario())


def test_keepalives_cannot_extend_the_runtime_absolute_deadline(config, monkeypatch):
    failures, dispatches = [], []
    ledger = conversation_runtime.ledger
    monkeypatch.setattr(ledger, "begin_attempt", lambda *a: 1)
    monkeypatch.setattr(ledger, "dispatch", lambda *a, **kw: dispatches.append(1))
    monkeypatch.setattr(ledger, "complete", lambda *a, **kw: pytest.fail("no completed answer"))

    def fail(*args, **kwargs):
        failures.append((args[4], kwargs["dispatched"]))
        return "UNKNOWN"

    monkeypatch.setattr(ledger, "fail_attempt", fail)

    async def exchange(writer):
        writer.write(HEADERS)
        await writer.drain()
        for _ in range(12):
            writer.write(b": keep-alive\n\n")
            await writer.drain()
            await asyncio.sleep(0.04)

    async def scenario():
        async with server(exchange) as port:
            provider = llm.DeepSeekProvider(LoopbackTransport(port), CircuitStub())
            run = SimpleNamespace(deadline=datetime.now(timezone.utc) + timedelta(seconds=0.25))
            calls = conversation_runtime.RuntimeCalls(
                None,
                run,
                SimpleNamespace(context_max_bytes=4096, backend="deepseek"),
                None,
                provider_factory=lambda: provider,
            )
            body = llm.completion_payload(
                [dict(role="system", content="local"), dict(role="user", content="local")], "deepseek-flash"
            )
            with pytest.raises(TimeoutError):
                await calls._send(SimpleNamespace(id="local", transport_limit=1), body)
            assert failures == [("request_timeout", True)]
            assert dispatches == [1]
            assert provider.attempts[0]["status"] == "CANCELLED"

    asyncio.run(scenario())
