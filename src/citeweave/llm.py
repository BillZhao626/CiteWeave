"""Bounded provider attempts, durable circuit, cancellable stream and per-attempt accounting."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from datetime import datetime, timezone
from typing import Protocol

import httpx

from citeweave.circuit import Circuit
from citeweave.costs import breakdown
from citeweave.provider_tls import provider_verification
from citeweave.reliability import CircuitOpen, error_category
from citeweave.settings import settings
from citeweave.trace import network_timeout, record_call


class ProviderError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class LLMProvider(Protocol):
    def stream(self, messages: list[dict]) -> AsyncIterator[dict]: ...


def completion_payload(messages, model, max_tokens=1024):
    return dict(
        model=model,
        messages=messages,
        thinking={"type": "disabled"},
        max_tokens=max_tokens,
        stream=True,
        stream_options={"include_usage": True},
    )


class DeepSeekProvider:
    def __init__(self, transport=None, circuit=None, *, request_profile="text-pair-v1"):
        if request_profile not in {"text-pair-v1", "native-json-object-v1", "thinking-text-pair-v1"}:
            raise ValueError("provider_request_profile_unsupported")
        self.transport = transport
        self.request_profile = request_profile
        self.circuit = circuit or Circuit("deepseek")
        self.attempts = []
        self.max_attempts = None  # DurableProvider sets one actual send per ledger attempt.

    async def stream(self, messages):
        async with aclosing(
            self.stream_request(completion_payload(messages, settings().deepseek_model))
        ) as stream:
            async for part in stream:
                yield part

    async def stream_request(self, body, *, before_send=None):
        config = settings()
        attempts = self.max_attempts or config.provider_attempts
        key = config.deepseek_api_key.get_secret_value()
        if not key:
            raise ProviderError("llm_key_missing")
        if before_send is not None:
            from citeweave.provider_accounting import (
                serialize_request,
                validate_json_request,
                validate_request,
                validate_thinking_request,
            )

            validator = {
                "native-json-object-v1": validate_json_request,
                "thinking-text-pair-v1": validate_thinking_request,
                "text-pair-v1": validate_request,
            }[self.request_profile]
            validator(body)
            if attempts != 1 or body["model"] != config.deepseek_model:
                raise ProviderError("provider_request_identity_conflict")
            transport_body = {"content": serialize_request(body)}
        else:
            transport_body = {"json": body}
        try:
            permit = await asyncio.to_thread(self.circuit.change, "acquire")
        except CircuitOpen:
            raise ProviderError("circuit_open") from None
        succeeded = False
        read_limit = getattr(config, "deepseek_read_timeout_seconds", 35)
        try:
            async with httpx.AsyncClient(
                transport=self.transport,
                verify=provider_verification(config) if self.transport is None else True,
                timeout=httpx.Timeout(25, connect=5, read=read_limit),
            ) as client:
                uncertain_retry = False
                for attempt in range(attempts):
                    start, when = time.perf_counter(), datetime.now(timezone.utc)
                    item = dict(
                        upstream="deepseek",
                        operation="completion",
                        attempt=attempt + 1,
                        started_at=when.isoformat(),
                        status="RUNNING",
                        usage=None,
                        estimated_yuan=None,
                        outcome="unknown",
                        actual_charge="unavailable",
                        response_headers_received=False,
                    )
                    started = False
                    response_received = False
                    try:
                        if before_send is not None:
                            await asyncio.to_thread(before_send)
                        # Reads may use the existing call window, while connect,
                        # write and pool limits retain their former upper bounds.
                        # The Run/stage guard and durable 35s call timer still win.
                        read_budget = await asyncio.to_thread(network_timeout, read_limit)
                        timeout = httpx.Timeout(
                            min(25, read_budget), connect=min(5, read_budget), read=read_budget
                        )
                        item["http_timeouts_seconds"] = timeout.as_dict()

                        async def connection_trace(event, info):
                            # Keep only fixed event names and timings. Trace info
                            # can contain request headers, sockets or exceptions.
                            # It must never enter an operational/provider receipt.
                            if event in {
                                "connection.connect_tcp.started",
                                "connection.connect_tcp.complete",
                                "connection.connect_tcp.failed",
                                "connection.start_tls.started",
                                "connection.start_tls.complete",
                                "connection.start_tls.failed",
                            }:
                                item.setdefault("connection_events", []).append(
                                    dict(
                                        event=event, elapsed_ms=round((time.perf_counter() - start) * 1000, 3)
                                    )
                                )

                        async with client.stream(
                            "POST",
                            "https://api.deepseek.com/chat/completions",
                            **transport_body,
                            timeout=timeout,
                            extensions={"trace": connection_trace},
                            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                        ) as response:
                            response_received = True
                            item["response_headers_received"] = True
                            item["response_headers_ms"] = round((time.perf_counter() - start) * 1000, 3)
                            item["http_status"] = response.status_code
                            if response.status_code != 200:
                                code = "llm_http_" + str(response.status_code)
                                item.update(
                                    status="FAILED",
                                    error_code=code,
                                    error_category=error_category(code),
                                    estimated_yuan=0 if response.status_code < 500 else None,
                                    outcome="rejected" if response.status_code < 500 else "unknown",
                                )
                                if (
                                    response.status_code in (429, 500, 502, 503, 504)
                                    and attempt + 1 < attempts
                                ):
                                    uncertain_retry |= response.status_code >= 500
                                    await asyncio.sleep(config.retry_backoff_seconds * (attempt + 1))
                                    continue
                                raise ProviderError(code)
                            finished = False
                            async for line in response.aiter_lines():
                                if not line.startswith("data:"):
                                    continue
                                raw = line[5:].strip()
                                if raw == "[DONE]":
                                    if not finished:
                                        raise ProviderError("llm_stream_incomplete")
                                    item.update(status="COMPLETED", outcome="complete")
                                    succeeded = True
                                    return
                                if len(raw) > 65536:
                                    raise ProviderError("llm_event_limit")
                                value = json.loads(raw)
                                if value.get("id") and not value.get("usage"):
                                    yield dict(provider_id=value["id"])
                                if value.get("usage"):
                                    usage = {
                                        k: v
                                        for k, v in value["usage"].items()
                                        if k
                                        in (
                                            "prompt_tokens",
                                            "completion_tokens",
                                            "total_tokens",
                                            "prompt_cache_hit_tokens",
                                            "prompt_cache_miss_tokens",
                                        )
                                        and type(v) is int
                                        and v >= 0
                                    }
                                    item["usage"] = usage
                                    if cost := breakdown(usage, when):
                                        item.update(cost)
                                    yield dict(
                                        usage=usage,
                                        model=value.get("model"),
                                        provider_id=value.get("id"),
                                        uncertain_retry=uncertain_retry,
                                    )
                                for choice in value.get("choices", []):
                                    if choice.get("finish_reason"):
                                        if choice["finish_reason"] != "stop":
                                            raise ProviderError("llm_output_" + str(choice["finish_reason"]))
                                        finished = True
                                    content = choice.get("delta", {}).get("content")
                                    if content:
                                        if not isinstance(content, str):
                                            raise ProviderError("llm_protocol_error")
                                        if not started:
                                            item["first_content_ms"] = round(
                                                (time.perf_counter() - start) * 1000, 3
                                            )
                                        started = True
                                        yield {"text": content}
                            raise ProviderError("llm_stream_incomplete")
                    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                        if isinstance(exc, httpx.ConnectTimeout):
                            item["timeout_phase"] = "connect"
                        if response_received:
                            item.update(error_code="llm_protocol_error", error_category="unknown_outcome")
                            raise ProviderError("llm_protocol_error") from None
                        item.update(
                            status="FAILED",
                            error_code="llm_connection_failed",
                            error_category="retryable",
                            estimated_yuan=0,
                            outcome="not_connected",
                        )
                        if attempt + 1 < attempts and not started:
                            await asyncio.sleep(config.retry_backoff_seconds * (attempt + 1))
                            continue
                        raise ProviderError("llm_connection_failed") from None
                    except httpx.TimeoutException as exc:
                        if isinstance(exc, httpx.ReadTimeout):
                            phase = "stream_read" if response_received else "response_headers"
                        elif isinstance(exc, httpx.WriteTimeout):
                            phase = "request_write"
                        elif isinstance(exc, httpx.PoolTimeout):
                            phase = "connection_pool"
                        else:
                            phase = "unclassified_http"
                        item.update(
                            error_code="llm_timeout", error_category="unknown_outcome", timeout_phase=phase
                        )
                        raise ProviderError("llm_timeout") from None
                    except (httpx.HTTPError, ValueError, KeyError, TypeError):
                        item.update(error_code="llm_protocol_error", error_category="unknown_outcome")
                        raise ProviderError("llm_protocol_error") from None
                    except ProviderError as exc:
                        item.update(error_code=exc.code, error_category=error_category(exc.code))
                        raise
                    except (asyncio.CancelledError, GeneratorExit):
                        item.update(
                            status="CANCELLED", error_code="client_cancelled", error_category="cancelled"
                        )
                        raise
                    finally:
                        if item["status"] == "RUNNING":
                            item["status"] = "FAILED"
                        item.update(
                            content_started=started,
                            ended_at=datetime.now(timezone.utc).isoformat(),
                            latency_ms=round((time.perf_counter() - start) * 1000, 3),
                        )
                        self.attempts.append(item)
                        record_call(item)
        except ProviderError as exc:
            action = "failure" if error_category(exc.code) in {"retryable", "unknown_outcome"} else "success"
            await asyncio.to_thread(self.circuit.change, action, permit)
            raise
        finally:
            await asyncio.shield(
                asyncio.to_thread(self.circuit.change, "success" if succeeded else "abandon", permit)
            )
