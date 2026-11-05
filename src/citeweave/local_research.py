"""Main Conversation/Agent composition for an explicitly configured local model."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from citeweave.conversation_contract import CoreConflict, Execution
from citeweave.local_model import (
    PROVIDER,
    LocalAccounting,
    LocalLlamaFunctions,
    LocalLlamaProvider,
    sha,
    verified_model,
)


def backend_from(path):
    path = Path(path).resolve()
    return verified_model(str(path), sha(path.read_bytes()))


def configure_research(config):
    """One server composition; no per-question or Gold-dependent configuration."""
    config.interpretation_contract = "relevance-v10"
    config.telecom_answer_prompt = "answer-evidence-first-v1"
    config.conversation_citation_presentation = "observed-native-passages-v4"
    config.conversation_clarification_profile = "control-payload-v1"
    config.interpretation_history_input = "audit-and-signals-v1"
    config.structural_rerank_pool_size = 60
    config.structural_fallback_paragraph_completion = True
    config.structural_paragraph_budget_order = True
    config.structural_native_parent_completion = True
    config.structural_native_source_identity = True
    for key in (
        "lexical_query",
        "navigation_query",
        "navigation_units",
        "navigation_conjunct_lists",
        "navigation_unique_anchor_units",
        "navigation_version_blend",
        "navigation_batch_seed_counts",
        "navigation_direct_atom_json",
        "navigation_source_dependencies",
        "navigation_source_expressions",
    ):
        setattr(config, "structural_" + key, True)
    config.structural_navigation_binding_ms = 5000
    config.structural_navigation_anchor_limit = 8
    config.structural_navigation_capacity = "whole-rules-v1"
    for key in ("active_choice", "state_actions", "state_writes", "route_fallback"):
        setattr(config, "interpretation_" + key, True)


class LocalResearchRuntime:
    def __init__(self, manifest):
        from citeweave.settings import settings

        self.backend = backend_from(manifest)
        configure_research(settings())

    def prepare(self):
        raise CoreConflict("local_research_request_context_required")

    def prepare_for(self, workspace, conversation_id, request):
        self.backend.verify()
        return Execution(
            owner=uuid4(),
            deadline=min(
                datetime.now(timezone.utc) + timedelta(seconds=self.backend.spec.run_timeout_seconds),
                self.backend.spec.expires_at,
            ),
        )

    def execute(self, workspace, run):
        from citeweave import conversations
        from citeweave.conversation_runtime import PhasePlan, ProductionRuntime, RuntimePolicy
        from citeweave.generation_context import observe_context_budget

        request, _ = conversations.execution_input(workspace, run)
        reviewed = None
        if (
            self.backend.spec.source_identity_resolution
            and request.expected_head is None
            and len(request.scope.version_ids) == 1
        ):
            from citeweave.conversation_interpretation import InterpretationDraft
            from citeweave.db import transaction
            from citeweave.document_profiles import native_office
            from citeweave.domain import VersionRow
            from citeweave.source_identity import identity_query

            with transaction() as db:
                version = db.get(VersionRow, request.scope.version_ids[0])
                if (
                    version is not None
                    and version.status == "READY"
                    and native_office(version.profile)
                    and version.source_metadata.get("kind") == "MEETING_RECORD"
                    and identity_query(request.question) is not None
                ):
                    reviewed = InterpretationDraft(topic_relation="shift", dependency="none")
        purposes = ("generation",) if reviewed is not None else ("interpretation", "generation")
        policy = RuntimePolicy(
            workspace_id=workspace,
            conversation_id=run.conversation_id,
            request=request,
            execution_deadline=run.deadline,
            authorization_id=uuid5(NAMESPACE_URL, self.backend.identity + str(run.id)),
            authorization_deadline=run.deadline,
            max_calls=len(purposes),
            max_input_tokens=32000 * len(purposes),
            max_output_tokens=self.backend.spec.max_output_tokens * len(purposes),
            max_yuan=Decimal(0),
            phases=tuple(
                PhasePlan(
                    purpose=p,
                    input_tokens=32000,
                    output_tokens=self.backend.spec.max_output_tokens,
                    max_attempts=1,
                )
                for p in purposes
            ),
            history_scan_limit=100,
            history_statement_ms=2000,
            context_max_bytes=131072,  # Includes the explicit duplicate decoder schema; source caps unchanged.
            answer_validation="bounded-source-validation-v1",
            backend=PROVIDER,
            local_model_manifest_sha256=self.backend.identity,
            source_identity_resolution=self.backend.spec.source_identity_resolution,
            reviewed_interpretation=reviewed,
            navigation_policy="native-recall-first-v1",
        )
        runtime = ProductionRuntime(
            policy, LocalAccounting(self.backend), provider_factory=lambda: LocalLlamaProvider(self.backend)
        )
        # Exact normalization proof is also checked and retained in the immutable
        # Native Candidate; this enables the actual main route, not a test factory.
        with observe_context_budget([]):
            return runtime.execute(workspace, run)


class LocalResourceGrant(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    expires_at: datetime
    max_requests: int
    provider_fee_yuan: Decimal = Decimal(0)


class LocalAgentBudget:
    """Read existing durable phases; never creates a second financial journal."""

    def __init__(self, backend):
        self.backend = backend
        self.grant = LocalResourceGrant(
            id=backend.identity, expires_at=backend.spec.expires_at, max_requests=backend.spec.max_requests
        )

    def reserve(self, *, call_id, task_id, request_sha256, input_tokens, output_tokens, pilot, judge=False):
        from citeweave.db import transaction
        from citeweave.domain import ProviderPhaseRow

        self.backend.verify()
        with transaction() as db:
            phase = db.scalar(select(ProviderPhaseRow).where(ProviderPhaseRow.logical_key == call_id))
            if (
                phase is None
                or phase.provider != PROVIDER
                or phase.reserved_yuan != 0
                or phase.state != "PREPARED"
                or phase.request_hash != request_sha256
                or phase.input_tokens != input_tokens
                or phase.output_tokens != output_tokens
                or judge
            ):
                raise CoreConflict("local_agent_reservation_identity")

    def transition(self, call_id, state, **receipt):
        from citeweave.db import transaction
        from citeweave.domain import ProviderPhaseRow

        with transaction() as db:
            row = db.scalar(select(ProviderPhaseRow).where(ProviderPhaseRow.logical_key == call_id))
            expected = "REJECTED" if state == "KNOWN_NOT_SENT" else state
            if row is None or row.provider != PROVIDER or row.state != expected:
                raise CoreConflict("local_agent_phase_receipt_identity")


def build_agent(manifest):
    from citeweave.agent_service import AgentService
    from citeweave.agent_source_acquisition import SourceAcquisitionTools
    from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
    from citeweave.model_client import ModelGateway
    from citeweave.settings import settings

    backend = backend_from(manifest)
    configure_research(settings())
    tools_factory = SourceAcquisitionTools
    if getattr(backend.spec, "agent_final_schema", "legacy") == "claim-blocks-v1":
        from citeweave.agent_source_bootstrap import CataloguedClaimSourceTools, ClaimBlockSourceTools

        tools_factory = (
            CataloguedClaimSourceTools if backend.spec.initial_source_catalogue else ClaimBlockSourceTools
        )
    elif getattr(backend.spec, "initial_source_catalogue", False):
        raise ValueError("local_catalogue_requires_declared_claim_output")
    return AgentService(
        retriever=StructuralEvidenceRetriever(model=ModelGateway()),
        budget=LocalAgentBudget(backend),
        source_identity=dict(
            kind="LOCAL_RESEARCH", model_sha256=backend.spec.model_sha256, backend_manifest=backend.identity
        ),
        provider=LocalLlamaFunctions(backend),
        identity_guard=backend.verify,
        tools_factory=tools_factory,
        context_profile="a13-"
        + str(
            max(
                n
                for n in (2048, 3072, 4096, 6144, 8192)
                if n <= getattr(backend.spec, "max_output_tokens", 2048)
            )
        ),
        max_tasks=8,
        answer_validation="bounded-source-validation-v1",
    )
