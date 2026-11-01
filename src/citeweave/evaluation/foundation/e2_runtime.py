"""Development execution through the unchanged durable Conversation runtime.

The additional campaign journal bounds physical sends. Requests, stream parts,
retrieval candidates and durable readback are observations, never substitutes for
product validation or human semantic labels. There is no retry/recovery dispatch.
"""

import hashlib
import json
import os
import re
import threading
import time
from contextlib import aclosing, contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4, uuid5

from pydantic import Field
from sqlalchemy import select, text

from citeweave import conversations as core
from citeweave.conversation_contract import Admission, DurableDTO, Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_runtime import PhasePlan, ProductionRuntime, RuntimePolicy
from citeweave.costs import maximum_cost
from citeweave.db import engine, transaction
from citeweave.domain import ProviderEventRow, ProviderPhaseRow
from citeweave.evaluation.foundation.binding_catalog import OwnedBindingCatalog, task_bindings
from citeweave.evaluation.foundation.component_observation import observe_components
from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
from citeweave.evaluation.foundation.live_observation import RecordingBranches, RecordingGateway
from citeweave.evaluation.foundation.performance_observation import observe as observe_performance
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, verify_pg_binding
from citeweave.generation_context import observe_context_budget
from citeweave.llm import DeepSeekProvider, ProviderError
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import request_hash, serialize_request
from citeweave.settings import ROOT, settings

_retrieval_lock = threading.Lock()


class ExecutionLimits(DurableDTO):
    """Explicit experiment inputs; these do not change product policy."""

    input_tokens_per_phase: int = Field(gt=0, le=300_000, strict=True)
    interpretation_output_tokens: int = Field(gt=0, le=16_000, strict=True)
    generation_output_tokens: int = Field(gt=0, le=16_000, strict=True)
    execution_seconds: int = Field(gt=0, le=600, strict=True)
    history_scan_limit: int = Field(gt=0, le=2147483646, strict=True)
    history_statement_ms: int = Field(gt=0, le=2147483647, strict=True)
    context_max_bytes: int = Field(gt=0, strict=True)


