"""Production adapters for the existing Conversation orchestration and gateway.

An explicit, request-bound server policy is deployment input, never a public API
grant or a default spending budget. PostgreSQL owns the persisted authorization.
"""

import asyncio
import hashlib
import json
import logging
import os
import random
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4, uuid5

from pydantic import AwareDatetime, Field, model_validator

from citeweave import conversation_provider as ledger
from citeweave import conversations as core
from citeweave.answering import validate_citations
from citeweave.conversation_api import UnavailableRuntime
from citeweave.conversation_contract import Admission, CoreConflict, DurableDTO, Execution, StateSnapshot
from citeweave.conversation_evidence import produce
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_history import HistoryQuery
from citeweave.conversation_history_pg import RuntimeHistoryRead, read_history
from citeweave.conversation_interpretation import InterpretationDraft, InterpretationInput, interpret
from citeweave.costs import RATE_CARD, maximum_cost
from citeweave.db import transaction
from citeweave.generation_context import generation_user_content, record_context_budget
from citeweave.history_relevance import (
    CandidateHistory,
    candidate_messages,
    record_context_receipt,
    resolve_response,
)
from citeweave.interpretation_response import (
    record_interpretation_failure,
)
from citeweave.llm import DeepSeekProvider, ProviderError, completion_payload
from citeweave.model_client import ModelGateway
from citeweave.operational_trace import observe, operational_stage, record_fenced, safe_error_code
from citeweave.provider_accounting import DeepSeekAccounting, request_hash, serialize_request
from citeweave.runtime_reliability import retry_delay
from citeweave.schemas import Answer
from citeweave.settings import ROOT, settings
from citeweave.trace import bounded_stage


class PhasePlan(DurableDTO):
    purpose: str = Field(pattern="^(interpretation|generation|generation_review)$")
    input_tokens: int = Field(gt=0, strict=True)
    output_tokens: int = Field(gt=0, strict=True)
    request_hash: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    max_attempts: int = Field(default=1, ge=1, le=3, strict=True)
    timeout_seconds: int = Field(default=35, ge=1, le=600, strict=True)

    @model_validator(mode="after")
    def single_review_send(self):
        if self.purpose == "generation_review" and self.max_attempts != 1:
            raise ValueError("generation_review_single_send_required")
        return self


class RuntimePolicy(DurableDTO):
    """No numeric defaults. Loaded only from explicit server-side configuration."""

    workspace_id: UUID
    conversation_id: UUID
    request: Admission
    execution_deadline: AwareDatetime
    authorization_id: UUID
    authorization_deadline: AwareDatetime
    max_calls: int = Field(ge=0, strict=True)
    max_input_tokens: int = Field(ge=0, strict=True)
    max_output_tokens: int = Field(ge=0, strict=True)
    max_yuan: Decimal = Field(ge=0, max_digits=12, decimal_places=8, allow_inf_nan=False)
    phases: tuple[PhasePlan, ...]
    history_scan_limit: int = Field(gt=0, le=2147483646, strict=True)
    history_statement_ms: int = Field(gt=0, le=2147483647, strict=True)
    context_max_bytes: int = Field(gt=0, strict=True)
    # A structured, server-reviewed intent is bound to this exact request.
    # Absent one, use the existing Interpreter seam through the paid gateway.
    reviewed_interpretation: InterpretationDraft | None = None
    history_query: HistoryQuery | None = None
    history_recall: Literal["current-v1", "lexical-v1", "lexical-guidance-v2"] = "current-v1"
    history_group_member_cap: Literal[8, 16] = 8
    answer_validation: str = Field(default="legacy", pattern="^(legacy|bounded-source-validation-v1)$")
    backend: Literal["deepseek", "llama_cpp_local"] = "deepseek"
    local_model_manifest_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    generation_reasoning_effort: Literal["low", "high", "max"] | None = None
    source_identity_resolution: bool = False
    navigation_policy: Literal["selected-routes-v1", "native-recall-first-v1"] = "selected-routes-v1"


