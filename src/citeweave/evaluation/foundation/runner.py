"""Bounded adapter over authenticated product routes, never another runtime.

The caller supplies an explicitly controlled local product client. This adapter
does not load an environment policy, authorize providers, resume execution, or
retry a Turn submission. Lost POST receipts are unavailable until a known Run
identity can be read explicitly. A 200 response alone cannot establish success.
"""

import time
from typing import Literal, Protocol
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from citeweave.conversation_public import AcceptedResult, ConversationTrace, PublicRun, TurnSubmit
from citeweave.evaluation.foundation.contracts import ExecutionReceipt, Experiment, PlannedExecution, Task
from citeweave.evaluation.foundation.contracts import digest as artifact_digest
from citeweave.evidence import digest


class ProductClient(Protocol):
    def post(self, url: str, *, json: dict, headers: dict) -> httpx.Response: ...

    def get(self, url: str) -> httpx.Response: ...


class ControlledProductContext(BaseModel):
    """Trusted fixture attestation, checked against canonical inputs in preflight.

    This is not independent proof that arbitrary Python code is network-free.
    The product integration fixture installs these components before attesting.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["evaluation-controlled-context-v1"] = "evaluation-controlled-context-v1"
    fixture_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    configuration_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    provider_transport: Literal["httpx.MockTransport"] = "httpx.MockTransport"
    model_adapter: Literal["FakeModel"] = "FakeModel"
    accounting: Literal["SyntheticAccounting"] = "SyntheticAccounting"


class ProductScopeBinding(BaseModel):
    """Explicit fixture resolver; no implicit PG/source-name lookup or authority."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["evaluation-product-scope-v1"] = "evaluation-product-scope-v1"
    task_id: str = Field(min_length=1)
    workspace_id: UUID
    kb_id: UUID
    source_versions: dict[str, UUID] = Field(min_length=1)

    def resolve(self, task: Task, expected: TurnSubmit, workspace_id: UUID) -> tuple[UUID, ...]:
        binding = ProductScopeBinding.model_validate(self.model_dump(mode="json"))
        if binding.task_id != task.id or set(binding.source_versions) != set(task.source_ids):
            raise ValueError("product_task_source_mapping_mismatch")
        versions = tuple(sorted(set(binding.source_versions.values())))
        if (
            binding.workspace_id != workspace_id
            or binding.kb_id != expected.scope.kb_id
            or versions != expected.scope.version_ids
        ):
            raise ValueError("product_task_scope_mapping_mismatch")
        return versions


class RunnerOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    revision: Literal["evaluation-product-runner-v1"] = "evaluation-product-runner-v1"
    execution_kind: Literal["CONTROLLED_PRODUCT"] = "CONTROLLED_PRODUCT"
    status: Literal[
        "ACCEPTED",
        "FAILED",
        "CANCELLED",
        "INTERRUPTED",
        "UNKNOWN",
        "STALE",
        "ADMITTED",
        "UNAVAILABLE",
        "INVALID",
    ]
    run: PublicRun | None = None
    result: AcceptedResult | None = None
    trace: ConversationTrace | None = None
    elapsed_ms: float = Field(ge=0)
    error_code: (
        Literal[
            "product_submit_outcome_unavailable", "product_readback_unavailable", "product_readback_invalid"
        ]
        | None
    ) = None
    semantic_quality: Literal["NOT_ASSESSED"] = "NOT_ASSESSED"

    @model_validator(mode="after")
    def accepted_bundle(self):
        if self.status == "ACCEPTED":
            if not all((self.run, self.result, self.trace)):
                raise ValueError("accepted_readback_bundle_required")
            if (
                self.run.status != "ACCEPTED"
                or self.run.accepted != self.result
                or (self.result.run_id, self.result.conversation_id, self.result.turn_id)
                != (self.run.id, self.run.conversation_id, self.run.turn_id)
                or (self.trace.run_id, self.trace.conversation_id, self.trace.turn_id)
                != (self.run.id, self.run.conversation_id, self.run.turn_id)
                or self.trace.status != "ACCEPTED"
                or self.trace.acceptance_id != self.result.acceptance_id
                or self.trace.output_state_id != self.result.acceptance_id
                or self.trace.input_head_id != self.run.expected_head
                or self.run.completed_at is None
                or self.trace.created_at != self.run.created_at
                or self.trace.completed_at != self.run.completed_at
            ):
                raise ValueError("accepted_readback_bundle_mismatch")
            _validate_control(self.result, self.trace)
        elif self.result is not None:
            raise ValueError("unaccepted_result_forbidden")
        elif self.status not in {"INVALID", "UNAVAILABLE"}:
            if self.run is None or self.trace is None or self.status != self.run.status:
                raise ValueError("unaccepted_readback_status_mismatch")
            if (
                self.trace.status != self.run.status
                or self.run.accepted is not None
                or (self.trace.run_id, self.trace.conversation_id, self.trace.turn_id)
                != (self.run.id, self.run.conversation_id, self.run.turn_id)
                or self.trace.input_head_id != self.run.expected_head
                or self.trace.created_at != self.run.created_at
                or self.trace.completed_at != self.run.completed_at
                or self.trace.acceptance_id is not None
                or self.trace.output_state_id is not None
                or self.trace.metadata_availability != "no_accepted_bundle"
            ):
                raise ValueError("unaccepted_readback_status_mismatch")
        return self