class ReceiptStore:
    """Exclusive, fsynced raw receipts under the ignored E2 directory only."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        if not self.root.is_relative_to((ROOT / ".runtime/evaluation/e2").resolve()):
            raise ValueError("e2_ignored_output_required")
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, name):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,180}", name):
            raise ValueError("e2_receipt_name_invalid")
        path = self.root / name
        if path.is_symlink() or path.resolve().parent != self.root:
            raise ValueError("e2_receipt_path_invalid")
        return path

    def preflight_task(self, task_id):
        """Prove portable receipt paths are writable before durable admission."""
        names = [f"{kind}-{task_id}.json" for kind in ("admission", "execution", "candidates")]
        names.extend(
            f"{kind}-{'0' * 32}.{extension}"
            for kind, extension in (
                ("request", "json"),
                ("request-identity", "json"),
                ("dispatch", "json"),
                ("provider-result", "json"),
                ("response-wire", "json"),
                ("response-wire", "bin"),
            )
        )
        paths = [self._path(name) for name in names]
        # Conservative cross-platform bound: no Windows extended-path opt-in is
        # assumed by the reader, recovery tools, or portable archive consumer.
        if any(len(str(path).encode("utf-16-le")) // 2 > 240 for path in paths):
            raise ValueError("e2_receipt_portable_path_limit")
        probe_name = "receipt-preflight-" + uuid4().hex
        probe_name += "x" * max(0, max(map(len, names)) - len(probe_name) - 4) + ".tmp"
        probe = self._path(probe_name)
        created = False
        try:
            with probe.open("xb") as stream:
                created = True
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            if created:
                probe.unlink()

    def bytes(self, name, payload):
        path = self._path(name)
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return path

    def write(self, name, value):
        return self.bytes(name + ".json", canonical(value))


def require_isolated_database(db, expected_name=None):
    """The harness never writes the application database, even with valid keys."""
    name = db.scalar(text("SELECT current_database()"))
    prefix = "cw_conversation_test_"
    suffix = name[len(prefix) :] if name.startswith(prefix) else ""
    try:
        valid = UUID(suffix).hex == suffix
    except ValueError:
        valid = False
    if not valid or expected_name is not None and name != expected_name:
        raise ValueError("e2_owned_uuid_database_required")
    return name


def transport_outcome(exc, dispatched, observed):
    """Only explicit non-execution/rejection proofs release the unresolved gate."""
    if not dispatched:
        return "KNOWN_NOT_SENT"
    code = exc.code if isinstance(exc, ProviderError) else None
    if not observed and code == "llm_connection_failed":
        return "KNOWN_NOT_SENT"
    if not observed and code and re.fullmatch(r"llm_http_4\d\d", code):
        return "FAILED"
    return "UNKNOWN"


def execution_error_code(exc):
    if isinstance(exc, BudgetBlocked) and re.fullmatch(r"campaign_[a-z_]{1,70}", str(exc)):
        return str(exc)
    return safe_error_code(exc)


class ObservingProvider:
    """Delegate unchanged stream parts and retain the exact request identity."""

    def __init__(self, delegate, *, budget, store, accounting, task_id, call_id, purpose, pilot, guard):
        self.delegate, self.budget, self.store = delegate, budget, store
        self.accounting, self.task_id, self.call_id = accounting, task_id, call_id
        self.purpose, self.pilot, self.guard = purpose, pilot, guard
        self.max_attempts = 1
        self.observation = None

    async def stream_request(self, body, *, before_send=None):
        if before_send is None or self.max_attempts != 1:
            raise ValueError("e2_durable_one_attempt_required")
        self.delegate.max_attempts = 1
        measured = self.accounting.measure(body)
        wire = serialize_request(body)
        identity = request_hash(body)
        if measured.get("request_hash") != identity:
            raise ValueError("e2_accounting_identity_conflict")
        self.store.bytes(f"request-{self.call_id}.json", wire)
        self.store.write(
            f"request-identity-{self.call_id}",
            dict(task_id=self.task_id, purpose=self.purpose, sha256=identity, accounting=measured),
        )
        reserved = dispatched = False
        parts, output = [], ""
        started = time.perf_counter()

        def guarded_send():
            nonlocal reserved, dispatched
            self.guard()
            reserve = self.budget.reserve
            if self.purpose == "generation_review":
                reserve = getattr(self.budget, "reserve_generation_review", None)
                if not callable(reserve):
                    raise BudgetBlocked("generation_review_additional_authority_required")
            reserve(
                call_id=self.call_id,
                task_id=self.task_id,
                request_sha256=identity,
                input_tokens=measured["input_tokens"],
                output_tokens=body["max_tokens"],
                pilot=self.pilot,
            )
            reserved = True
            # Existing PostgreSQL dispatch commits before any HTTP side effect.
            before_send()
            self.budget.transition(self.call_id, "DISPATCHED")
            dispatched = True
            self.store.write(f"dispatch-{self.call_id}", dict(request_sha256=identity, dispatched=True))

        status, code = "KNOWN_NOT_SENT", None
        try:
            async with aclosing(self.delegate.stream_request(body, before_send=guarded_send)) as stream:
                async for part in stream:
                    parts.append(dict(part))
                    output += part.get("text", "")
                    yield part
            status = "COMPLETED"
            final_usage = next((p["usage"] for p in reversed(parts) if p.get("usage") is not None), {})
            if (
                final_usage.get("prompt_tokens", 0) > measured["input_tokens"]
                or final_usage.get("completion_tokens", 0) > body["max_tokens"]
            ):
                # Product performs the same durable overage guard. Keep campaign
                # admission closed while the unexpectedly larger risk is audited.
                status, code = "UNKNOWN", "provider_usage_exceeded_authorization"
        except BaseException as exc:
            status = transport_outcome(exc, dispatched, bool(parts))
            code = exc.code if isinstance(exc, ProviderError) else execution_error_code(exc)
            raise
        finally:
            usage = next((p["usage"] for p in reversed(parts) if p.get("usage") is not None), None)
            models = list(dict.fromkeys(p["model"] for p in parts if p.get("model")))
            provider_ids = list(dict.fromkeys(p["provider_id"] for p in parts if p.get("provider_id")))
            response_sha256 = hashlib.sha256(output.encode("utf8")).hexdigest()
            self.observation = dict(
                call_id=self.call_id,
                task_id=self.task_id,
                purpose=self.purpose,
                requested_model=body["model"],
                observed_models=models,
                model_observation="OBSERVED" if models else "MISSING",
                provider_ids=provider_ids,
                request_sha256=identity,
                response_sha256=response_sha256,
                status=status,
                dispatch_committed=dispatched,
                usage=usage,
                error_code=code,
                text=output,
                stream_parts=parts,
                elapsed_ms=(time.perf_counter() - started) * 1000,
            )
            attempts = getattr(self.delegate, "attempts", ())
            if attempts:
                self.observation["transport_diagnostics"] = {
                    key: attempts[-1][key]
                    for key in (
                        "http_timeouts_seconds",
                        "response_headers_received",
                        "response_headers_ms",
                        "first_content_ms",
                        "timeout_phase",
                        "connection_events",
                    )
                    if key in attempts[-1]
                }
            # If admission itself failed, no campaign row may be transitioned.
            # A failed terminal write leaves the persisted reservation unresolved.
            self.store.write(f"provider-result-{self.call_id}", self.observation)
            if reserved:
                self.budget.transition(
                    self.call_id,
                    status,
                    response_sha256=response_sha256,
                    usage=usage,
                    error_code=code,
                )


@contextmanager
def observe_retrieval(sink, *, performance=False):
    """Capture genuine retriever instances without implementing another path.

    The factory symbol is patched only during synchronous single-run execution;
    the returned object and all method outputs are the existing product classes.
    Concurrent harness execution is deliberately rejected.
    """
    from unittest.mock import patch

    from citeweave import conversation_evidence_pg as adapter

    if not _retrieval_lock.acquire(blocking=False):
        raise ValueError("e2_concurrent_runtime_observation_forbidden")
    original = adapter.StructuralRetriever
    original_navigation = adapter.NavigationRetriever

    def factory(*args, constructor=original, **kwargs):
        retriever = constructor(*args, **kwargs)
        retrieve = retriever.retrieve

        def delegated(*a, **kw):
            started = time.perf_counter()
            completed = False
            observer = None
            exception = None
            try:
                with observe_performance(engine()) if performance else nullcontext() as observer:
                    result = retrieve(*a, **kw)
                    completed = True
                    return result
            except Exception as exc:
                reason = str(exc)
                exception = dict(
                    error_class=type(exc).__name__,
                    bounded_reason=reason
                    if reason
                    in {
                        "stage_deadline_exhausted",
                        "qdrant_stage_timeout",
                        "branch_cancelled",
                        "reranker_stage_timeout",
                    }
                    else "NOT_AVAILABLE_CLASS_ONLY",
                )
                raise
            finally:
                observation = dict(
                    retriever=retriever,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    completed=completed,
                )
                if performance:
                    observation["performance"] = dict(
                        stages=observer.stages if observer else [],
                        calls=observer.calls if observer else [],
                        exception=exception,
                    )
                sink.append(observation)

        retriever.retrieve = delegated
        return retriever

    try:

        def navigation_factory(*args, **kwargs):
            return factory(*args, constructor=original_navigation, **kwargs)

        with (
            patch.object(adapter, "StructuralRetriever", factory),
            patch.object(adapter, "NavigationRetriever", navigation_factory),
        ):
            yield
    finally:
        _retrieval_lock.release()


def provider_readback(run_id, expected_database):
    """Export only this owned Run's immutable accounting and event facts."""
    with transaction() as db:
        require_isolated_database(db, expected_database)
        phases = list(
            db.scalars(
                select(ProviderPhaseRow)
                .where(ProviderPhaseRow.conversation_run_id == run_id)
                .order_by(ProviderPhaseRow.phase, ProviderPhaseRow.id)
            )
        )
        fields = (
            "id",
            "phase",
            "state",
            "provider",
            "model",
            "price_revision",
            "request_hash",
            "prompt_revision",
            "input_tokens",
            "output_tokens",
            "reserved_yuan",
            "dispatched_at",
            "request_id",
            "usage",
            "estimated_yuan",
            "result_hash",
            "error_code",
            "outcome",
            "transport_limit",
            "transport_attempt",
            "retry_classification",
        )
        rows = [{k: getattr(row, k) for k in fields} for row in phases]
        events = list(
            db.scalars(
                select(ProviderEventRow)
                .where(ProviderEventRow.phase_id.in_([p.id for p in phases]))
                .order_by(ProviderEventRow.created_at, ProviderEventRow.id)
            )
        )
        return json.loads(
            json.dumps(
                dict(
                    phases=rows,
                    events=[
                        dict(
                            id=e.id,
                            phase_id=e.phase_id,
                            kind=e.kind,
                            detail=e.detail,
                            created_at=e.created_at,
                        )
                        for e in events
                    ],
                ),
                default=str,
            )
        )


