"""PostgreSQL lifecycle and existing Provider ledger guard every Agent send."""

import hashlib
import json
import time
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select, text

from citeweave.agent_contract import AgentRequest, AgentView
from citeweave.agent_models import AgentRunRow
from citeweave.agent_runtime import LoopOutcome, run_loop
from citeweave.agent_tools import TOOL_REVISION, ReadOnlyTools, tool_schemas, unique_object
from citeweave.catalog import fingerprint
from citeweave.conversations import _scope
from citeweave.costs import RATE_CARD, estimated_cost, maximum_cost
from citeweave.db import transaction
from citeweave.domain import ChunkRow, ProviderEventRow, ProviderPhaseRow
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evidence import Block, resolve_span
from citeweave.provider_accounting import request_hash, serialize_request
from citeweave.schemas import Citation
from citeweave.settings import ROOT, settings


class AgentTransportError(Exception):
    def __init__(self, code, known_not_sent=False):
        self.code, self.known_not_sent = code, known_not_sent
        super().__init__(code)


class DeepSeekFunctions:
    def __init__(self, transport=None):
        self.transport = transport
        self.last_wire_response = None

    def complete(self, body, *, before_send, timeout):
        self.last_wire_response = None
        key = settings().deepseek_api_key.get_secret_value()
        if not key:
            raise AgentTransportError("llm_key_missing", True)
        before_send()
        started = time.monotonic()
        try:
            with httpx.Client(
                transport=self.transport,
                trust_env=False,
                timeout=httpx.Timeout(timeout, connect=min(5, timeout)),
            ) as client:
                with client.stream(
                    "POST",
                    "https://api.deepseek.com/chat/completions",
                    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                    content=serialize_request(body),
                ) as response:
                    if response.status_code != 200:
                        raise AgentTransportError(
                            "llm_http_" + str(response.status_code),
                            response.status_code in {400, 401, 403, 429},
                        )
                    chunks, size = [], 0
                    for chunk in response.iter_bytes():
                        if time.monotonic() - started > timeout:
                            raise AgentTransportError("agent_transport_timeout_unknown")
                        size += len(chunk)
                        if size > 65536:
                            raise AgentTransportError("agent_provider_output_limit")
                        chunks.append(chunk)
                    raw = b"".join(chunks)
                    value = json.loads(raw, object_pairs_hook=unique_object)
                    self.last_wire_response = raw.decode("utf8")
                    return value
        except httpx.ConnectError:
            raise AgentTransportError("llm_connection_failed", True) from None
        except (httpx.HTTPError, ValueError):
            raise AgentTransportError("agent_transport_unknown") from None