class _InvalidReadback(ValueError):
    pass


def _require(condition: bool) -> None:
    if not condition:
        raise _InvalidReadback


def _validate_control(result, trace):
    if result.result.kind == "clarification":
        if trace.metadata_availability != "control_bundle" or any(
            getattr(trace, name) is not None
            for name in (
                "documents",
                "evidence_ids",
                "citations",
                "evidence_pack_identity",
                "retrieval_profile",
                "validation",
                "interpretation_mode",
                "interpretation_identity",
                "selected_query",
                "history_sources",
                "input_state_item_ids",
            )
        ):
            raise ValueError("control_readback_bundle_mismatch")


class ConversationRunner:
    def __init__(self, client: ProductClient, *, workspace_id: UUID, readback_limit: int = 2):
        if type(readback_limit) is not int or not 1 <= readback_limit <= 3:
            raise ValueError("bounded_readback_limit_required")
        if not isinstance(client, httpx.Client):
            raise ValueError("controlled_local_client_required")
        if isinstance(client._transport, httpx.MockTransport):
            if any(
                transport is not None and not isinstance(transport, httpx.MockTransport)
                for transport in client._mounts.values()
            ):
                raise ValueError("controlled_local_client_required")
            self.controlled_context = None  # Unit contract transport; no business runtime is exercised.
        else:
            from fastapi.testclient import TestClient

            if not isinstance(client, TestClient):
                raise ValueError("controlled_local_client_required")
            context = getattr(client.app.state, "evaluation_controlled_context", None)
            if not isinstance(context, ControlledProductContext):
                raise ValueError("controlled_product_attestation_required")
            self.controlled_context = ControlledProductContext.model_validate(context.model_dump(mode="json"))
        self.client, self.workspace_id, self.readback_limit = client, workspace_id, readback_limit

    def submit(self, conversation_id: UUID, body: TurnSubmit, idempotency_key: str) -> RunnerOutcome:
        if not 1 <= len(idempotency_key) <= 128:
            raise ValueError("invalid_idempotency_key")
        started = time.perf_counter()
        try:
            response = self.client.post(
                f"/v1/conversations/{conversation_id}/turns",
                json=body.model_dump(mode="json"),
                headers={"Idempotency-Key": idempotency_key},
            )
        except httpx.TransportError:
            return self._outcome(started, "UNAVAILABLE", error_code="product_submit_outcome_unavailable")
        if response.status_code not in {200, 202}:
            return self._outcome(started, "UNAVAILABLE", error_code="product_submit_outcome_unavailable")
        try:
            admitted = PublicRun.model_validate(response.json())
            _require(admitted.conversation_id == conversation_id)
            _require(admitted.expected_head == body.expected_head)
        except (ValidationError, ValueError):
            return self._outcome(started, "INVALID", error_code="product_readback_invalid")
        return self._readback(conversation_id, admitted.id, body, started)

    def readback(self, conversation_id: UUID, run_id: UUID, body: TurnSubmit) -> RunnerOutcome:
        """Read a known identity without any dispatch or cancellation authority."""
        return self._readback(conversation_id, run_id, body, time.perf_counter())

    def _get(self, path: str, contract):
        for _ in range(self.readback_limit):
            try:
                response = self.client.get(path)
            except httpx.TransportError:
                continue
            if response.status_code != 200:
                continue
            try:
                return contract.model_validate(response.json())
            except (ValidationError, ValueError):
                raise _InvalidReadback from None
        raise httpx.ReadError("product_readback_unavailable")

    def _readback(self, conversation_id, run_id, body, started):
        run = result = trace = None
        root = f"/v1/conversations/{conversation_id}/runs/{run_id}"
        try:
            run = self._get(root, PublicRun)
            _require(run.id == run_id and run.conversation_id == conversation_id)
            _require(run.expected_head == body.expected_head)
            if run.status == "ACCEPTED":
                _require(run.accepted is not None and run.completed_at is not None)
                result = self._get(root + "/result", AcceptedResult)
                _require(result == run.accepted)
                _require(result.run_id == run.id and result.turn_id == run.turn_id)
                _require(result.conversation_id == conversation_id)
            else:
                _require(run.accepted is None)
            trace = self._get(root + "/trace", ConversationTrace)
            self._validate_trace(run, result, trace, body)
        except (_InvalidReadback, ValueError):
            return self._outcome(started, "INVALID", error_code="product_readback_invalid", run=run)
        except httpx.TransportError:
            return self._outcome(started, "UNAVAILABLE", error_code="product_readback_unavailable", run=run)
        return self._outcome(started, run.status, run=run, result=result, trace=trace)

    def _validate_trace(self, run, result, trace, body):
        _require(
            (trace.run_id, trace.conversation_id, trace.turn_id) == (run.id, run.conversation_id, run.turn_id)
        )
        _require(trace.status == run.status)
        _require(trace.created_at == run.created_at and trace.completed_at == run.completed_at)
        _require(trace.scope == body.scope and trace.original_question == body.question)
        _require(trace.input_head_id == body.expected_head)
        if result is None:
            _require(trace.acceptance_id is None and trace.output_state_id is None)
            _require(trace.metadata_availability == "no_accepted_bundle")
            return
        _require(
            trace.acceptance_id == result.acceptance_id and trace.output_state_id == result.acceptance_id
        )
        _validate_control(result, trace)
        if result.result.kind != "documentary_answer":
            _require(trace.metadata_availability in {"control_bundle", "documentary_bundle"})
            return
        answer = result.result
        _require(trace.metadata_availability == "documentary_bundle")
        _require(trace.validation == "CURRENT_PACK_PHYSICAL_ONLY")
        _require(trace.documents == answer.documents)
        versions = {document.document_version_id for document in answer.documents}
        _require(bool(versions) and versions <= set(body.scope.version_ids))
        citations = tuple((c.label, c.evidence_id, c.document_version_id) for c in answer.citations)
        traced = tuple((c.label, c.evidence_id, c.document_version_id) for c in trace.citations or ())
        _require(bool(citations) and citations == traced)
        _require(len({c[0] for c in citations}) == len(citations))
        for citation in answer.citations:
            span = citation.span
            _require(citation.evidence_id == span.id and span.id in (trace.evidence_ids or ()))
            _require(citation.document_version_id in versions)
            _require(span.scope.revision_id == citation.document_version_id)
            _require(span.scope.kb_id == body.scope.kb_id and span.scope.workspace_id == self.workspace_id)
            _require(
                span.start_offset < span.end_offset and span.end_offset - span.start_offset == len(span.quote)
            )
            _require(digest(span.quote) == span.quote_sha256)
            _require(citation.content_url == f"/v1/document-versions/{citation.document_version_id}/content")

    @staticmethod
    def _outcome(started, status, **fields):
        return RunnerOutcome(status=status, elapsed_ms=(time.perf_counter() - started) * 1000, **fields)