def generation_messages(context, prompt, *, source_identity=False):
    content = generation_user_content(context)
    if source_identity:
        from citeweave.source_identity import identity_facts

        projected = identity_facts(
            context.evidence.citations,
            {b.version_id: b.source_metadata for b in context.evidence.snapshot.bindings},
        )
        if projected:
            facts, metadata = projected
            content += "\n" + json.dumps(
                dict(
                    source_identity_facts=[f.model_dump(mode="json") for f in facts],
                    registered_source_metadata=metadata,
                    authority="LITERAL_BODY_IDENTITY_SEPARATE_FROM_SOURCE_REGISTRATION_NOT_TECHNICAL_SUPPORT",
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            )
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": content},
    ]


def interpretation_messages(context):
    # New seam contract, not a tuned replacement for any existing answer prompt.
    prompt = (ROOT / "prompts/conversation-interpretation-v1.txt").read_text(encoding="utf-8")
    sources = {s.ref: s for g in context.history.selected for s in g.sources}
    value = dict(
        authority="contextual_intent_not_evidence",
        question=context.request.question,
        scope=context.request.scope.model_dump(mode="json"),
        required=[t.model_dump(mode="json") for t in context.required],
        history=[
            dict(
                source=s.ref.model_dump(mode="json"),
                question=s.request.question,
                signals=s.signals.model_dump(mode="json"),
                relations=[r.model_dump(mode="json") for r in s.relations],
            )
            for s in sources.values()
        ],
        working_state=[s.model_dump(mode="json") for s in context.history.state_projection],
        output_schema=InterpretationDraft.model_json_schema(),
    )
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(value, ensure_ascii=False, separators=(",", ":"))},
    ]


def apply_active_choice(context, draft, *, run_id, raw):
    """Persist a separate application-operation proof before using its draft.

    The original Provider response and original domain decision are unchanged.
    PostgreSQL acceptance still revalidates the effective operation and state.
    """
    if not settings().interpretation_active_choice:
        return draft
    from citeweave.active_choice import try_active_choice_resolution

    resolution = try_active_choice_resolution(context, draft, enabled=True)
    if resolution is None:
        return draft
    value = dict(
        run_id=str(UUID(str(run_id))),
        kind="application_active_choice_not_provider_declaration_not_evidence",
        original_response_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        context_sha256=hashlib.sha256(context.model_dump_json().encode("utf-8")).hexdigest(),
        original_draft=draft.model_dump(mode="json"),
        effective_draft=resolution.draft.model_dump(mode="json"),
        operation=resolution.receipt.model_dump(mode="json"),
        decision_delta_identity=resolution.decision.delta_identity,
    )
    record_interpretation_operation(run_id, value)
    return resolution.draft


def record_interpretation_operation(run_id, value, *, revision=None):
    try:
        root = ROOT / ".runtime/interpretation-operations"
        directory = (root / revision if revision else root) / str(UUID(str(run_id)))
        directory.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with (directory / "receipt.json").open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        code = (
            "interpretation_operation_receipt_unavailable"
            if revision
            else "active_choice_receipt_unavailable"
        )
        raise CoreConflict(code) from exc


def apply_independent_after_clarification(context, draft, *, run_id, raw):
    if not settings().interpretation_independent_after_clarification:
        return draft
    from citeweave.independent_after_clarification import REVISION, resolve_independent_after_clarification

    resolution = resolve_independent_after_clarification(context, draft)
    if resolution is None:
        return draft
    record_interpretation_operation(
        run_id,
        dict(
            kind="application_decision_not_provider_declaration_not_evidence",
            revision=REVISION,
            run_id=str(run_id),
            original_response_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            context_sha256=hashlib.sha256(context.model_dump_json().encode("utf-8")).hexdigest(),
            original_draft=draft.model_dump(mode="json"),
            effective_draft=resolution.draft.model_dump(mode="json"),
            proof=resolution.proof.model_dump(mode="json"),
        ),
        revision=REVISION,
    )
    return resolution.draft