def execute_task(
    task,
    metadata,
    bindings,
    *,
    conversation_id,
    expected_head,
    store,
    budget,
    accounting,
    limits,
    campaign_id,
    dataset_sha256,
    configuration,
    pilot,
    guard,
    provider_factory=DeepSeekProvider,
    model_factory=RecordingGateway,
    reviewed_interpretation=None,
    capture_retrieval_performance=False,
    answer_validation="legacy",
):
    """Run one frozen task exactly once; semantic failure remains in the result."""
    if (store.root / f"admission-{task.id}.json").exists():
        raise ValueError("e2_existing_admission_readback_only")
    store.preflight_task(task.id)
    selected = task_bindings(bindings, task.source_ids)
    if {b.source.id for b in selected} != set(task.source_ids) or not selected:
        raise ValueError("e2_task_source_binding_missing")
    workspace, kb = UUID(selected[0].workspace_id), UUID(selected[0].kb_id)
    resolver = EvidenceResolver(selected, workspace_id=workspace, kb_id=kb)
    limits = ExecutionLimits.model_validate(limits)
    with transaction() as db:
        require_isolated_database(db, getattr(budget, "active_owned_database", budget.grant.owned_database))
        from citeweave.blobs import LocalBlobStore

        for binding in selected:
            verify_pg_binding(db, LocalBlobStore(settings().blob_root), binding)
    request = Admission(
        question=task.question,
        scope=Scope(kb_id=kb, version_ids=tuple(UUID(b.document_version_id) for b in selected)),
        expected_head=expected_head,
    )
    now = datetime.now(timezone.utc)
    deadline = min(
        now + timedelta(seconds=limits.execution_seconds),
        getattr(budget, "dispatch_limits", budget.grant).expires_at,
    )
    inputs = limits.input_tokens_per_phase * 2
    outputs = limits.interpretation_output_tokens + limits.generation_output_tokens
    review_plan = None
    if authorize_review := getattr(budget, "generation_review_plan", None):
        review_plan = authorize_review(task.id)
        if review_plan is not None:
            review_plan = PhasePlan.model_validate(review_plan)
            if review_plan.purpose != "generation_review" or not callable(
                getattr(budget, "reserve_generation_review", None)
            ):
                raise BudgetBlocked("generation_review_additional_authority_required")
            inputs += review_plan.input_tokens
            outputs += review_plan.output_tokens
    policy = RuntimePolicy(
        workspace_id=workspace,
        conversation_id=conversation_id,
        request=request,
        execution_deadline=deadline,
        authorization_id=uuid4(),
        authorization_deadline=deadline,
        max_calls=3 if review_plan is not None else 2,
        max_input_tokens=inputs,
        max_output_tokens=outputs,
        max_yuan=maximum_cost(inputs, outputs),
        phases=(
            PhasePlan(
                purpose="interpretation",
                input_tokens=limits.input_tokens_per_phase,
                output_tokens=limits.interpretation_output_tokens,
                max_attempts=1,
            ),
            PhasePlan(
                purpose="generation",
                input_tokens=limits.input_tokens_per_phase,
                output_tokens=limits.generation_output_tokens,
                max_attempts=1,
            ),
        )
        + ((review_plan,) if review_plan is not None else ()),
        history_scan_limit=limits.history_scan_limit,
        history_statement_ms=limits.history_statement_ms,
        context_max_bytes=limits.context_max_bytes,
        reviewed_interpretation=reviewed_interpretation,
        answer_validation=answer_validation,
    )
    model, branches, providers, retrieval = model_factory(), RecordingBranches(), [], []
    run = None

    def observed_provider():
        phases = ("generation",) if reviewed_interpretation is not None else ("interpretation", "generation")
        if review_plan is not None:
            phases += ("generation_review",)
        purpose = phases[len(providers)]
        provider = ObservingProvider(
            provider_factory(),
            budget=budget,
            store=store,
            accounting=accounting,
            task_id=task.id,
            call_id=uuid5(run.id, purpose).hex,
            purpose=purpose,
            pilot=pilot,
            guard=guard,
        )
        providers.append(provider)
        return provider

    runtime = ProductionRuntime(policy, accounting, model=model, provider_factory=observed_provider)
    runtime.retriever = StructuralEvidenceRetriever(model=model, branch_query=branches)
    guard()
    # Stable key supports readback after a lost acknowledgment; it never retries a Run.
    key = "e2-" + digest(dict(campaign=campaign_id, task=task.id))[:48]
    run = core.admit(workspace, conversation_id, key, request, runtime.prepare())
    if run.status != "ADMITTED":
        raise ValueError("e2_existing_run_never_redispatched")
    store.write(
        f"admission-{task.id}",
        dict(
            run=run.model_dump(mode="json"),
            policy=policy.model_dump(mode="json"),
            task_sha256=digest(task),
            **execution_identity(campaign_id, budget, dataset_sha256, configuration, bindings),
            metadata=metadata,
        ),
    )
    started, error = time.perf_counter(), None
    context_budget = []
    try:
        with (
            observe_retrieval(retrieval, performance=capture_retrieval_performance),
            observe_context_budget(context_budget),
        ):
            runtime.execute(workspace, run)
    except Exception as exc:
        error = execution_error_code(exc)
    runtime_elapsed_ms = (time.perf_counter() - started) * 1000
    read = core.read_run_id(workspace, conversation_id, run.id)
    observed = [p.observation for p in providers if p.observation is not None]
    generations = [
        p
        for p in observed
        if p["purpose"] == "generation" and p["dispatch_committed"] and p["status"] != "KNOWN_NOT_SENT"
    ]
    traces, observation_errors = [], []
    for observation in retrieval:
        retriever = observation["retriever"]
        try:
            store.write(f"candidates-{task.id}", [c.model_dump(mode="json") for c in retriever.candidates])
            if retriever.pack is None:
                observation_errors.append(dict(stage="components", reason="retrieval_pack_unavailable"))
                continue
            messages = None
            if generations:
                generation_wire = store.root / f"request-{generations[0]['call_id']}.json"
                messages = json.loads(generation_wire.read_bytes())["messages"]
            from citeweave.evaluation.foundation.navigation_observation import observe_navigation
            from citeweave.navigation_retrieval import NavigationRetriever

            observer_call = (
                observe_navigation if isinstance(retriever, NavigationRetriever) else observe_components
            )
            observer_args = (
                (retriever, resolver)
                if isinstance(retriever, NavigationRetriever)
                else (retriever.snapshot, retriever.candidates, retriever.pack, resolver)
            )
            component = observer_call(
                *observer_args,
                configuration=configuration,
                trace_ref=task.id,
                generation_messages=messages,
                successful_retrieval=observation["completed"],
            ).model_copy(update={"retrieval_elapsed_ms": observation["elapsed_ms"]})
            traces.append(component.model_dump(mode="json"))
        except Exception as exc:
            # Preserve already-committed product truth. A broken observation is
            # explicitly missing and must fail the campaign trace-quality gate.
            observation_errors.append(
                dict(stage="components", reason="observation_failed", error_class=type(exc).__name__)
            )
    record = dict(
        revision="e2-production-runtime-execution-v1",
        task_id=task.id,
        family_id=task.family_id,
        task_sha256=digest(task),
        **execution_identity(campaign_id, budget, dataset_sha256, configuration, bindings),
        metadata=metadata,
        conversation_id=str(conversation_id),
        run_id=str(run.id),
        expected_head=str(expected_head) if expected_head else None,
        status=read.run.status.value,
        accepted=read.accepted is not None,
        acceptance_id=str(read.accepted.id) if read.accepted else None,
        error_code=error,
        elapsed_ms=(time.perf_counter() - started) * 1000,
        product_runtime_elapsed_ms=runtime_elapsed_ms,
        readback=read.model_dump(mode="json"),
        provider=observed,
        provider_durable=provider_readback(
            run.id, getattr(budget, "active_owned_database", budget.grant.owned_database)
        ),
        component_traces=traces,
        observation_errors=observation_errors,
        local_model_calls=model.observations,
        branches=branches.observations,
        semantic_scoring="PROVISIONAL_PENDING_HUMAN_REVIEW",
        context_budget=context_budget,
    )
    if capture_retrieval_performance:
        record["retrieval_performance"] = [o["performance"] for o in retrieval]
    navigation_traces = [
        dict(
            selection=o["retriever"].selection.model_dump(mode="json"),
            actual_routes=o["retriever"].route_observations,
            selection_order=o["retriever"].selection_order,
            candidates=[c.model_dump(mode="json") for c in o["retriever"].candidates],
            completed=o["completed"],
        )
        for o in retrieval
        if hasattr(o["retriever"], "route_observations")
    ]
    if navigation_traces:
        record["navigation_traces"] = navigation_traces
    store.write(f"execution-{task.id}", record)
    return record


