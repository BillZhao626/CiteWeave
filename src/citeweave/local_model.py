"""A verified local llama.cpp process; no external fallback or provider keys."""

import copy
import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
import psutil
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from citeweave.llm import ProviderError
from citeweave.local_model_identity import FOUR_B, LocalModelName
from citeweave.provider_accounting import request_hash, serialize_request

PROVIDER = "llama_cpp_local"
MODEL = FOUR_B  # Backward-compatible default; active identity always comes from the verified manifest.
RATE_CARD = "local-inference-zero-provider-fee-v1"
QWEN3_NONTHINKING_SAMPLER = dict(
    temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, seed=0
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def interpretation_response_format(messages):
    """Compile the already declared product schema; never infer a new contract."""
    import json

    try:
        payload = json.loads(messages[1]["content"])
        schema = payload["output_schema"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise ProviderError("local_interpretation_schema_unavailable") from None
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ProviderError("local_interpretation_schema_invalid")

    def check(value):
        if isinstance(value, dict):
            if "$ref" in value and not str(value["$ref"]).startswith("#/"):
                raise ProviderError("local_interpretation_external_schema_ref")
            for child in value.values():
                check(child)
        elif isinstance(value, list):
            for child in value:
                check(child)

    check(schema)
    # A document version is not a historical acceptance/turn identity. With no
    # offered history or state there are exactly zero legal relevant_sources.
    history = payload.get("candidate_history")
    if (
        isinstance(history, dict)
        and history.get("groups") == []
        and history.get("working_state") == []
        and "relevant_sources" in schema.get("properties", {})
    ):
        schema["properties"]["relevant_sources"]["maxItems"] = 0
        dependency = schema["properties"].get("dependency", {})
        if dependency.get("enum") == ["none", "required", "unresolved"]:
            # Source cross-references are not conversation history. Keep the
            # unresolved clarification branch; no inherited rewrite is possible.
            dependency["enum"] = ["none", "unresolved"]
    return dict(type="json_object", schema=schema)


def closure_output_schema(exact_required):
    """Use an existing legal output representation, without duplicate arrays."""
    from citeweave.agent_closure import ClosureFinal

    schema = ClosureFinal.model_json_schema()
    schema["properties"].pop("citations")  # Inline labels already bind citations.
    if exact_required:
        from citeweave.answering import REFUSAL

        definitions = schema.pop("$defs")
        refusal = copy.deepcopy(schema)
        refusal["properties"]["answer"] = {"const": REFUSAL}
        refusal["properties"].pop("quotes")
        schema["required"].append("quotes")
        schema["properties"]["quotes"]["minItems"] = 1
        return {"$defs": definitions, "anyOf": [refusal, schema]}
    else:
        schema["properties"].pop("quotes")
        schema.pop("$defs", None)
    return schema


class LocalModelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["llama-cpp-loopback-v1"]
    endpoint: str = Field(pattern=r"^http://127\.0\.0\.1:[1-9][0-9]{0,4}/v1/chat/completions$")
    model: LocalModelName
    model_file: Path
    model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    executable: Path
    executable_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    process_id: int = Field(gt=0)
    process_created_at: float
    command_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expires_at: AwareDatetime
    max_requests: int = Field(gt=0, le=128)
    context_tokens: int = Field(ge=4096, le=32768)
    max_output_tokens: int = Field(gt=0, le=8192, strict=True)
    agent_final_schema: Literal["legacy", "closure-v1", "claim-blocks-v1"] = "legacy"
    initial_source_catalogue: bool = Field(default=False, strict=True)
    phase_timeout_seconds: int = Field(default=120, ge=30, le=1800, strict=True)
    run_timeout_seconds: int = Field(default=480, ge=30, le=7200, strict=True)
    tool_timeout_seconds: int = Field(default=8, ge=1, le=120, strict=True)
    response_projection: Literal["server-native", "qwen3-envelope-v1"] = "server-native"
    source_identity_resolution: bool = Field(default=False, strict=True)
    agent_read_before_final: bool = Field(default=False, strict=True)
    text_non_thinking: bool = Field(default=False, strict=True)
    sampling_profile: Literal["server-default", "qwen3-nonthinking-v1"] = "server-default"


class VerifiedLocalModel:
    def __init__(self, path, expected):
        self.path = Path(path).resolve()
        if self.path.is_symlink() or sha(self.path.read_bytes()) != expected:
            raise ValueError("local_model_manifest_identity")
        self.spec = LocalModelSpec.model_validate_json(self.path.read_bytes())
        self.identity = expected
        self.files = []
        for file, digest in [
            (self.spec.model_file, self.spec.model_sha256),
            (self.spec.executable, self.spec.executable_sha256),
        ]:
            if file.is_symlink() or not file.is_file():
                raise ValueError("local_model_file_unavailable")
            hasher = hashlib.sha256()
            with file.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(block)
            if hasher.hexdigest() != digest:
                raise ValueError("local_model_file_identity")
            self.files.append((file, file.stat().st_size, file.stat().st_mtime_ns))
        self.verify()

    @property
    def base(self):
        return self.spec.endpoint.removesuffix("/v1/chat/completions")

    def phase_timeout(self, remaining):
        return min(self.spec.phase_timeout_seconds, remaining)

    def verify(self):
        if sha(self.path.read_bytes()) != self.identity or datetime.now(timezone.utc) >= self.spec.expires_at:
            raise ProviderError("local_model_identity_or_expiry")
        for file, size, modified in self.files:
            stat = file.stat()
            if file.is_symlink() or (stat.st_size, stat.st_mtime_ns) != (size, modified):
                raise ProviderError("local_model_file_changed")
        process = psutil.Process(self.spec.process_id)
        args = process.cmdline()
        if (
            process.create_time() != self.spec.process_created_at
            or Path(process.exe()).resolve() != self.spec.executable.resolve()
            or sha(json.dumps(args, ensure_ascii=False, separators=(",", ":")).encode())
            != self.spec.command_sha256
            or "--host" not in args
            or args[args.index("--host") + 1] != "127.0.0.1"
            or "--model" not in args
            or (Path(process.cwd()) / args[args.index("--model") + 1]).resolve()
            != self.spec.model_file.resolve()
            or "--alias" not in args
            or args[args.index("--alias") + 1] != self.spec.model
        ):
            raise ProviderError("local_model_process_identity")
        port = urlsplit(self.spec.endpoint).port
        if "--ctx-size" not in args or args[args.index("--ctx-size") + 1] != str(self.spec.context_tokens):
            raise ProviderError("local_model_context_identity")
        if (
            "--port" not in args
            or args[args.index("--port") + 1] != str(port)
            or not any(
                c.status == psutil.CONN_LISTEN and c.laddr.ip == "127.0.0.1" and c.laddr.port == port
                for c in process.net_connections(kind="tcp")
            )
        ):
            raise ProviderError("local_model_listener_identity")

    def check_request(self, body):
        self.verify()
        if (
            body.get("model") != self.spec.model
            or type(body.get("max_tokens")) is not int
            or not 0 < body["max_tokens"] <= self.spec.max_output_tokens
        ):
            raise ProviderError("local_model_request_identity")
        if len(serialize_request(body)) > 131072:
            raise ProviderError("local_model_request_byte_limit")
        sampler = self.sampling_parameters()
        if any(body.get(k) != v for k, v in sampler.items()):
            raise ProviderError("local_model_sampling_identity")
        if "chat_template_kwargs" in body and (
            not self.spec.text_non_thinking
            or body["chat_template_kwargs"] != {"enable_thinking": False}
            or type(body["chat_template_kwargs"]["enable_thinking"]) is not bool
        ):
            raise ProviderError("local_model_template_override_unbound")
        if set(body) - {
            "model",
            "messages",
            "max_tokens",
            "stream",
            "stream_options",
            "tools",
            "tool_choice",
            "response_format",
            "chat_template_kwargs",
            *sampler,
        }:
            raise ProviderError("local_model_request_fields")

    def sampling_parameters(self):
        if getattr(self.spec, "sampling_profile", "server-default") == "qwen3-nonthinking-v1":
            return dict(QWEN3_NONTHINKING_SAMPLER)
        return {}

    def sampling_request(self, body):
        # Applied BEFORE measurement, admission and immutable wire hashing in
        # both product paths. Old manifests keep their exact server-default wire.
        return {**body, **self.sampling_parameters()}

    def normal_request(self, body):
        body = self.sampling_request(body)
        if getattr(self.spec, "text_non_thinking", False):
            body["chat_template_kwargs"] = {"enable_thinking": False}
        return body

    def agent_request(self, body):
        body = {k: v for k, v in body.items() if k != "thinking"}
        body["model"] = self.spec.model
        if (
            getattr(self.spec, "agent_final_schema", "legacy") in {"closure-v1", "claim-blocks-v1"}
            and body.get("tool_choice") == "none"
            and body.get("response_format", {}).get("type") == "json_object"
        ):
            try:
                marker, raw = body["messages"][2]["content"].split("\n", 1)
                budget = json.loads(raw)
                if (
                    marker != "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_A13"
                    or budget["final_phase"] is not True
                    or type(budget["exact_quote_required"]) is not bool
                    or "tools" in body
                ):
                    raise ValueError
            except (KeyError, IndexError, TypeError, ValueError):
                raise ProviderError("local_agent_final_contract_unbound") from None
            if self.spec.agent_final_schema == "claim-blocks-v1":
                from citeweave.agent_claim_blocks import claim_output_schema

                schema = claim_output_schema(
                    budget.get("visible_evidence_labels"), budget["exact_quote_required"]
                )
            else:
                schema = closure_output_schema(budget["exact_quote_required"])
            body["response_format"] = dict(type="json_object", schema=schema)
        return self.sampling_request(body)

    def measure(self, body):
        self.check_request(body)
        template = {
            k: body[k]
            for k in ("messages", "tools", "tool_choice", "response_format", "chat_template_kwargs")
            if k in body
        }
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=5) as client:
            response = client.post(self.base + "/apply-template", json=template)
            if response.status_code != 200 or len(response.content) > 128000:
                raise ProviderError("local_model_template_unavailable")
            prompt = response.json().get("prompt")
            if not isinstance(prompt, str):
                raise ProviderError("local_model_template_invalid")
            response = client.post(self.base + "/tokenize", json=dict(content=prompt, add_special=False))
            if response.status_code != 200 or len(response.content) > 512000:
                raise ProviderError("local_model_tokenizer_unavailable")
            tokens = response.json().get("tokens")
            if not isinstance(tokens, list) or any(type(t) is not int for t in tokens):
                raise ProviderError("local_model_tokenizer_invalid")
        count = len(tokens) + 16  # Small bounded generation-prefix allowance.
        if count + body["max_tokens"] > self.spec.context_tokens:
            raise ProviderError("local_model_context_overflow")
        return dict(
            identity="llama-local-template-tokenizer-v1:" + self.identity,
            request_hash=request_hash(body),
            input_tokens=count,
            output_tokens=body["max_tokens"],
            kind="local_template_tokenizer_bounded_allowance",
        )

    def admit_phase(self, db, request_sha256):
        from sqlalchemy import func, select, text

        from citeweave.conversation_contract import CoreConflict
        from citeweave.domain import ProviderPhaseRow

        if datetime.now(timezone.utc) >= self.spec.expires_at:
            raise CoreConflict("local_model_authorization_expired")
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": "cw-local-model:" + self.identity}
        )
        count = db.scalar(
            select(func.count())
            .select_from(ProviderPhaseRow)
            .where(
                ProviderPhaseRow.provider == PROVIDER,
                ProviderPhaseRow.prompt_revision.startswith("local:" + self.identity + ":"),
            )
        )
        if count >= self.spec.max_requests:
            raise CoreConflict("local_model_request_limit")
        active = db.scalars(
            select(ProviderPhaseRow).where(
                ProviderPhaseRow.provider == PROVIDER,
                ProviderPhaseRow.state.in_(["PREPARED", "DISPATCHED", "UNKNOWN"]),
            )
        ).all()
        if any(p.state != "UNKNOWN" or p.request_hash == request_sha256 for p in active):
            raise CoreConflict("local_model_pending_or_unknown_replay")