class RuntimeCalls:
    def __init__(self, workspace, run, policy, accounting, provider_factory=DeepSeekProvider):
        self.workspace, self.run, self.policy = workspace, run, policy
        self.accounting, self.provider_factory = accounting, provider_factory
        self.completed_requests = {}
        self.local_backend = None
        if policy.backend == "llama_cpp_local":
            from citeweave.local_model import LocalLlamaProvider

            delegate = provider_factory()
            if (
                type(delegate) is not LocalLlamaProvider
                or delegate.backend.identity != policy.local_model_manifest_sha256
            ):
                raise CoreConflict("local_model_policy_identity")
            self.local_backend = delegate.backend

    def request(self, purpose, messages):
        plans = [p for p in self.policy.phases if p.purpose == purpose]
        if len(plans) != 1:
            raise CoreConflict("provider_phase_not_authorized")
        plan = plans[0]
        body = completion_payload(messages, settings().deepseek_model, plan.output_tokens)
        if purpose == "generation" and getattr(self.policy, "generation_reasoning_effort", None) is not None:
            if self.local_backend is not None:
                raise CoreConflict("remote_thinking_profile_not_local")
            from citeweave.generation_context import repeated_measurements

            if not (
                self.policy.generation_reasoning_effort == "low"
                and settings().generation_record_output
                and repeated_measurements(messages)
            ):
                body.update(
                    thinking={"type": "enabled"}, reasoning_effort=self.policy.generation_reasoning_effort
                )
        if self.local_backend is not None:
            body["model"] = self.local_backend.spec.model
            body.pop("thinking")
            if purpose == "interpretation":
                from citeweave.local_model import interpretation_response_format

                body["response_format"] = interpretation_response_format(messages)
            body = self.local_backend.normal_request(body)
        wire_bytes = len(serialize_request(body))
        record_context_budget(
            stage=purpose + "_wire",
            request_bytes=wire_bytes,
            system_bytes=len(messages[0]["content"].encode("utf-8")),
            user_bytes=len(messages[1]["content"].encode("utf-8")),
            limit_bytes=self.policy.context_max_bytes,
            accepted=wire_bytes <= self.policy.context_max_bytes,
        )
        if wire_bytes > self.policy.context_max_bytes:
            raise CoreConflict("conversation_context_overflow")
        measured = self.accounting.measure(body)
        record_context_budget(
            stage=purpose + "_tokens",
            input_tokens=measured["input_tokens"],
            output_tokens=plan.output_tokens,
            limit_input_tokens=plan.input_tokens,
            accepted=measured["input_tokens"] <= plan.input_tokens,
        )
        if measured["input_tokens"] > plan.input_tokens:
            raise CoreConflict("provider_input_authorization_exceeded")
        if plan.request_hash and plan.request_hash != request_hash(body):
            raise CoreConflict("provider_request_identity_conflict")
        return body, measured

    def call(self, purpose, messages, *, audit_request=None):
        body, measured = self.request(purpose, messages)
        plan = next(p for p in self.policy.phases if p.purpose == purpose)
        grant = ledger.CallAuthorization(
            id=uuid5(self.policy.authorization_id, purpose),
            run_id=self.run.id,
            purpose=purpose,
            provider="llama_cpp_local" if self.local_backend is not None else "deepseek",
            model=body["model"],
            price_revision="local-inference-zero-provider-fee-v1"
            if self.local_backend is not None
            else RATE_CARD,
            prompt_revision=(
                "local:" + self.local_backend.identity + ":"
                if self.local_backend is not None
                else "conversation-v1:"
            )
            + hashlib.sha256(messages[0]["content"].encode()).hexdigest()
            + ":"
            + hashlib.sha256(self.accounting.identity.encode()).hexdigest()[:16],
            request_hash=request_hash(body),
            input_tokens=measured["input_tokens"],
            output_tokens=body["max_tokens"],
            max_yuan=Decimal(0)
            if self.local_backend is not None
            else maximum_cost(measured["input_tokens"], body["max_tokens"]),
            expires_at=self.policy.authorization_deadline,
            max_attempts=plan.max_attempts,
        )
        if audit_request is not None:
            audit_request(body, measured)
        phase = ledger.prepare(
            self.workspace,
            self.run,
            grant,
            **(dict(local_policy=self.local_backend) if self.local_backend is not None else {}),
        )
        if phase.state != "PREPARED":
            raise CoreConflict("provider_phase_not_dispatchable")
        value, receipt = asyncio.run(self._send(phase, body, timeout_seconds=plan.timeout_seconds))
        self.completed_requests[purpose] = (phase.id, json.loads(serialize_request(body)))
        return value, receipt

    def retain_native_candidate(self, context, raw, text, *, citation_presentation=None):
        from citeweave.answer_candidates import save_native_candidate

        phase_id, body = self.completed_requests["generation"]
        return save_native_candidate(
            self.workspace,
            "conversation",
            self.run.id,
            owner=self.run.owner,
            fence=self.run.fence,
            phase_id=phase_id,
            request_body=body,
            raw_output=raw,
            text=text,
            citations=tuple(context.evidence.citations),
            citation_presentation=citation_presentation,
        )

    def validate_native_candidate(self, context, text):
        from citeweave.answer_candidates import save_candidate_validation
        from citeweave.candidate_validation import assess_candidate

        checked = assess_candidate(
            context.original_question,
            text,
            context.evidence.citations,
            allow_arithmetic_correction=True,
            tex_arithmetic=settings().generation_tex_arithmetic,
            signed_groups=settings().generation_signed_groups,
            registered_sources={b.version_id: b.source_metadata for b in context.evidence.snapshot.bindings}
            if getattr(self.policy, "source_identity_resolution", False)
            else None,
        )
        identity = save_candidate_validation(
            self.workspace,
            "conversation",
            self.run.id,
            owner=self.run.owner,
            fence=self.run.fence,
            assessment=checked,
        )
        record_context_budget(
            stage="candidate_validation",
            validation_id=str(identity),
            candidate_sha256=checked.candidate_sha256,
            eligible=checked.eligible,
            checks=[c.model_dump(mode="json") for c in checked.checks],
            issues=[i.model_dump(mode="json") for i in checked.issues],
            corrections=list(checked.corrections),
            semantic_support=checked.semantic_support,
        )
        return checked

    async def _send(self, phase, body, *, timeout_seconds=35):
        from contextlib import aclosing

        while True:
            attempt = ledger.begin_attempt(self.workspace, self.run, phase.id)
            observed, text, dispatched = {}, "", False
            started = time.perf_counter()

            def before_send():
                nonlocal dispatched
                ledger.dispatch(self.workspace, self.run, phase.id, attempt=attempt)
                dispatched = True

            try:
                provider = self.provider_factory()
                provider.max_attempts = 1  # All retries belong to the durable ledger.
                remaining = (self.run.deadline - datetime.now(timezone.utc)).total_seconds()
                timeout = (
                    self.local_backend.phase_timeout(remaining)
                    if self.local_backend is not None
                    else min(timeout_seconds, remaining)
                )
                async with asyncio.timeout(timeout):
                    async with aclosing(provider.stream_request(body, before_send=before_send)) as stream:
                        async for part in stream:
                            text += part.get("text", "")
                            if len(text.encode("utf-8")) > self.policy.context_max_bytes:
                                raise CoreConflict("provider_response_overflow")
                            if part.get("usage") is not None:
                                observed["usage"] = part["usage"]
                            if part.get("provider_id"):
                                observed["request_id"] = part["provider_id"]
                observed["result_hash"] = hashlib.sha256(text.encode()).hexdigest()
                receipt = ledger.Observation.model_validate(observed)
                ledger.complete(
                    self.workspace,
                    self.run,
                    phase.id,
                    receipt,
                    attempt=attempt,
                    latency_ms=round((time.perf_counter() - started) * 1000, 3),
                )
                if receipt.usage and (
                    receipt.usage.prompt_tokens is not None
                    and receipt.usage.prompt_tokens > phase.input_tokens
                    or receipt.usage.completion_tokens is not None
                    and receipt.usage.completion_tokens > phase.output_tokens
                ):
                    raise CoreConflict("provider_usage_exceeded_authorization")
                return text, receipt
            except Exception as exc:
                code = (
                    exc.code
                    if isinstance(exc, ProviderError)
                    else "request_timeout"
                    if isinstance(exc, TimeoutError)
                    else "response_lost"
                    if dispatched
                    else "local_validation_failed"
                )
                if dispatched and (text or observed):
                    code = "response_lost"  # Partial success outweighs a retryable error name.
                try:
                    classification = ledger.fail_attempt(
                        self.workspace,
                        self.run,
                        phase.id,
                        attempt,
                        code,
                        dispatched=dispatched,
                        latency_ms=round((time.perf_counter() - started) * 1000, 3),
                        observation=ledger.Observation.model_validate(observed),
                    )
                except CoreConflict:
                    logging.info(
                        "conversation_provider_receipt_deferred run=%s attempt=%s", self.run.id, attempt
                    )
                    raise exc
                if classification != "RETRYABLE_KNOWN" or attempt >= phase.transport_limit:
                    raise
                delay = retry_delay(attempt, random.random())
                ledger.schedule_retry(self.workspace, self.run, phase.id, attempt, delay)
                await asyncio.sleep(delay)