def execution_identity(campaign_id, budget, dataset_sha256, configuration, bindings):
    return dict(
        campaign_id=campaign_id,
        manifest_sha256=budget.grant.manifest_sha256,
        dataset_sha256=dataset_sha256,
        configuration_sha256=configuration.sha256,
        bindings_sha256=bindings.identity_sha256
        if isinstance(bindings, OwnedBindingCatalog)
        else digest([b.model_dump(mode="json") for b in bindings]),
        owned_database=getattr(budget, "active_owned_database", budget.grant.owned_database),
    )


def validate_existing_execution(
    record, expected, task, workspace, store, bindings, budget, previous_record=None
):
    """Receipts are identity claims; PostgreSQL alone proves publication."""
    if (
        any(record.get(k) != v for k, v in expected.items())
        or record.get("task_sha256") != digest(task)
        or record.get("task_id") != task.id
        or record.get("family_id") != task.family_id
    ):
        raise ValueError("e2_existing_execution_identity_drift")
    if record["status"] == "NOT_RUN":
        if record["accepted"] is not False or record.get("run_id") or record.get("acceptance_id"):
            raise ValueError("e2_not_run_publication_conflict")
        return
    with transaction() as db:
        require_isolated_database(db, expected["owned_database"])
    read = core.read_run_id(workspace, UUID(record["conversation_id"]), UUID(record["run_id"]))
    selected = task_bindings(bindings, task.source_ids)
    expected_scope = Scope(
        kb_id=UUID(selected[0].kb_id), version_ids=tuple(UUID(b.document_version_id) for b in selected)
    )
    expected_head = (
        UUID(previous_record["acceptance_id"]) if previous_record and previous_record["accepted"] else None
    )
    if (
        read.run.status.value != record["status"]
        or (read.accepted is not None) != record["accepted"]
        or (str(read.accepted.id) if read.accepted else None) != record["acceptance_id"]
        or digest(read.run) != digest(record["readback"]["run"])
        or digest(read.turn) != digest(record["readback"]["turn"])
        or digest(read.accepted) != digest(record["readback"]["accepted"])
        or read.turn.request.question != task.question
        or read.turn.request.scope != expected_scope
        or read.run.expected_head != expected_head
        or record.get("expected_head") != (str(expected_head) if expected_head else None)
        or previous_record
        and record["conversation_id"] != previous_record["conversation_id"]
    ):
        raise ValueError("e2_existing_execution_durable_conflict")
    durable = provider_readback(read.run.id, expected["owned_database"])
    if digest(durable) != digest(record["provider_durable"]):
        raise ValueError("e2_existing_provider_durable_conflict")
    phases = {p["phase"]: p for p in durable["phases"]}
    reservations = {r["call_id"]: r for r in budget.evidence() if r["kind"] == "RESERVED"}
    for provider in record["provider"]:
        wire = (store.root / f"request-{provider['call_id']}.json").read_bytes()
        body = json.loads(wire)
        response = json.loads((store.root / f"provider-result-{provider['call_id']}.json").read_bytes())
        phase = phases.get(provider["purpose"])
        reservation = reservations.get(provider["call_id"])
        if (
            hashlib.sha256(wire).hexdigest() != provider["request_sha256"]
            or digest(response) != digest(provider)
            or provider["call_id"] != uuid5(read.run.id, provider["purpose"]).hex
            or phase is None
            or phase["request_hash"] != provider["request_sha256"]
            or phase["result_hash"] is not None
            and phase["result_hash"] != provider["response_sha256"]
            or reservation is None
            or reservation["request_sha256"] != phase["request_hash"]
            or reservation["input_tokens"] != phase["input_tokens"]
            or reservation["output_tokens"] != phase["output_tokens"]
            or reservation["task_id"] != task.id
            or body["model"] != phase["model"]
            or body["max_tokens"] != phase["output_tokens"]
            or hashlib.sha256(provider["text"].encode("utf8")).hexdigest() != provider["response_sha256"]
            or "".join(p.get("text", "") for p in provider["stream_parts"]) != provider["text"]
        ):
            raise ValueError("e2_existing_provider_receipt_drift")