@lru_cache(maxsize=4)
def verified_model(path, expected):
    return VerifiedLocalModel(path, expected)


class LocalAccounting:
    def __init__(self, backend):
        if type(backend) is not VerifiedLocalModel:
            raise ValueError("verified_local_backend_required")
        self.backend = backend
        self.identity = "llama-local-template-tokenizer-v1:" + backend.identity

    def measure(self, body):
        return self.backend.measure(body)


class LocalLlamaProvider:
    def __init__(self, backend):
        if type(backend) is not VerifiedLocalModel:
            raise ValueError("verified_local_backend_required")
        self.backend = backend
        self.max_attempts = 1

    async def stream_request(self, body, *, before_send=None):
        self.backend.check_request(body)
        if self.max_attempts != 1 or body.get("stream") is not True:
            raise ProviderError("local_model_single_send_required")
        if before_send is not None:
            before_send()
        try:
            async with httpx.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=self.backend.spec.phase_timeout_seconds
            ) as client:
                async with client.stream(
                    "POST",
                    self.backend.spec.endpoint,
                    content=serialize_request(body),
                    headers={"Content-Type": "application/json"},
                ) as response:
                    if response.status_code != 200:
                        raise ProviderError("local_model_http_error")
                    size = 0
                    async for line in response.aiter_lines():
                        size += len(line.encode("utf8"))
                        if size > 2**20:
                            raise ProviderError("local_model_response_limit")
                        if not line.startswith("data: ") or line[6:] == "[DONE]":
                            continue
                        value = json.loads(line[6:])
                        if value.get("model") != self.backend.spec.model:
                            raise ProviderError("local_model_response_identity")
                        choices = value.get("choices", [])
                        text = choices[0].get("delta", {}).get("content", "") if choices else ""
                        yield dict(
                            text=text or "",
                            provider_id=value.get("id"),
                            model=value.get("model"),
                            **(
                                dict(
                                    usage={
                                        k: v
                                        for k, v in value["usage"].items()
                                        if k in {"prompt_tokens", "completion_tokens", "total_tokens"}
                                    }
                                )
                                if value.get("usage") is not None
                                else {}
                            ),
                        )
        except (httpx.HTTPError, json.JSONDecodeError):
            raise ProviderError("local_model_transport_unknown") from None


class LocalLlamaFunctions:
    def __init__(self, backend):
        if type(backend) is not VerifiedLocalModel:
            raise ValueError("verified_local_backend_required")
        self.backend = backend
        self.last_wire_response = None

    def complete(self, body, *, before_send, timeout):
        from citeweave.agent_service import AgentTransportError

        self.backend.check_request(body)
        before_send()
        try:
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=timeout) as client:
                response = client.post(
                    self.backend.spec.endpoint,
                    content=serialize_request(body),
                    headers={"Content-Type": "application/json"},
                )
                if response.status_code != 200 or len(response.content) > 65536:
                    raise AgentTransportError("local_model_http_or_response_limit")
                value = response.json()
                if value.get("model") != self.backend.spec.model:
                    raise AgentTransportError("local_model_response_identity")
                self.last_wire_response = response.content.decode("utf8")
                if self.backend.spec.response_projection == "qwen3-envelope-v1":
                    from citeweave.local_tool_envelope import project_response

                    value = project_response(value, body, self.last_wire_response)
                return value
        except (httpx.HTTPError, json.JSONDecodeError):
            raise AgentTransportError("local_model_transport_unknown") from None