class ProductionRuntime:
    def __init__(self, policy, accounting, *, model=None, provider_factory=DeepSeekProvider):
        self.policy, self.accounting = policy, accounting
        self.retriever = StructuralEvidenceRetriever(
            model=model or ModelGateway(),
            navigation_policy=getattr(policy, "navigation_policy", "selected-routes-v1"),
        )
        self.provider_factory = provider_factory
        self.local_backend = None
        if policy.backend == "llama_cpp_local":
            from citeweave.local_model import LocalLlamaProvider

            delegate = provider_factory()
            if (
                type(delegate) is not LocalLlamaProvider
                or delegate.backend.identity != policy.local_model_manifest_sha256
            ):
                raise CoreConflict("local_model_policy_identity")
            self.local_backend = delegate.backend

    def prepare(self):
        if datetime.now(timezone.utc) >= self.policy.authorization_deadline:
            return UnavailableRuntime().prepare()
        return Execution(owner=uuid4(), deadline=self.policy.execution_deadline)

    def execute(self, workspace, run):
        # A duplicated worker entry must not finish/fence the current executor.
        core.start_execution(workspace, run)
        try:
            with observe(workspace, run):
                return self._execute(workspace, run)
        except Exception as exc:
            try:
                from citeweave.db import transaction

                with transaction() as db:
                    blocked = ledger.blocks_retry(db, run.id)
                core.finish(
                    workspace,
                    run.conversation_id,
                    run.turn_id,
                    run.id,
                    run.owner,
                    run.fence,
                    "UNKNOWN" if blocked else "FAILED",
                    error_class=safe_error_code(exc),
                )
            except CoreConflict as conflict:
                # Cancellation/completion/recovery already won the durable race.
                logging.info("conversation_runtime_finish_fenced run=%s", run.id)
                record_fenced(workspace, run, safe_error_code(conflict))
            raise

    def _execute(self, workspace, run):
        policy = self.policy
        clarification_profile = settings().conversation_clarification_profile
        request, previous = core.execution_input(workspace, run)
        if (
            workspace != policy.workspace_id
            or run.conversation_id != policy.conversation_id
            or request != policy.request
        ):
            raise CoreConflict("runtime_request_not_authorized")
        from citeweave.answer_candidates import bind_validation_policy

        bind_validation_policy(workspace, run, policy.answer_validation)
        from citeweave.source_policy import require_external_model_versions, require_local_model_versions

        # The selected scope can enter the source catalogue/Interpreter request.
        # Refuse restricted source bodies before any external phase is reserved.
        with transaction() as db:
            (
                require_local_model_versions
                if self.local_backend is not None
                else require_external_model_versions
            )(db, workspace, request.scope.version_ids)
        ledger.authorize_run(
            workspace,
            run,
            ledger.RunAuthorization(
                id=policy.authorization_id,
                run_id=run.id,
                expires_at=policy.authorization_deadline,
                max_calls=policy.max_calls,
                max_input_tokens=policy.max_input_tokens,
                max_output_tokens=policy.max_output_tokens,
                max_yuan=policy.max_yuan,
            ),
        )
        query = policy.history_query or HistoryQuery(
            scope=request.scope,
            expected_head=request.expected_head,
            group_member_cap=policy.history_group_member_cap,
        )
        if query.group_member_cap > policy.history_group_member_cap:
            raise CoreConflict("runtime_history_group_capacity_conflict")
        if query.scope != request.scope or query.expected_head != request.expected_head:
            raise CoreConflict("runtime_history_query_conflict")
        with operational_stage("history"):
            history = read_history(
                workspace,
                run.conversation_id,
                query,
                permit=RuntimeHistoryRead(
                    run=run, scan_limit=policy.history_scan_limit, statement_ms=policy.history_statement_ms
                ),
                candidate_mode=policy.reviewed_interpretation is None,
                lexical_recall=policy.history_recall != "current-v1",
            )
        context = InterpretationInput(
            conversation_id=run.conversation_id,
            turn_id=run.turn_id,
            request=request,
            previous=previous,
            history=history,
        )
        from citeweave.source_policy import require_external_model_history, require_local_model_history

        with transaction() as db:
            (
                require_local_model_history
                if self.local_backend is not None
                else require_external_model_history
            )(db, workspace, history)
        calls = RuntimeCalls(workspace, run, policy, self.accounting, self.provider_factory)
        draft = policy.reviewed_interpretation
        raw = None
        # Validate history before any model side effect, even without a draft.
        from citeweave.conversation_interpretation import selected_sources

        selected_sources(context)
        with bounded_stage((run.deadline - datetime.now(timezone.utc)).total_seconds()):
            if draft is None:
                candidates = CandidateHistory(query=query, history=history)
                navigation = None
                if settings().interpretation_contract in {
                    "relevance-v8",
                    "relevance-v9",
                    "relevance-v10",
                    "relevance-v11",
                    "relevance-v12",
                    "relevance-mode-v1",
                }:
                    from citeweave.navigation_catalogue import load_navigation_catalogue

                    navigation = load_navigation_catalogue(workspace, request.scope)
                messages = candidate_messages(
                    context,
                    candidates,
                    navigation=navigation,
                    lexical_guidance=policy.history_recall == "lexical-guidance-v2",
                )
                raw, _ = calls.call("interpretation", messages)
                context, draft, wire = resolve_response(
                    raw,
                    context=context,
                    candidates=candidates,
                    run_id=run.id,
                    navigation=navigation,
                    clarification_profile=clarification_profile,
                )
            with operational_stage("interpretation"):
                try:
                    interpret(context, draft=draft)  # Guard provider drafts before documentary retrieval.
                    if raw is not None:
                        draft = apply_independent_after_clarification(context, draft, run_id=run.id, raw=raw)
                        draft = apply_active_choice(context, draft, run_id=run.id, raw=raw)
                        record_context_receipt(
                            run.id,
                            messages=messages,
                            candidates=candidates,
                            context=context,
                            wire=wire,
                            raw=raw,
                            draft=draft,
                        )
                except (CoreConflict, ValueError) as exc:
                    if raw is not None:
                        record_interpretation_failure(raw, run_id=run.id, exc=exc)
                    raise
            core.execution_input(workspace, run)
            result, decision = produce(
                workspace,
                run.id,
                context,
                draft=draft,
                retriever=self.retriever,
                generator=ProductionGenerator(calls),
                max_input_bytes=policy.context_max_bytes,
                clarification_profile=clarification_profile,
            )
        with operational_stage("publication"):
            return core.accept(
                workspace,
                run.conversation_id,
                run.turn_id,
                run.id,
                run.owner,
                run.fence,
                result,
                StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=run.expected_head),
                delta=decision.delta,
                interpretation=(context, draft),
            )