def validate_task_modes(tasks, metadata, planned):
    positions = {identity: n for n, identity in enumerate(planned)}
    for identity in planned:
        task, meta = tasks[identity], metadata[identity]
        mode, previous = meta.get("mode"), meta.get("previous_task_id")
        if mode not in {"single_turn", "closed_loop"}:
            raise ValueError("e2_unsupported_execution_mode")
        if mode == "single_turn" and (previous or task.history_turns):
            raise ValueError("e2_single_turn_history_conflict")
        if task.history_turns and not previous:
            raise ValueError("e2_closed_loop_history_missing")
        if previous and (
            previous not in tasks
            or tasks[previous].family_id != task.family_id
            or mode != "closed_loop"
            or previous not in positions
            or positions[previous] >= positions[identity]
            or task.history_turns != tasks[previous].history_turns + 1
        ):
            raise ValueError("e2_closed_loop_lineage_conflict")


def execute_dataset(
    dataset,
    metadata,
    bindings,
    *,
    planned_task_ids,
    pilot_task_ids,
    output,
    budget,
    accounting,
    limits,
    campaign_id,
    configuration,
    guard,
    provider_factory=DeepSeekProvider,
    model_factory=RecordingGateway,
    summary_name="summary",
):
    """Preserve planned failures and blocked closed-loop turns without replay."""
    tasks = {task.id: task for task in dataset.tasks}
    if len(set(planned_task_ids)) != len(planned_task_ids) or not set(planned_task_ids) <= set(tasks):
        raise ValueError("e2_plan_task_identity_invalid")
    if not set(pilot_task_ids) <= set(planned_task_ids) or len(pilot_task_ids) > 24:
        raise ValueError("e2_pilot_task_limit")
    if any(tasks[t].split != "Development" for t in planned_task_ids):
        raise ValueError("e2_development_only")
    validate_task_modes(tasks, metadata, planned_task_ids)
    store, records, prior = ReceiptStore(output), [], {}
    with transaction() as db:
        require_isolated_database(db, budget.grant.owned_database)
    workspace = UUID(bindings[0].workspace_id)
    identity = execution_identity(campaign_id, budget, digest(dataset), configuration, bindings)
    for task_id in planned_task_ids:
        task, meta = tasks[task_id], metadata[task_id]
        previous = meta.get("previous_task_id")
        existing = store.root / f"execution-{task.id}.json"
        try:
            budget.require_dispatchable()
            unresolved = False
        except BudgetBlocked:
            unresolved = True
        unresolved = unresolved or (
            not budget.independent_unknown_enabled
            and any(
                r["status"] == "UNKNOWN"
                or any(p["state"] == "UNKNOWN" for p in r.get("provider_durable", {}).get("phases", ()))
                for r in prior.values()
            )
        )
        if existing.exists():
            record = json.loads(existing.read_bytes())
            validate_existing_execution(
                record, identity, task, workspace, store, bindings, budget, prior.get(previous)
            )
        elif unresolved:
            record = dict(
                task_id=task.id,
                family_id=task.family_id,
                status="NOT_RUN",
                accepted=False,
                reason="campaign_previous_provider_outcome_unresolved",
                task_sha256=digest(task),
                **identity,
            )
            store.write(f"execution-{task.id}", record)
        elif previous and (previous not in prior or not prior[previous]["accepted"]):
            record = dict(
                task_id=task.id,
                family_id=task.family_id,
                status="NOT_RUN",
                accepted=False,
                reason="closed_loop_prefix_not_accepted",
                previous_task_id=previous,
                task_sha256=digest(task),
                **identity,
            )
            store.write(f"execution-{task.id}", record)
        else:
            guard()
            if previous:
                conversation = UUID(prior[previous]["conversation_id"])
                head = UUID(prior[previous]["acceptance_id"])
            else:
                conversation = core.create(
                    workspace,
                    "e2-" + digest(dict(campaign=campaign_id, family=task.family_id, task=task.id))[:48],
                ).id
                head = None
            try:
                record = execute_task(
                    task,
                    meta,
                    bindings,
                    conversation_id=conversation,
                    expected_head=head,
                    store=store,
                    budget=budget,
                    accounting=accounting,
                    limits=limits,
                    campaign_id=campaign_id,
                    dataset_sha256=digest(dataset),
                    configuration=configuration,
                    pilot=task.id in pilot_task_ids,
                    guard=guard,
                    provider_factory=provider_factory,
                    model_factory=model_factory,
                )
            except BudgetBlocked:
                record = dict(
                    task_id=task.id,
                    family_id=task.family_id,
                    status="NOT_RUN",
                    accepted=False,
                    reason="campaign_budget_blocked",
                    task_sha256=digest(task),
                    **identity,
                )
                store.write(f"execution-{task.id}", record)
        records.append(record)
        prior[task.id] = record
    summary = dict(
        revision="e2-production-runtime-summary-v1",
        campaign_id=campaign_id,
        planned=list(planned_task_ids),
        planned_families=len({tasks[t].family_id for t in planned_task_ids}),
        attempted=sum(r["status"] != "NOT_RUN" for r in records),
        accepted=sum(r["accepted"] for r in records),
        failed=sum(r["status"] == "FAILED" for r in records),
        unknown=sum(r["status"] == "UNKNOWN" for r in records),
        not_run=sum(r["status"] == "NOT_RUN" for r in records),
        results=[
            {
                k: v
                for k, v in r.items()
                if k
                not in {
                    "readback",
                    "provider",
                    "provider_durable",
                    "component_traces",
                    "local_model_calls",
                    "branches",
                }
            }
            for r in records
        ],
        budget=budget.summary(),
    )
    store.write(summary_name, summary)
    return summary
