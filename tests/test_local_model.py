"""Local identity/zero-fee guards; no model generation or fake Human labels."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from citeweave.conversation_provider import CallAuthorization
from citeweave.local_model import LocalAccounting, LocalLlamaFunctions, LocalLlamaProvider, LocalModelSpec


def test_main_local_agent_composition_constructs_the_real_retriever_and_tools_without_transport(monkeypatch):
    from types import SimpleNamespace

    import citeweave.local_research as composition
    import citeweave.settings as configuration
    from citeweave.agent_source_acquisition import SourceAcquisitionTools
    from citeweave.local_model import VerifiedLocalModel
    from citeweave.model_client import ModelGateway

    backend = object.__new__(VerifiedLocalModel)
    backend.identity = "a" * 64
    backend.spec = SimpleNamespace(
        model="cw-local-qwen3-4b-q4km",
        model_sha256="b" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
        max_requests=10,
        phase_timeout_seconds=120,
    )
    monkeypatch.setattr(composition, "backend_from", lambda _: backend)
    monkeypatch.setattr(configuration, "settings", lambda: configuration.Settings(_env_file=None))
    service = composition.build_agent(Path("authored-manifest-not-read"))
    assert isinstance(service.retriever.model, ModelGateway)
    assert service.tools_factory is SourceAcquisitionTools
    assert service.configuration["backend"] == "llama_cpp_local"
    assert service.configuration["answer_validation"] == "bounded-source-validation-v1"


def test_local_schema_constraint_is_the_existing_declared_schema_and_rejects_remote_refs():
    import json

    from citeweave.llm import ProviderError
    from citeweave.local_model import interpretation_response_format

    schema = {"type": "object", "properties": {"mode": {"enum": ["keep", "shift"]}}}
    messages = [
        {"role": "system", "content": "unchanged"},
        {"role": "user", "content": json.dumps({"output_schema": schema})},
    ]
    before = json.dumps(messages)
    assert interpretation_response_format(messages) == {"type": "json_object", "schema": schema}
    assert json.dumps(messages) == before
    messages[1]["content"] = json.dumps(
        {"output_schema": {"type": "object", "$ref": "https://example.org/schema"}}
    )
    with pytest.raises(ProviderError, match="external_schema_ref"):
        interpretation_response_format(messages)


def test_empty_history_cannot_offer_document_uuids_as_historical_source_refs():
    import json

    from citeweave.local_model import interpretation_response_format

    payload = dict(
        output_schema={
            "type": "object",
            "properties": {
                "relevant_sources": {"type": "array"},
                "dependency": {"enum": ["none", "required", "unresolved"]},
            },
        },
        candidate_history={"groups": [], "working_state": []},
    )
    messages = [{"role": "system", "content": "unchanged"}, {"role": "user", "content": json.dumps(payload)}]
    assert (
        interpretation_response_format(messages)["schema"]["properties"]["relevant_sources"]["maxItems"] == 0
    )
    assert (
        "maxItems"
        not in json.loads(messages[1]["content"])["output_schema"]["properties"]["relevant_sources"]
    )
    assert interpretation_response_format(messages)["schema"]["properties"]["dependency"]["enum"] == [
        "none",
        "unresolved",
    ]
    assert json.loads(messages[1]["content"])["output_schema"]["properties"]["dependency"]["enum"] == [
        "none",
        "required",
        "unresolved",
    ]
    payload["candidate_history"]["working_state"] = [{"actual": "state provenance"}]
    messages[1]["content"] = json.dumps(payload)
    assert (
        "maxItems" not in interpretation_response_format(messages)["schema"]["properties"]["relevant_sources"]
    )
    assert (
        "required" in interpretation_response_format(messages)["schema"]["properties"]["dependency"]["enum"]
    )


def authorization(**updates):
    return CallAuthorization(
        **dict(
            dict(
                id=uuid4(),
                run_id=uuid4(),
                purpose="generation",
                provider="deepseek",
                model="deepseek-flash",
                price_revision="deepseek-flash-CNY-2026-09-13",
                prompt_revision="authored-guard-control",
                request_hash="a" * 64,
                input_tokens=100,
                output_tokens=50,
                max_yuan=Decimal("0.01"),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
                max_attempts=1,
            ),
            **updates,
        )
    )


@pytest.mark.parametrize(
    "updates",
    [
        dict(max_yuan=Decimal(0)),
        dict(model="cw-local-qwen3-4b-q4km"),
        dict(price_revision="local-inference-zero-provider-fee-v1"),
    ],
)
def test_paid_provider_cannot_acquire_zero_fee_or_local_identity(updates):
    with pytest.raises(ValidationError):
        authorization(**updates)


@pytest.mark.parametrize(
    "model", ["cw-local-qwen3-4b-q4km", "cw-local-qwen3-8b-q4km", "cw-local-qwen3-14b-q4km"]
)
def test_local_authorization_requires_all_four_bound_fields_and_single_send(model):
    local = dict(
        provider="llama_cpp_local",
        model=model,
        price_revision="local-inference-zero-provider-fee-v1",
        max_yuan=Decimal(0),
    )
    assert authorization(**local).max_yuan == 0
    for change in [dict(max_attempts=2), dict(max_yuan=Decimal("0.01")), dict(model="deepseek-flash")]:
        with pytest.raises(ValidationError):
            authorization(**(local | change))
    with pytest.raises(ValidationError):
        authorization(**(local | dict(provider="deepseek")))


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.org/v1/chat/completions",
        "http://localhost:18082/v1/chat/completions",
        "http://127.0.0.1:18082@evil.example/v1/chat/completions",
        "http://127.0.0.1:18082/v1/chat/completions?upstream=remote",
    ],
)
def test_model_configuration_cannot_select_external_or_ambiguous_destination(endpoint):
    with pytest.raises(ValidationError):
        LocalModelSpec(
            revision="llama-cpp-loopback-v1",
            endpoint=endpoint,
            model="cw-local-qwen3-4b-q4km",
            model_file=Path("authored"),
            model_sha256="a" * 64,
            executable=Path("authored.exe"),
            executable_sha256="b" * 64,
            process_id=1,
            process_created_at=1.0,
            command_sha256="c" * 64,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
            max_requests=10,
            context_tokens=8192,
            max_output_tokens=1024,
        )


@pytest.mark.parametrize("adapter", [LocalAccounting, LocalLlamaFunctions, LocalLlamaProvider])
def test_arbitrary_client_cannot_claim_verified_local_processing(adapter):
    with pytest.raises(ValueError, match="verified_local_backend_required"):
        adapter(object())


def test_local_phase_limit_is_explicit_finite_and_never_extends_the_run_deadline():
    from citeweave.local_model import VerifiedLocalModel

    fields = dict(
        revision="llama-cpp-loopback-v1",
        endpoint="http://127.0.0.1:18082/v1/chat/completions",
        model="cw-local-qwen3-4b-q4km",
        model_file=Path("authored"),
        model_sha256="a" * 64,
        executable=Path("authored.exe"),
        executable_sha256="b" * 64,
        process_id=1,
        process_created_at=1.0,
        command_sha256="c" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        max_requests=10,
        context_tokens=8192,
        max_output_tokens=1024,
    )
    backend = object.__new__(VerifiedLocalModel)
    backend.spec = LocalModelSpec(**fields)
    assert backend.phase_timeout(450) == 120  # Old immutable manifests keep their limit.
    assert backend.spec.tool_timeout_seconds == 8
    assert LocalModelSpec(**fields, tool_timeout_seconds=45).tool_timeout_seconds == 45
    for invalid in (0, 121, True):
        with pytest.raises(ValidationError):
            LocalModelSpec(**fields, tool_timeout_seconds=invalid)
    backend.spec = LocalModelSpec(**fields, phase_timeout_seconds=360)
    assert backend.phase_timeout(450) == 360
    assert backend.phase_timeout(74) == 74
    backend.spec = LocalModelSpec(
        **(fields | dict(max_output_tokens=8192)), phase_timeout_seconds=1800, run_timeout_seconds=7200
    )
    assert backend.phase_timeout(2000) == 1800
    assert backend.phase_timeout(74) == 74
    for invalid in [0, 1801, True, 120.5]:
        with pytest.raises(ValidationError):
            LocalModelSpec(**fields, phase_timeout_seconds=invalid)
    assert backend.spec.agent_final_schema == "legacy"
    explicit = LocalModelSpec(**(fields | dict(max_output_tokens=3072, agent_final_schema="closure-v1")))
    assert explicit.max_output_tokens == 3072
    for invalid in [8193, True, 2048.5]:
        with pytest.raises(ValidationError):
            LocalModelSpec(**(fields | dict(max_output_tokens=invalid)))
    assert LocalModelSpec(**(fields | dict(model="cw-local-qwen3-8b-q4km"))).model.endswith("8b-q4km")
    with pytest.raises(ValidationError):
        LocalModelSpec(**(fields | dict(model="unbound-local-model")))


@pytest.mark.parametrize("expected", ["cw-local-qwen3-4b-q4km", "cw-local-qwen3-8b-q4km"])
@pytest.mark.parametrize("response_matches", [False, True])
def test_local_function_response_cannot_relabel_one_model_as_another(monkeypatch, expected, response_matches):
    from types import SimpleNamespace

    import httpx

    from citeweave.agent_service import AgentTransportError
    from citeweave.local_model import VerifiedLocalModel

    backend = object.__new__(VerifiedLocalModel)
    backend.spec = SimpleNamespace(
        model=expected, endpoint="http://127.0.0.1:1/v1/chat/completions", response_projection="server-native"
    )
    monkeypatch.setattr(backend, "check_request", lambda body: None)
    actual = expected if response_matches else "cw-local-qwen3-other"
    original_client = httpx.Client
    monkeypatch.setattr(
        "citeweave.local_model.httpx.Client",
        lambda **kw: original_client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"model": actual})), **kw
        ),
    )
    provider = LocalLlamaFunctions(backend)
    sent = []
    if response_matches:
        assert provider.complete({}, before_send=lambda: sent.append(True), timeout=1)["model"] == expected
    else:
        with pytest.raises(AgentTransportError, match="response_identity"):
            provider.complete({}, before_send=lambda: sent.append(True), timeout=1)
        assert provider.last_wire_response is None
    assert sent == [True]  # A model mismatch never authorizes an automatic resend.


def test_explicit_qwen_sampler_is_frozen_before_hashing_without_changing_legacy_wire():
    from types import SimpleNamespace

    from citeweave.llm import ProviderError
    from citeweave.local_model import QWEN3_NONTHINKING_SAMPLER, VerifiedLocalModel
    from citeweave.provider_accounting import request_hash

    backend = object.__new__(VerifiedLocalModel)
    backend.spec = SimpleNamespace(model="cw-local-qwen3-8b-q4km", max_output_tokens=3072)
    backend.verify = lambda: None
    original = dict(
        model=backend.spec.model,
        max_tokens=3072,
        stream=False,
        messages=[dict(role="user", content="unchanged actual source")],
    )
    assert backend.sampling_request(original) == original
    backend.check_request(original)
    backend.spec.sampling_profile = "qwen3-nonthinking-v1"
    prepared = backend.sampling_request(original)
    backend.check_request(prepared)
    assert prepared == original | QWEN3_NONTHINKING_SAMPLER
    assert request_hash(prepared) != request_hash(original)
    assert prepared["messages"] == original["messages"] and "temperature" not in original
    assert backend.sampling_request(prepared) == prepared
    for change in [dict(temperature=0), dict(seed=1), dict(top_p=0.95), dict(presence_penalty=0)]:
        with pytest.raises(ProviderError, match="local_model_sampling_identity"):
            backend.check_request(prepared | change)
    with pytest.raises(ProviderError, match="local_model_sampling_identity"):
        backend.check_request(original)
    backend.spec.sampling_profile = "server-default"
    with pytest.raises(ProviderError, match="local_model_request_fields"):
        backend.check_request(prepared)