class ProductionGenerator:
    def __init__(self, calls):
        self.calls = calls

    def generate(self, context):
        bounded_validation = (
            getattr(getattr(self.calls, "policy", None), "answer_validation", "legacy")
            == "bounded-source-validation-v1"
        )
        name = settings().telecom_answer_prompt
        presentation = settings().conversation_citation_presentation
        recover_presentation = presentation in {
            "observed-groups-v1",
            "observed-groups-and-ranges-v2",
            "observed-expressions-v3",
            "observed-native-passages-v4",
        }
        if recover_presentation:
            from citeweave.generation_context import context_diagnostics_active

            # This development adapter must retain its representation proof.
            # No dispatch or silently normalized production final without it.
            if not context_diagnostics_active():
                raise CoreConflict("generation_citation_normalization_audit_required")
        prompt = (ROOT / "prompts" / f"{name}.txt").read_text(encoding="utf-8")
        source_identity = bounded_validation and getattr(
            getattr(self.calls, "policy", None), "source_identity_resolution", False
        )
        from citeweave.independent_question import document_question

        messages = generation_messages(context, prompt, source_identity=source_identity)
        identity_lookup = None
        if source_identity:
            from citeweave.source_identity import resolve_identity

            identity_lookup = resolve_identity(
                document_question(context),
                context.evidence.citations,
                {b.version_id: b.source_metadata for b in context.evidence.snapshot.bindings},
            )
            record_context_budget(
                stage="source_identity_resolution_policy",
                declared_before_provider=True,
                applicable=identity_lookup is not None,
                authority="LITERAL_SOURCE_IDENTITY_ONLY",
            )
        if presentation == "observed-native-passages-v4":
            record_context_budget(
                stage="answer_representation_policy",
                profile=presentation,
                declared_before_provider=True,
                authority="VISIBLE_PHYSICAL_CONTEXT_ONLY",
                semantic_support="NOT_ASSESSED",
            )
        value, receipt = self.calls.call("generation", messages)
        raw_draft = value
        try:
            if recover_presentation and identity_lookup is None:
                import json

                from citeweave.citation_normalization import normalize_observed_citations

                original = value
                value, changes = normalize_observed_citations(
                    value,
                    context.evidence.citations,
                    ranges=presentation
                    in {
                        "observed-groups-and-ranges-v2",
                        "observed-expressions-v3",
                        "observed-native-passages-v4",
                    },
                    expressions=presentation in {"observed-expressions-v3", "observed-native-passages-v4"},
                    native_passages=presentation == "observed-native-passages-v4",
                )
                record_context_budget(
                    stage="answer_representation",
                    revision="observed-native-passages-v4"
                    if presentation == "observed-native-passages-v4"
                    else "observed-citation-presentation-v3"
                    if presentation == "observed-expressions-v3"
                    else "observed-citation-presentation-v2"
                    if presentation == "observed-groups-and-ranges-v2"
                    else "observed-citation-presentation-v1",
                    raw_answer=original,
                    raw_answer_sha256=hashlib.sha256(original.encode()).hexdigest(),
                    normalized_answer_sha256=hashlib.sha256(value.encode()).hexdigest(),
                    transformations_json=json.dumps(changes, ensure_ascii=False, sort_keys=True),
                    accepted=True,
                )
            selected = (
                validate_citations(value, context.evidence.citations) if identity_lookup is None else []
            )
        except ValueError as exc:
            if retain := getattr(self.calls, "retain_native_candidate", None):
                retain(context, raw_draft, raw_draft)
            # Completed output rejected locally; not a provider transport error.
            # Existing UNKNOWN/retry fencing remains authoritative and unchanged.
            raise CoreConflict("generation_citation_invalid") from exc
        if retain := getattr(self.calls, "retain_native_candidate", None):
            retain(
                context,
                raw_draft,
                value,
                citation_presentation=presentation
                if recover_presentation and identity_lookup is None
                else None,
            )
        if bounded_validation:
            assessment = self.calls.validate_native_candidate(context, value)
            if not assessment.eligible:
                raise CoreConflict("candidate_validation_blocked")
            value = assessment.text
            selected = validate_citations(value, context.evidence.citations)
        version = name + ":" + hashlib.sha256(prompt.encode()).hexdigest()[:16]
        usage = receipt.usage.model_dump(exclude_none=True) if receipt.usage else None
        if any(
            p.purpose == "generation_review"
            for p in getattr(getattr(self.calls, "policy", None), "phases", ())
        ):
            from citeweave.grounded_answer_review import (
                bind_review,
                review_messages,
                review_revision,
                summed_usage,
                write_review_audit,
            )

            task = document_question(context)
            write_review_audit(
                context.run_id,
                "draft",
                dict(
                    original_question=task,
                    generation_messages=messages,
                    raw_generation_answer=raw_draft,
                    draft=value,
                    actual_pack=context.evidence.pack.model_dump(mode="json"),
                ),
            )
            review_input = review_messages(task, value, messages)
            reviewed, review_receipt = self.calls.call(
                "generation_review",
                review_input,
                audit_request=lambda body, measured: write_review_audit(
                    context.run_id, "request", dict(body=body, accounting=measured)
                ),
            )
            write_review_audit(
                context.run_id,
                "response",
                dict(raw_response=reviewed, receipt=review_receipt.model_dump(mode="json")),
            )
            try:
                if bounded_validation:
                    from citeweave.candidate_validation import advisory_review

                    advisory = advisory_review(reviewed)
                    write_review_audit(
                        context.run_id,
                        "validation",
                        dict(accepted=False, advisory_only=True, native_eligible=True, **advisory),
                    )
                    checked = None
                else:
                    checked = bind_review(
                        reviewed,
                        question=task,
                        draft=value,
                        citations=tuple(context.evidence.citations),
                    )
            except ValueError as exc:
                write_review_audit(context.run_id, "validation", dict(accepted=False, error_code=str(exc)))
                raise CoreConflict(str(exc)) from None
            if checked is not None:
                write_review_audit(
                    context.run_id,
                    "validation",
                    dict(accepted=True, limitations=list(checked.limitations), **checked.proof),
                )
                record_context_budget(
                    stage="generation_review",
                    accepted=True,
                    limitations=list(checked.limitations),
                    **checked.proof,
                )
                value, selected = checked.text, checked.citations
            version += "+" + review_revision()
            usage = summed_usage(receipt.usage, review_receipt.usage)
        if bounded_validation:
            version += "+bounded-source-validation-v1"
        return Answer(
            run_id=context.run_id,
            text=value,
            citations=selected,
            prompt_version=version,
            usage=usage,
        )