class AgentService:
    answer_validation = None

    def __init__(
        self,
        *,
        retriever,
        budget,
        source_identity,
        provider=None,
        max_tasks=6,
        identity_guard=None,
        tools_factory=None,
        context_profile=False,
        final_validation_cohort=None,
        review_authorization=None,
        answer_validation=None,
    ):
        self.retriever, self.budget = retriever, budget
        self.provider = provider or DeepSeekFunctions()
        from citeweave.local_model import LocalLlamaFunctions

        self.local_backend = self.provider.backend if type(self.provider) is LocalLlamaFunctions else None
        self.source_identity, self.max_tasks = source_identity, max_tasks
        self.identity_guard = identity_guard or (lambda: None)
        self.final_validation_cohort = final_validation_cohort
        if answer_validation not in {None, "bounded-source-validation-v1"}:
            raise ValueError("agent_answer_validation_policy_invalid")
        self.answer_validation = answer_validation
        self.review_authorization = None
        if review_authorization is not None:
            from citeweave.grounded_answer_review import AgentReviewAuthorization

            self.review_authorization = AgentReviewAuthorization.model_validate(review_authorization)
            if not callable(getattr(budget, "reserve_agent_review", None)):
                raise ValueError("agent_review_additional_authority_required")
        if final_validation_cohort is not None:
            from citeweave.evaluation.foundation.release_authority import ReleaseQualityBudget

            if not isinstance(budget, ReleaseQualityBudget):
                raise ValueError("final_agent_release_authority_required")
        from citeweave.agent_context import context_revision

        self.prompt_revision = context_revision(context_profile)
        from citeweave.agent_research import output_limit

        self.output_tokens = output_limit(context_profile)
        self.research = self.prompt_revision in ("agent-a12-v1", "agent-a12-v2", "agent-a13-v1")
        self.tools_factory, self.context_profile = tools_factory, context_profile
        self.configuration = dict(
            revision="agent-a0-v1",
            source=source_identity,
            tools=TOOL_REVISION,
            tool_schema_sha256=fingerprint(tool_schemas()),
            prompt_sha256=hashlib.sha256((ROOT / "prompts/agent-a0-v1.txt").read_bytes()).hexdigest(),
            max_decisions=4,
            max_tools=6,
            max_input_tokens=32000,
            max_output_tokens=self.output_tokens,
            input_accounting="utf8_request_bytes_plus_2048_conservative_v1",
            max_yuan="0.45" if self.research else "0.35",
            timeout_seconds=90,
            price_revision=RATE_CARD,
            campaign=fingerprint(budget.grant.model_dump(mode="json")),
        )
        if final_validation_cohort is not None:
            self.configuration["final_validation_cohort"] = final_validation_cohort
        if hasattr(budget, "authorization_sha256"):
            self.configuration["dispatch_authority"] = dict(
                amendment_sha256=budget.authorization_sha256,
                phase=budget.phase,
                expires_at=budget.dispatch_limits.expires_at.isoformat(),
                original_grant_unchanged=True,
            )
        if context_profile:
            from citeweave.agent_context import REVISION, context_schemas

            if tools_factory is None:
                raise ValueError("agent_context_explicit_tools_required")
            self.configuration.update(
                context_profile=REVISION if context_profile is True else "agent-context-a11-v2",
                tool_schema_sha256=fingerprint(context_schemas()),
                prompt_sha256=hashlib.sha256(
                    (ROOT / f"prompts/{self.prompt_revision}.txt").read_bytes()
                ).hexdigest(),
            )
            if self.research:
                from citeweave.agent_research import REVISION as RESEARCH_REVISION
                from citeweave.agent_research import research_schemas

                self.configuration.update(
                    context_profile=RESEARCH_REVISION,
                    tool_schema_sha256=fingerprint(research_schemas()),
                    provider_timeout_seconds=40,
                )
                if self.prompt_revision == "agent-a12-v2":
                    self.configuration.update(
                        context_profile="agent-research-a12-v2", response_format={"type": "json_object"}
                    )
                if self.prompt_revision == "agent-a13-v1":
                    self.configuration.update(
                        context_profile="agent-closure-a13-v1",
                        max_input_tokens=48000 if context_profile == "a13-large-3072" else 32000,
                        response_format="FINAL_PHASE_ONLY_json_object",
                        working_set_headroom=4096,
                    )
                    name = getattr(tools_factory, "prompt_name", None)
                    if name:
                        self.configuration.update(
                            active_prompt_name=name,
                            prompt_sha256=hashlib.sha256(
                                (ROOT / "prompts" / (name + ".txt")).read_bytes()
                            ).hexdigest(),
                        )
                    if revision := getattr(tools_factory, "tool_revision", None):
                        self.configuration.update(
                            tools=revision,
                            tool_schema_sha256=fingerprint(tools_factory.schemas()),
                        )
                    if acquisition := getattr(tools_factory, "acquisition_revision", None):
                        self.configuration["acquisition_policy"] = acquisition
                    if getattr(tools_factory, "finalize_on_replay", False):
                        self.configuration["no_progress_policy"] = "bounded-final-after-read-only-replay-v1"
                    if bootstrap := getattr(tools_factory, "bootstrap_revision", None):
                        self.configuration["initial_source_catalogue"] = bootstrap
                    if getattr(tools_factory, "read_first_working_set", False):
                        self.configuration["working_set_selection"] = "read-first-ordered-groups-v1"
                    if getattr(tools_factory, "observed_superset_fit", False):
                        self.configuration["working_set_fit"] = "observed-superset-wire-fit-v1"
                    if final_projection := getattr(tools_factory, "final_locator_projection_revision", None):
                        self.configuration["final_locator_projection"] = final_projection
                    if pdf_projection := getattr(tools_factory, "final_pdf_read_projection", None):
                        self.configuration["final_pdf_read_projection"] = pdf_projection
                    if source_attribution := getattr(tools_factory, "final_source_attribution", None):
                        self.configuration["final_source_attribution"] = source_attribution

        if self.review_authorization is not None:
            from citeweave.grounded_answer_review import review_revision

            self.configuration["answer_review_authorization"] = self.review_authorization.model_dump(
                mode="json"
            )
            self.configuration["answer_review_revision"] = review_revision()
        if self.answer_validation is not None:
            self.configuration["answer_validation"] = self.answer_validation
        if self.local_backend is not None:
            self.configuration.update(
                backend="llama_cpp_local",
                model=self.local_backend.spec.model,
                local_model_manifest_sha256=self.local_backend.identity,
                price_revision="local-inference-zero-provider-fee-v1",
                max_yuan="0",
                timeout_seconds=getattr(self.local_backend.spec, "run_timeout_seconds", 480),
                provider_timeout_seconds=self.local_backend.spec.phase_timeout_seconds,
                tool_timeout_seconds=getattr(self.local_backend.spec, "tool_timeout_seconds", 8),
                final_output_contract=getattr(self.local_backend.spec, "agent_final_schema", "legacy"),
                read_before_final=getattr(self.local_backend.spec, "agent_read_before_final", False),
            )

    def _row(self, db, workspace, identity, *, active=False, owner=None):
        require_owned_database(db.connection())
        row = db.scalar(
            select(AgentRunRow)
            .where(AgentRunRow.id == identity, AgentRunRow.workspace_id == workspace)
            .with_for_update()
        )
        if row is None:
            raise HTTPException(404, "agent_run_not_found")
        if active:
            if (
                row.status != "RUNNING"
                or row.owner != owner
                or row.deadline <= db.scalar(select(func.clock_timestamp()))
            ):
                raise ValueError("agent_owner_or_deadline_lost")
            if row.configuration != self.configuration:
                raise ValueError("agent_configuration_changed")
            _scope(db, workspace, AgentRequest.model_validate(row.request).scope, current=True)
        return row

    def submit(self, workspace, request, key):
        request = AgentRequest.model_validate(request.model_dump(mode="json"))
        if not key or len(key) > 128:
            raise HTTPException(422, "agent_idempotency_key_required")
        with transaction() as db:
            require_owned_database(db.connection())
            db.execute(text("SELECT pg_advisory_xact_lock(17702206)"))
            _scope(db, workspace, request.scope, current=True)
            if self.review_authorization is not None:
                grant = self.review_authorization
                if (
                    grant.workspace_id != workspace
                    or grant.request_sha256 != fingerprint(request.model_dump(mode="json"))
                    or grant.expires_at <= db.scalar(select(func.clock_timestamp()))
                ):
                    raise ValueError("agent_review_request_authority_conflict")
            old = db.scalar(
                select(AgentRunRow).where(AgentRunRow.workspace_id == workspace, AgentRunRow.key == key)
            )
            if old:
                if old.fingerprint != fingerprint(request.model_dump(mode="json")):
                    raise HTTPException(409, "agent_idempotency_conflict")
                identity, fresh = old.id, False
            else:
                task_count = select(func.count()).select_from(AgentRunRow)
                if self.local_backend is not None:
                    task_count = task_count.where(
                        AgentRunRow.configuration["backend"].astext == "llama_cpp_local",
                        AgentRunRow.configuration["local_model_manifest_sha256"].astext
                        == self.local_backend.identity,
                    )
                count = db.scalar(task_count)
                if count >= self.max_tasks:
                    raise HTTPException(429, "agent_task_limit")
                now = db.scalar(select(func.clock_timestamp()))
                row = AgentRunRow(
                    workspace_id=workspace,
                    key=key,
                    fingerprint=fingerprint(request.model_dump(mode="json")),
                    request=request.model_dump(mode="json"),
                    configuration=self.configuration,
                    owner=uuid4(),
                    deadline=min(
                        now + timedelta(seconds=self.configuration["timeout_seconds"]),
                        getattr(self.budget, "dispatch_limits", self.budget.grant).expires_at,
                    ),
                    max_yuan=Decimal(self.configuration["max_yuan"]),
                    trace=[],
                )
                db.add(row)
                db.flush()
                identity, fresh = row.id, True
        return self.read(workspace, identity), fresh

    def read(self, workspace, identity):
        with transaction() as db:
            row = self._row(db, workspace, identity)
            _scope(db, workspace, AgentRequest.model_validate(row.request).scope)
            phases = list(
                db.scalars(
                    select(ProviderPhaseRow)
                    .where(ProviderPhaseRow.agent_run_id == identity)
                    .order_by(ProviderPhaseRow.created_at)
                )
            )
            result = row.result or {}
            return AgentView(
                id=row.id,
                request=AgentRequest.model_validate(row.request),
                status=row.status,
                stage=row.stage,
                created_at=row.created_at,
                deadline=row.deadline,
                final_answer=result.get("answer"),
                citations=tuple(Citation.model_validate(c) for c in result.get("citations", [])),
                error_code=row.error_code,
                trace=tuple(row.trace),
                provider=tuple(
                    dict(
                        id=str(p.id),
                        phase=p.phase,
                        provider=p.provider,
                        model=p.model,
                        price_revision=p.price_revision,
                        prompt_revision=p.prompt_revision,
                        authorization_id=str(p.authorization_id),
                        input_tokens=p.input_tokens,
                        output_tokens=p.output_tokens,
                        transport_limit=p.transport_limit,
                        state=p.state,
                        request_hash=p.request_hash,
                        result_hash=p.result_hash,
                        usage=p.usage,
                        reserved_yuan=str(p.reserved_yuan),
                        estimated_yuan=str(p.estimated_yuan) if p.estimated_yuan is not None else None,
                        error_code=p.error_code,
                    )
                    for p in phases
                ),
            )

    def terminate(self, workspace, identity):
        uncertain_calls = []
        with transaction() as db:
            row = self._row(db, workspace, identity)
            if row.status == "UNKNOWN":
                uncertain_calls = list(
                    db.scalars(
                        select(ProviderPhaseRow.logical_key).where(
                            ProviderPhaseRow.agent_run_id == identity, ProviderPhaseRow.state == "UNKNOWN"
                        )
                    )
                )
            if row.status == "RUNNING":
                if row.deadline > db.scalar(select(func.clock_timestamp())):
                    raise HTTPException(409, "agent_deadline_not_elapsed")
                phases = list(
                    db.scalars(select(ProviderPhaseRow).where(ProviderPhaseRow.agent_run_id == identity))
                )
                uncertain = any(p.state in {"DISPATCHED", "UNKNOWN"} for p in phases)
                for p in phases:
                    if p.state == "DISPATCHED":
                        p.state, p.outcome, p.error_code = "UNKNOWN", "unknown", "agent_worker_lost"
                    if p.state == "UNKNOWN":
                        uncertain_calls.append(p.logical_key)
                row.status, row.stage, row.error_code = (
                    ("UNKNOWN" if uncertain else "FAILED"),
                    "terminated",
                    "agent_interrupted_no_reissue",
                )
                row.completed_at = db.scalar(select(func.clock_timestamp()))
        # PostgreSQL owns the recovery fact. Bring the recoverable campaign
        # ceiling to that same conservative terminal without issuing any I/O.
        if uncertain_calls:
            states = self.budget.summary()["states"]
            for call_id in uncertain_calls:
                state = states.get(call_id)
                if state == "RESERVED":
                    self.budget.transition(call_id, "DISPATCHED")
                    state = "DISPATCHED"
                if state == "DISPATCHED":
                    self.budget.transition(call_id, "UNKNOWN", error_code="agent_worker_lost")
                elif state != "UNKNOWN":
                    raise ValueError("agent_campaign_recovery_identity")
        return self.read(workspace, identity)

    def execute(self, workspace, identity):
        with transaction() as db:
            row = self._row(db, workspace, identity)
            if row.status != "RUNNING" or row.stage != "admitted":
                return
            owner, request = row.owner, AgentRequest.model_validate(row.request)
            self._row(db, workspace, identity, active=True, owner=owner)
            row.stage = "deciding"

        native_final, last_request = {}, {}

        def record(event):
            if event.get("kind") == "model_request":
                # The adapter may replace the model/remove provider-only fields.
                # Preserve the exact request admitted by the durable phase.
                last_request["body"] = json.loads(serialize_request(event["body"]))
            if event.get("kind") == "model_response":
                native_final.clear()
                native_final["phase_id"] = event["provider_phase_id"]
                choices = event["response"].get("choices")
                if isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict):
                    choice = choices[0]
                    message = choice.get("message")
                    if (
                        choice.get("finish_reason") in {"stop", "length"}
                        and isinstance(message, dict)
                        and message.get("role") == "assistant"
                        and not message.get("tool_calls")
                        and isinstance(message.get("content"), str)
                        and message["content"]
                    ):
                        # Preserve a known truncated response before the loop
                        # rejects it. Diagnostic capture never grants a Final.
                        native_final["raw"] = message["content"]
            if event.get("kind") in {"acquisition_deferred", "acquisition_stop"}:
                native_final.pop("raw", None)
            if event.get("kind") == "model_decision" and not event["raw_message"].get("tool_calls"):
                native_final["raw"] = event["raw_message"].get("content")
            with transaction() as db:
                row = self._row(db, workspace, identity, active=True, owner=owner)
                if len(serialize_request(row.trace + [event])) > 2_000_000:
                    raise ValueError("agent_trace_limit")
                row.trace = row.trace + [event]
                row.stage = event["kind"]

        tool_options = (
            dict(timeout=self.configuration["tool_timeout_seconds"]) if self.local_backend is not None else {}
        )
        tools = (self.tools_factory or ReadOnlyTools)(
            workspace, request.scope, self.retriever, **tool_options
        )
        if self.local_backend is not None:
            # Fit and record the actual wire, including the local decoder schema.
            tools.request_adapter = self.local_backend.agent_request
            tools.final_output_contract = getattr(self.local_backend.spec, "agent_final_schema", "legacy")
            tools.require_read_before_final = self.configuration["read_before_final"]

        def decide(body, step):
            return self.decision(workspace, identity, owner, body, step, record)

        try:
            if bootstrap := getattr(tools, "bootstrap_catalogue", None):
                data = bootstrap(request.goal)
                record(
                    dict(
                        kind="source_catalogue_observed",
                        data=data,
                        data_sha256=fingerprint(data),
                        ownership="APPLICATION_METADATA_NOT_MODEL_TOOL_CALL",
                    )
                )
            outcome = run_loop(
                request,
                tools,
                decide,
                record,
                context_profile=self.context_profile,
            )
            if isinstance(native_final.get("raw"), str):
                from citeweave.answer_candidates import save_native_candidate

                visible = getattr(tools, "visible_labels", None)
                save_native_candidate(
                    workspace,
                    "agent",
                    identity,
                    owner=owner,
                    phase_id=UUID(native_final["phase_id"]),
                    request_body=last_request["body"],
                    raw_output=native_final["raw"],
                    text=outcome.answer if outcome.answer is not None else native_final["raw"],
                    citations=tuple(
                        c for c in tools.citations.values() if visible is None or c.label in visible
                    ),
                )
            if self.answer_validation is not None and outcome.status == "COMPLETED" and outcome.citations:
                from citeweave.answer_candidates import save_candidate_validation
                from citeweave.candidate_validation import assess_candidate

                visible = getattr(tools, "visible_labels", None)
                citations = tuple(
                    c for c in tools.citations.values() if visible is None or c.label in visible
                )
                # The Agent's declared quotation protocol is immutable. Never edit
                # its JSON/quote declarations as an arithmetic repair side effect.
                checked = assess_candidate(request.goal, outcome.answer, citations)
                validation_id = save_candidate_validation(
                    workspace, "agent", identity, owner=owner, assessment=checked
                )
                record(
                    dict(
                        kind="candidate_validation",
                        validation_id=str(validation_id),
                        native_status=outcome.status,
                        native_text=outcome.answer,
                        native_citations=[c.model_dump(mode="json") for c in outcome.citations],
                        visible_citations=[c.model_dump(mode="json") for c in citations],
                        assessment=checked.model_dump(mode="json"),
                    )
                )
                if not checked.eligible:
                    outcome = LoopOutcome("FAILED", error="candidate_validation_blocked")
            if self.review_authorization is not None and outcome.status == "COMPLETED" and outcome.citations:
                outcome = self.review_outcome(
                    workspace,
                    identity,
                    owner,
                    request,
                    tools,
                    outcome,
                    last_request["body"],
                    native_final.get("raw"),
                    record,
                )
            with transaction() as db:
                row = self._row(db, workspace, identity, active=True, owner=owner)
                for c in outcome.citations:
                    atom = db.get(ChunkRow, c.evidence_id)
                    if not atom or atom.version_id != c.document_version_id:
                        raise ValueError("agent_final_source_unavailable")
                    resolve_span(c.span, Block.model_validate(atom.block), c.span.scope)
                row.status, row.stage, row.error_code = outcome.status, "terminal", outcome.error
                row.result = dict(
                    answer=outcome.answer, citations=[c.model_dump(mode="json") for c in outcome.citations]
                )
                row.completed_at = db.scalar(select(func.clock_timestamp()))
        except Exception as exc:
            from citeweave.source_policy import public_source_policy_code

            with transaction() as db:
                row = self._row(db, workspace, identity)
                if row.status == "RUNNING" and row.owner == owner:
                    phases = list(
                        db.scalars(select(ProviderPhaseRow).where(ProviderPhaseRow.agent_run_id == identity))
                    )
                    uncertain = any(p.state in {"DISPATCHED", "UNKNOWN"} for p in phases)
                    row.status = "UNKNOWN" if uncertain else "FAILED"
                    row.stage, row.error_code = (
                        "terminal",
                        "agent_execution_unknown"
                        if uncertain
                        else public_source_policy_code(exc)
                        or (
                            str(exc)
                            if str(exc).startswith(("generation_review_", "agent_review_"))
                            and len(str(exc)) <= 80
                            and all(c.isascii() and (c.isalnum() or c == "_") for c in str(exc))
                            else "agent_execution_failed"
                        ),
                    )
                    row.completed_at = db.scalar(select(func.clock_timestamp()))

    def review_outcome(
        self, workspace, identity, owner, request, tools, outcome, actual_body, native_final_raw, record
    ):
        from citeweave.grounded_answer_review import bind_review, review_messages, review_revision

        visible = getattr(tools, "visible_labels", None)
        citations = tuple(c for c in tools.citations.values() if visible is None or c.label in visible)
        messages = review_messages(request.goal, outcome.answer, actual_body["messages"])
        if (
            not hashlib.sha256(messages[0]["content"].encode())
            .hexdigest()
            .startswith(self.configuration["answer_review_revision"].split(":")[1])
        ):
            raise ValueError("agent_review_prompt_identity_changed")
        grant = self.review_authorization
        body = dict(
            model="deepseek-flash",
            thinking={"type": "disabled"},
            stream=False,
            max_tokens=grant.max_output_tokens,
            messages=messages,
            response_format={"type": "json_object"},
        )
        record(
            dict(
                kind="answer_review_draft",
                draft=outcome.answer,
                draft_citations=[c.model_dump(mode="json") for c in outcome.citations],
                input_citations=[c.model_dump(mode="json") for c in citations],
                native_generation_request_sha256=request_hash(actual_body),
                revision=review_revision(),
                native_status=outcome.status,
                review_authorization=self.review_authorization.model_dump(mode="json"),
                semantic_support="NOT_ASSESSED",
                **({"validation_policy": self.answer_validation} if self.answer_validation else {}),
            )
        )
        response = self.decision(workspace, identity, owner, body, None, record, review=True)
        choices = response.get("choices")
        if (
            not isinstance(choices, list)
            or len(choices) != 1
            or choices[0].get("finish_reason") != "stop"
            or choices[0].get("message", {}).get("role") != "assistant"
            or choices[0]["message"].get("tool_calls")
            or not isinstance(choices[0]["message"].get("content"), str)
        ):
            if self.answer_validation is not None:
                record(
                    dict(
                        kind="answer_review_validation",
                        accepted=False,
                        advisory_only=True,
                        native_eligible=True,
                        visible_answer=outcome.answer,
                        status="PROTOCOL_REJECTED",
                        error_code="generation_review_protocol_invalid",
                        applied=False,
                        authority="NONE",
                    )
                )
                return outcome
            raise ValueError("generation_review_protocol_invalid")
        if self.answer_validation is not None:
            from citeweave.candidate_validation import advisory_review

            advisory = advisory_review(choices[0]["message"]["content"])
            record(
                dict(
                    kind="answer_review_validation",
                    accepted=False,
                    advisory_only=True,
                    native_eligible=True,
                    visible_answer=outcome.answer,
                    **advisory,
                )
            )
            return outcome
        try:
            checked = bind_review(
                choices[0]["message"]["content"],
                question=request.goal,
                draft=outcome.answer,
                citations=citations,
            )
        except ValueError as exc:
            record(
                dict(
                    kind="answer_review_validation",
                    accepted=False,
                    error_code=str(exc),
                    semantic_support="NOT_ASSESSED",
                )
            )
            raise
        # Reapply the native final protocol when its answer changes. Existing
        # quote declarations are not replaced by a semantic-review certificate.
        final_proof = None
        if checked.action == "REVISE" and hasattr(tools, "final_answer"):
            # Quotes copied into revised text must be declared using actual
            # current source locations; no new reads or source characters.
            prior = json.loads(native_final_raw)
            quotes = [q for q in prior.get("quotes", []) if q["text"] in checked.text]
            for finding in checked.proof["findings"]:
                for item in finding["evidence"]:
                    c = next(c for c in citations if c.label == item["label"])
                    pages = sorted({b.page_index for b in c.span.boxes})
                    if (
                        item["quote"] in checked.text
                        and ("[" + c.label + "]") in checked.text
                        and len(pages) == 1
                    ):
                        quote = dict(
                            labels=[c.label],
                            text=item["quote"],
                            complete_sentence=False,
                            page_kind="page_index",
                            pages=pages,
                        )
                        if not any(
                            q["text"] == quote["text"] and q["labels"] == quote["labels"] for q in quotes
                        ):
                            quotes.append(quote)
            answer, final_proof = tools.final_answer(
                json.dumps(dict(answer=checked.text, quotes=quotes), ensure_ascii=False)
            )
            if answer != checked.text:
                raise ValueError("generation_review_final_representation_changed")
        record(
            dict(
                kind="answer_review_validation",
                accepted=True,
                action=checked.action,
                proof=checked.proof,
                native_final_quote_proof=final_proof,
                limitations=list(checked.limitations),
                visible_answer=checked.text,
                semantic_support="NOT_ASSESSED",
            )
        )
        return LoopOutcome("COMPLETED", checked.text, checked.citations)

    def decision(self, workspace, identity, owner, body, step, record, *, review=False):
        self.identity_guard()
        if self.local_backend is not None:
            body = self.local_backend.agent_request(body)
        wire, h = serialize_request(body), request_hash(body)
        inputs = len(wire) + 2048
        if self.local_backend is not None:
            from citeweave.source_policy import require_local_model_versions

            with transaction() as db:
                local_row = self._row(db, workspace, identity, active=True, owner=owner)
                require_local_model_versions(
                    db, workspace, AgentRequest.model_validate(local_row.request).scope.version_ids
                )
            inputs = self.local_backend.measure(body)["input_tokens"]
        grant = self.review_authorization if review else None
        if review and (grant is None or step is not None or "tools" in body or "tool_choice" in body):
            raise ValueError("agent_review_additional_authority_required")
        if not review and (type(step) is not int or not 0 <= step < 4):
            raise ValueError("agent_decision_ordinal")
        output_tokens = grant.max_output_tokens if review else self.output_tokens
        input_limit = grant.max_input_tokens if review else self.configuration["max_input_tokens"]
        if inputs > input_limit or body["max_tokens"] != output_tokens:
            raise ValueError("agent_request_budget")
        phase_role = "agent-review" if review else "agent-decision"
        call_id = (
            ("agent-review:" + str(identity) + ":" + str(grant.id))
            if review
            else "agent-" + str(identity) + "-" + str(step)
        )
        cost = Decimal(0) if self.local_backend is not None else maximum_cost(inputs, output_tokens)
        with transaction() as db:
            row = self._row(db, workspace, identity, active=True, owner=owner)
            from citeweave.source_policy import require_external_model_versions, require_local_model_versions

            selected_scope = AgentRequest.model_validate(row.request).scope
            (
                require_local_model_versions
                if self.local_backend is not None
                else require_external_model_versions
            )(db, workspace, selected_scope.version_ids)
            phases = list(
                db.scalars(select(ProviderPhaseRow).where(ProviderPhaseRow.agent_run_id == identity))
            )
            decisions = [p for p in phases if p.phase == "agent-decision"]
            reviews = [p for p in phases if p.phase == "agent-review"]
            if any(p.state in {"DISPATCHED", "UNKNOWN", "PREPARED"} for p in phases):
                raise ValueError("agent_provider_budget_or_unknown")
            if review:
                if (
                    reviews
                    or not decisions
                    or any(p.state != "COMPLETED" for p in decisions)
                    or grant.workspace_id != workspace
                    or grant.request_sha256 != row.fingerprint
                    or grant.expires_at <= db.scalar(select(func.clock_timestamp()))
                    or cost > grant.max_yuan
                    or sum((p.reserved_yuan for p in phases), Decimal(0)) + cost
                    > row.max_yuan + grant.max_yuan
                    or not callable(getattr(self.budget, "reserve_agent_review", None))
                ):
                    raise ValueError("agent_review_provider_budget_or_authority")
            elif (
                reviews
                or len(decisions) >= 4
                or sum((p.reserved_yuan for p in decisions), Decimal(0)) + cost > row.max_yuan
            ):
                raise ValueError("agent_provider_budget_or_unknown")
            if self.local_backend is not None:
                self.local_backend.admit_phase(db, h)
            phase = ProviderPhaseRow(
                agent_run_id=identity,
                logical_key=call_id,
                phase=phase_role,
                phase_attempt=1,
                owner=owner,
                fence=1,
                provider="llama_cpp_local" if self.local_backend is not None else "deepseek",
                model=self.local_backend.spec.model if self.local_backend is not None else "deepseek-flash",
                price_revision="local-inference-zero-provider-fee-v1"
                if self.local_backend is not None
                else RATE_CARD,
                authorization_id=grant.id if review else uuid4(),
                authorization_deadline=min(row.deadline, grant.expires_at) if review else row.deadline,
                input_tokens=inputs,
                output_tokens=output_tokens,
                prompt_revision=("local:" + self.local_backend.identity + ":" + self.prompt_revision)
                if self.local_backend is not None
                else self.configuration["answer_review_revision"]
                if review
                else self.prompt_revision,
                request_hash=h,
                reserved_at=db.scalar(select(func.clock_timestamp())),
                reserved_yuan=cost,
                transport_limit=1,
            )
            db.add(phase)
            db.flush()
            pid, deadline = phase.id, phase.authorization_deadline
        record(
            dict(
                kind="answer_review_request" if review else "model_request",
                step=step,
                provider_phase_id=str(pid),
                request_sha256=h,
                body=body,
                wire_body=wire.decode("utf8"),
                reserved_input_tokens=inputs,
                reserved_yuan=str(cost),
            )
        )
        reserved = dispatched = False

        def before_send():
            nonlocal reserved, dispatched
            self.identity_guard()
            reservation = dict(
                call_id=call_id,
                task_id=str(identity),
                request_sha256=h,
                input_tokens=inputs,
                output_tokens=output_tokens,
            )
            if review:
                self.budget.reserve_agent_review(
                    **reservation,
                    authorization=grant.model_dump(mode="json"),
                    native_agent_call=True,
                )
            elif self.final_validation_cohort is None:
                if scoped_reserve := getattr(self.budget, "reserve_targeted_agent", None):
                    scoped_reserve(**reservation)
                else:
                    self.budget.reserve(**reservation, pilot=True)
            else:
                self.budget.reserve_final_agent(cohort_id=self.final_validation_cohort, **reservation)
            reserved = True
            with transaction() as db:
                self._row(db, workspace, identity, active=True, owner=owner)
                p = db.get(ProviderPhaseRow, pid)
                if p.state != "PREPARED" or p.authorization_deadline <= db.scalar(
                    select(func.clock_timestamp())
                ):
                    raise ValueError("agent_duplicate_dispatch_or_authorization_expired")
                p.state, p.outcome, p.transport_attempt = "DISPATCHED", "unknown", 1
                p.dispatched_at = db.scalar(select(func.clock_timestamp()))
            self.budget.transition(call_id, "DISPATCHED")
            dispatched = True

        try:
            with transaction() as db:
                now = db.scalar(select(func.clock_timestamp()))
            response = self.provider.complete(
                body,
                before_send=before_send,
                timeout=max(
                    0.1,
                    min(
                        self.local_backend.spec.phase_timeout_seconds
                        if self.local_backend is not None
                        else 40
                        if self.research
                        else 25,
                        (deadline - now).total_seconds(),
                    ),
                ),
            )
            if not dispatched or not isinstance(response, dict):
                raise AgentTransportError("agent_invalid_transport")
            usage = response.get("usage")
            if (
                not isinstance(usage, dict)
                or type(usage.get("prompt_tokens")) is not int
                or type(usage.get("completion_tokens")) is not int
                or not 0 <= usage["prompt_tokens"] <= inputs
                or not 0 <= usage["completion_tokens"] <= output_tokens
            ):
                raise AgentTransportError("provider_usage_exceeded_authorization")
            rh = hashlib.sha256(serialize_request(response)).hexdigest()
            with transaction() as db:
                self._row(db, workspace, identity, active=True, owner=owner)
                p = db.get(ProviderPhaseRow, pid)
                if p.state != "DISPATCHED":
                    raise AgentTransportError("agent_late_result_rejected")
                p.state, p.outcome, p.result, p.result_hash = "COMPLETED", "known", [response], rh
                p.usage, p.request_id, p.estimated_yuan = (
                    usage,
                    response.get("id"),
                    Decimal(0) if self.local_backend is not None else estimated_cost(usage),
                )
            self.budget.transition(call_id, "COMPLETED", response_sha256=rh, usage=usage)
            record(
                dict(
                    kind="answer_review_response" if review else "model_response",
                    step=step,
                    provider_phase_id=str(pid),
                    response=response,
                    wire_response=serialize_request(response).decode("utf8"),
                    response_sha256=rh,
                    raw_provider_wire_response=getattr(self.provider, "last_wire_response", None),
                    raw_provider_wire_sha256=(
                        hashlib.sha256(self.provider.last_wire_response.encode("utf8")).hexdigest()
                        if getattr(self.provider, "last_wire_response", None) is not None
                        else None
                    ),
                )
            )
            return response
        except Exception as exc:
            known = isinstance(exc, AgentTransportError) and exc.known_not_sent
            code = exc.code if isinstance(exc, AgentTransportError) else "agent_transport_unknown"
            state = "REJECTED" if known or not dispatched else "UNKNOWN"
            with transaction() as db:
                p = db.get(ProviderPhaseRow, pid)
                if p.state in {"PREPARED", "DISPATCHED"}:
                    p.state, p.outcome, p.error_code = (
                        state,
                        "known_not_executed" if state == "REJECTED" else "unknown",
                        code,
                    )
                    db.add(
                        ProviderEventRow(
                            phase_id=pid, kind="agent_transport_terminated", detail=dict(error_code=code)
                        )
                    )
            if reserved:
                self.budget.transition(
                    call_id, "KNOWN_NOT_SENT" if known or not dispatched else "UNKNOWN", error_code=code
                )
            raise