def outcome_to_receipt(
    experiment: Experiment,
    planned: PlannedExecution,
    outcome: RunnerOutcome,
    artifacts: dict[str, str],
    *,
    task: Task,
    expected: TurnSubmit,
    allowed_version_ids: tuple[UUID, ...],
) -> ExecutionReceipt:
    """Bind durable controlled readback to one frozen planned execution.

    Mock usage is not copied to tokens/cost or paid-provider counters. Those
    remain unavailable: controlled ledger records establish boundary behavior.
    """
    experiment = Experiment.model_validate(experiment.model_dump(mode="json"))
    planned = PlannedExecution.model_validate(planned.model_dump(mode="json"))
    outcome = RunnerOutcome.model_validate(outcome.model_dump(mode="json"))
    task = Task.model_validate(task.model_dump(mode="json"))
    expected = TurnSubmit.model_validate(expected.model_dump(mode="json"))
    if experiment.execution_kind != "CONTROLLED_PRODUCT" or experiment.authorization != "PROVIDER_FREE_ONLY":
        raise ValueError("controlled_execution_required")
    if planned not in experiment.planned:
        raise ValueError("execution_not_planned")
    if task.kind != "RAG" or planned.mode == "agent_task":
        raise ValueError("agent_runtime_unavailable")
    if (
        task.id != planned.task_id
        or task.family_id != planned.family_id
        or task.question != expected.question
    ):
        raise ValueError("execution_task_mismatch")
    if len(set(allowed_version_ids)) != len(allowed_version_ids) or set(expected.scope.version_ids) != set(
        allowed_version_ids
    ):
        raise ValueError("execution_source_scope_mismatch")
    if task.history_turns == 0 and (planned.mode != "single_turn" or expected.expected_head is not None):
        raise ValueError("execution_prefix_mode_mismatch")
    if task.history_turns > 0 and (
        planned.mode not in {"fixed_prefix", "closed_loop"} or expected.expected_head is None
    ):
        raise ValueError("execution_prefix_mode_mismatch")
    if outcome.trace and (
        outcome.trace.original_question != task.question
        or outcome.trace.scope != expected.scope
        or outcome.trace.input_head_id != expected.expected_head
    ):
        raise ValueError("execution_product_input_mismatch")
    run, result = outcome.run, outcome.result
    return ExecutionReceipt(
        **planned.model_dump(),
        experiment_id=experiment.id,
        manifest_sha256=artifact_digest(experiment),
        certificate_sha256=experiment.certificate_sha256,
        execution_kind="CONTROLLED_PRODUCT",
        status=outcome.status,
        conversation_id=str(run.conversation_id) if run else None,
        turn_id=str(run.turn_id) if run else None,
        run_id=str(run.id) if run else None,
        acceptance_id=str(result.acceptance_id) if result else None,
        result_kind=result.result.kind if result else None,
        elapsed_ms=outcome.elapsed_ms,
        timeout_censored=bool(run and run.deadline_elapsed),
        error_code=outcome.error_code,
        artifacts=artifacts,
    )