def build_runtime(config=None):
    config = config or settings()
    if config.local_research_manifest is not None:
        from citeweave.local_research import LocalResearchRuntime

        return LocalResearchRuntime(config.local_research_manifest)
    if (
        not config.conversation_runtime_policy
        or not config.conversation_tokenizer
        or not config.deepseek_api_key.get_secret_value()
        or not (config.database_url.get_secret_value() or config.db_password.get_secret_value())
        or not (config.model_token.get_secret_value() or len(config.admin_token.get_secret_value()) >= 24)
    ):
        return UnavailableRuntime()
    try:
        policy = RuntimePolicy.model_validate_json(Path(config.conversation_runtime_policy).read_bytes())
        # Validate generic limits with the same durable DTO used by grant issuance.
        ledger.RunAuthorization(
            id=policy.authorization_id,
            run_id=UUID(int=0),
            expires_at=policy.authorization_deadline,
            max_calls=policy.max_calls,
            max_input_tokens=policy.max_input_tokens,
            max_output_tokens=policy.max_output_tokens,
            max_yuan=policy.max_yuan,
        )
        if not datetime.now(timezone.utc) < policy.authorization_deadline <= policy.execution_deadline:
            raise ValueError("runtime_deadline_invalid")
        if len({p.purpose for p in policy.phases}) != len(policy.phases):
            raise ValueError("runtime_phase_duplicate")
        return ProductionRuntime(policy, DeepSeekAccounting(config.conversation_tokenizer))
    except (ValueError, OSError):
        return UnavailableRuntime()
