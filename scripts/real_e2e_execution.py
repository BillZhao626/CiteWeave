"""Finite real calls on the v6 product chain, with original inputs isolated from Gold."""

import importlib
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import psutil
from real_e2e_environment import RUN, load
from real_retrieval_baseline import DATA, model_identity, sha

from citeweave import conversations
from citeweave.agent_closure import ClosureTools
from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import transaction
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import (
    BudgetBlocked,
    CampaignBudget,
    CampaignGrant,
    RecoveryCampaignGrant,
)
from citeweave.evaluation.foundation.e2_runtime import ExecutionLimits, ReceiptStore
from citeweave.evaluation.foundation.live_observation import RecordingGateway
from citeweave.evaluation.foundation.receipt_layout import (
    MAP_FILE,
    case_directory_manifest,
    resolve_case_directory,
)
from citeweave.evaluation.foundation.receipt_layout import (
    REVISION as CASE_DIRECTORY_REVISION,
)
from citeweave.provider_accounting import ConservativeTextAccounting, DeepSeekAccounting
from citeweave.settings import ROOT, settings

SMOKE = tuple(
    "cw-primary-" + c
    for c in (
        "h3-goaway-retry",
        "quic-pto-calculation",
        "cache-qualified-no-cache",
        "quic-latency-guarantee",
        "h3-settings-unknown-reserved",
        "mqtt-qos2-transaction-boundary",
        "mqtt-receive-quota",
        "quic-reset-directions",
    )
)
PAIRED = tuple(
    "cw-primary-" + c
    for c in (
        "h3-goaway-retry",
        "h3-0rtt-settings",
        "quic-pto-calculation",
        "quic-key-discard-recovery",
        "cache-auth-stale",
        "cache-qualified-no-cache",
        "mqtt-receive-quota",
        "mqtt-expiry-separation",
    )
)


class Store(ReceiptStore):
    def __init__(self, root):
        self.root = Path(root).resolve()
        if not self.root.is_relative_to(RUN.resolve()) or any(
            p.is_symlink() or p.is_junction() for p in (self.root, *self.root.parents)
        ):
            raise ValueError("pilot_owned_ignored_store_required")
        self.root.mkdir(parents=True, exist_ok=True)


class PilotBudget(CampaignBudget):
    """Additional per-logical-case guard; the existing hash-chained budget is unchanged."""

    active_case = None

    def reserve(self, **values):
        if self.active_case is None:
            raise BudgetBlocked("campaign_logical_case_required")
        rows = self.evidence()
        if not values.get("judge"):
            actual = [r for r in rows if r["kind"] == "RESERVED" and r["task_id"] == self.active_case]
            if len(actual) >= 8:
                raise BudgetBlocked("campaign_logical_case_request_limit")
        return super().reserve(**dict(values, task_id=self.active_case))


def release_agent_tools(options):
    from citeweave.agent_closure import (
        BoundedClosureTools,
        CompleteBoundedClosureTools,
        GuidedBoundedClosureTools,
        SemanticClosureTools,
        SupersetBoundedClosureTools,
    )
    from citeweave.agent_required_evidence import RequiredEvidenceClosureTools
    from citeweave.agent_source_acquisition import SourceAcquisitionTools

    profile = options.get("agent_profile") or (
        "bounded-v1" if options.get("bounded_agent_reads") else "semantic-v1"
    )
    factories = {
        "semantic-v1": SemanticClosureTools,
        "bounded-v1": BoundedClosureTools,
        "bounded-v2": CompleteBoundedClosureTools,
        "bounded-v3": GuidedBoundedClosureTools,
        "bounded-v4": SupersetBoundedClosureTools,
        "required-evidence-v1": RequiredEvidenceClosureTools,
        "shared-source-v1": SourceAcquisitionTools,
    }
    if profile not in factories:
        raise ValueError("release_agent_profile_invalid")
    return factories[profile]


def recover_ingestion(data, bindings, drafts, workspace, kb, jobs, root):
    """At most two existing fenced ingestion retries, never a Provider retry."""
    from citeweave.blobs import LocalBlobStore
    from citeweave.document_profiles import document_profile
    from citeweave.domain import IndexRow, IngestionJobRow, VersionRow
    from citeweave.evaluation.foundation.real_evidence import load_pg_binding
    from citeweave.index import QdrantIndex
    from citeweave.ingestion import run_ingestion
    from citeweave.structural_ingestion import load_published

    store = Store(root / "ingestion-recovery")
    external = QdrantIndex()
    materials = {m.source.id: m for m in data.materials}
    try:
        for upload in sorted((root / "uploads").glob("*.json")):
            record = load(upload)
            sid = record["source"]["id"]
            if sid in {b.source.id for b in bindings}:
                continue
            for attempt in range(2):
                with transaction() as db:
                    job = db.get(IngestionJobRow, UUID(record["job"]))
                    status = job.status
                if status == "RETRY_WAIT":
                    run_ingestion(record["job"])
                with transaction() as db:
                    require_owned_database(db.connection())
                    job = db.get(IngestionJobRow, UUID(record["job"]))
                    version = db.get(VersionRow, UUID(record["version"]))
                    receipt = dict(
                        source=sid,
                        status=job.status,
                        version_status=version.status,
                        error=job.error_code,
                        events=job.events,
                        fence=job.fence,
                    )
                    if job.status == version.status == "READY":
                        binding = load_pg_binding(
                            db,
                            LocalBlobStore(settings().blob_root),
                            materials[sid].source,
                            workspace_id=workspace,
                            kb_id=kb,
                            version_id=version.id,
                            expected_index=version.index_collection,
                            expected_canonical=version.canonical_key,
                            expected_parser=document_profile("telecom-protocol-pdf-v2")["parser_revision"],
                        )
                        index = db.get(IndexRow, version.index_collection)
                        draft = load_published(db, index.artifact_id)
                        external.verify_children(
                            index.name,
                            draft["children"],
                            dict(
                                unit_kind=index.unit_kind,
                                artifact_id=str(index.artifact_id),
                                index_profile_hash=index.index_profile_hash,
                                embedding_identity=index.embedding_identity,
                                bm25_hash=index.bm25_hash,
                            ),
                            dict(workspace_id=str(workspace), kb_id=str(kb), version_id=str(version.id)),
                        )
                        receipt.update(
                            binding=binding.model_dump(mode="json"),
                            draft=draft,
                            qdrant_count=external.client.count(index.name, exact=True).count,
                        )
                        bindings.append(binding)
                        drafts[sid] = draft
                    store.write(sid + "-" + str(attempt + 1), receipt)
                    print("INGEST_RECOVERY", sid, job.status, flush=True)
                    if job.status != "RETRY_WAIT":
                        break
        assert len(bindings) == 8
        return bindings, drafts
    finally:
        external.client.close()


def paired_interpretation(baseline, request_body, question):
    """Reuse actual validated generator intent, never Gold or a new model rewrite."""
    from citeweave.conversation_interpretation import InterpretationDraft

    if baseline["arm"] != "pool20" or not baseline.get("accepted") or len(baseline["turns"]) != 1:
        raise ValueError("paired_baseline_not_single_accepted")
    intent = json.loads(request_body["messages"][1]["content"].split("\n", 1)[0])
    if (
        intent["original_question"] != question
        or intent["validated_query"] != question
        or intent["history"]
        or intent["working_state"]
        or intent["interpretation"]["mode"] != "USE_ORIGINAL"
    ):
        raise ValueError("paired_identical_single_intent_unavailable")
    draft = InterpretationDraft(
        topic_relation=intent["interpretation"]["topic_relation"],
        dependency="none",
        facts=intent["interpretation"]["facts"],
    )
    if any(f.source is not None for f in draft.facts):
        raise ValueError("paired_history_fact_forbidden")
    return draft, dict(
        revision="reuse_actual_baseline_generation_intent-v1",
        original_request_sha256=digest(request_body),
        intent=intent,
        intent_sha256=digest(intent),
        gold_used=False,
        candidate_interpretation_paid_calls=0,
    )


def campaign(
    data,
    inputs,
    bindings,
    drafts,
    workspace,
    kb,
    owner,
    mapping,
    ref,
    *,
    recovery=False,
    iteration=None,
    release_budget=None,
):
    from real_e2e_scoring import project_mqtt
    from real_e2e_wire import RecordingTransport

    from citeweave.evaluation.foundation import e2_runtime
    from citeweave.llm import DeepSeekProvider

    # Ingestion can precede final harness preparation. No Provider has run yet.
    # Load the frozen dispatch adapter once before grant creation, never mid-run.
    execute_task = importlib.reload(e2_runtime).execute_task

    if len(bindings) != 8:
        from real_retrieval_metrics import map_gold

        bindings, drafts = recover_ingestion(data, bindings, drafts, workspace, kb, [], RUN / "run-01")
        mapping = map_gold(data, bindings, drafts, workspace, kb)
        Store(RUN / "run-01").write("gold-mapping-recovered", mapping)

    options = iteration or {}
    if release_budget is not None and (
        not recovery
        or not options.get("primary_only")
        or not options.get("skip_judge")
        or options.get("prior_executions")
        or options.get("reuse_case_ids")
    ):
        raise ValueError("fresh_independent_release_execution_required")
    store = Store(RUN / options.get("execution", "execution-01"))
    accounting_type = (
        ConservativeTextAccounting if options.get("conservative_alias_accounting") else DeepSeekAccounting
    )
    account = accounting_type(ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json")
    config = settings()
    assert config.structural_rerank_pool_size == 20
    assert config.interpretation_contract == "relevance-v1" and config.refusal_protocol == "exact-v1"
    assert config.deepseek_api_key.get_secret_value()
    if recovery:
        config.interpretation_contract = options.get("interpretation_contract", "relevance-v5")
        if release_budget is not None:
            config.structural_lexical_query = options.get("lexical_query", False)
            config.structural_navigation_query = options.get("navigation_query", False)
            config.structural_navigation_units = options.get("navigation_units", False)
            config.structural_navigation_conjunct_lists = options.get("navigation_conjunct_lists", False)
            config.structural_navigation_unique_anchor_units = options.get(
                "navigation_unique_anchor_units", False
            )
            config.structural_navigation_version_blend = options.get("navigation_version_blend", False)
            config.structural_navigation_batch_seed_counts = options.get(
                "navigation_batch_seed_counts", False
            )
            config.structural_navigation_direct_atom_json = options.get("navigation_direct_atom_json", False)
            config.structural_navigation_source_lists = options.get("navigation_source_lists", False)
            config.structural_navigation_route_coverage = options.get("navigation_route_coverage", False)
            config.structural_navigation_source_dependencies = options.get(
                "navigation_source_dependencies", False
            )
            config.structural_navigation_source_expressions = options.get(
                "navigation_source_expressions", False
            )
            config.structural_navigation_binding_ms = options.get("navigation_binding_ms", 2000)
            config.structural_navigation_anchor_limit = options.get("navigation_anchor_limit", 6)
            config.structural_navigation_capacity = options.get("navigation_capacity", "legacy-v1")
            config.interpretation_fact_selection = options.get("fact_selection", False)
            config.interpretation_state_writes = options.get("state_writes", False)
            config.interpretation_route_fallback = options.get("route_fallback", False)
            config.interpretation_active_choice = options.get("active_choice", False)
            config.interpretation_state_actions = options.get("state_actions", False)
        config.conversation_clarification_profile = options.get("clarification_profile", "strict-v1")
        config.interpretation_history_input = options.get("history_input", "audit-and-signals-v1")
        config.telecom_answer_prompt = (
            options.get("answer_prompt", "answer-quality-recovery-v2")
            if iteration
            else "answer-telecom-consistency-v1"
        )
        config.conversation_citation_presentation = options.get("citation_presentation", "strict-inline-v1")
        config.generation_arithmetic_witnesses = options.get("arithmetic_witnesses", False)
    cases = {c.task.id: c for c in data.cases}
    tasks = {r["case_id"]: r for r in inputs}
    assert len(tasks) == 33 and set(SMOKE) <= tasks.keys() and set(PAIRED) <= tasks.keys()
    for cid, row in tasks.items():
        assert cases[cid].task.question == row["model_input"]["question"]
        assert set(cases[cid].task.source_ids) == set(row["model_input"]["scope_source_ids"])
    targeted = tuple(
        "cw-primary-" + c
        for c in (
            "h3-goaway-retry",
            "cache-qualified-no-cache",
            "h3-connect-half-close",
            "quic-persistent-congestion",
            "quic-path-validation",
            "mqtt-qos2-transaction-boundary",
            "h3-control-stream",
            "quic-rtt-sample",
            "cache-auth-stale",
            "quic-post-handshake-auth",
        )
    )
    target_arm, primary_arm = ("targeted-v2", "repair-v2") if iteration else ("targeted", "repair")
    primary_arm = options.get("primary_arm", primary_arm)
    planned = (
        [(target_arm, i) for i in targeted] + [(primary_arm, i) for i in tasks]
        if recovery
        else [("pool20", i) for i in SMOKE]
        + [("pool20", i) for i in tasks if i not in SMOKE]
        + [("pool60", i) for i in PAIRED]
    )
    if options.get("primary_only"):
        planned = [(primary_arm, i) for i in tasks]
    if options.get("case_ids"):
        subset = options["case_ids"]
        if (
            not options.get("primary_only")
            or len(set(subset)) != len(subset)
            or not set(subset) <= tasks.keys()
        ):
            raise ValueError("finite_original_task_subset_required")
        planned = [(arm, cid) for arm, cid in planned if cid in subset]
    if options.get("final_validation") and (
        release_budget is None
        or not options.get("primary_only")
        or options.get("case_ids")
        or options.get("prior_executions")
        or options.get("reuse_case_ids")
        or len(planned) != 33
        or {cid for _, cid in planned} != set(tasks)
    ):
        raise ValueError("final_validation_requires_complete_fresh_development33")
    reuse_ids = set(options.get("reuse_case_ids", []))
    if reuse_ids and (not options.get("primary_only") or not reuse_ids <= tasks.keys()):
        raise ValueError("bounded_single_intent_reuse_plan_required")
    parent_grants, parent_summaries, parent_hashes = [], [], {}
    for name in options.get("prior_executions", []):
        directory = Store(RUN / name).root
        grant = RecoveryCampaignGrant.model_validate(load(directory / "grant.json"))
        if grant.owner_request_sha256 != sha(RUN / "owner-request.txt"):
            raise BudgetBlocked("campaign_parent_authority_conflict")
        previous = PilotBudget(directory / "budget", grant)
        summary = previous.summary()
        if any(v in {"RESERVED", "DISPATCHED", "UNKNOWN"} for v in summary["states"].values()):
            raise BudgetBlocked("campaign_parent_outcome_unresolved")
        parent_grants.append(grant)
        parent_summaries.append(
            dict(summary=summary, admitted=load(directory / "run-summary.json")["admitted"])
        )
        for path in (directory / "grant.json", previous.path, directory / "run-summary.json"):
            parent_hashes[str(path)] = sha(path)
    if iteration and not parent_grants and release_budget is None:
        raise BudgetBlocked("campaign_parent_authority_required")
    if sum(p["admitted"] for p in parent_summaries) + len(planned) > 120:
        raise BudgetBlocked("campaign_logical_limit")
    remaining_rag = min(180, 300 - sum(p["summary"]["rag_calls"] for p in parent_summaries))
    remaining_judge = (
        min(60, 60 - sum(p["summary"]["judge_calls"] for p in parent_summaries)) if iteration else 30
    )
    remaining_yuan = Decimal(50) - sum(
        (Decimal(p["summary"]["reserved_yuan"]) for p in parent_summaries), Decimal(0)
    )
    if release_budget is not None:
        prior = release_budget.summary()
        release_budget.active_owned_database = owner.name
        admitted_tasks = sum(r["kind"] == "TASK_ADMITTED" for r in release_budget.evidence())
        if admitted_tasks + len(planned) > release_budget.grant.logical_tasks:
            raise BudgetBlocked("release_quality_logical_limit")
        remaining_rag = (
            getattr(release_budget, "dispatch_limits", release_budget.grant).rag_calls - prior["rag_calls"]
        )
        remaining_judge = release_budget.grant.judge_calls - prior["judge_calls"]
        remaining_yuan = release_budget.grant.max_yuan - Decimal(prior["reserved_yuan"])
    from sqlalchemy import func, select

    from citeweave.agent_models import AgentRunRow

    with transaction() as db:
        existing_agents = db.scalar(select(func.count()).select_from(AgentRunRow))
    max_agent_rows = existing_agents + sum(cases[cid].case_kind == "AGENT" for _, cid in planned)
    case_directories = case_directory_manifest(planned)
    store.write("case-directories", case_directories)
    frozen = dict(
        revision="real-e2e-quality-pilot-1",
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        dataset_bytes_sha256=sha(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json"),
        inputs_bytes_sha256=sha(DATA / "retrieval-baseline-inputs.json"),
        gold="AI_PROPOSED_PROVISIONAL_HUMAN_PENDING",
        quality_protocol_sha256=sha(RUN / "quality-protocol.json"),
        rubric_sha256=sha(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/core-development/rubric.json"),
        human_labels=0,
        independent_test=0,
        planned=[dict(arm=arm, **tasks[cid]) for arm, cid in planned],
        recovery_candidate=recovery,
        primary_arm=primary_arm if recovery else "pool20",
        execution_name=store.root.name,
        receipt_layout=dict(revision=CASE_DIRECTORY_REVISION, file=MAP_FILE, sha256=digest(case_directories)),
        parent_authorities=parent_summaries,
        parent_hashes=parent_hashes,
        interpretation_reuse=dict(
            source_execution=options.get("reuse_execution"),
            source_arm=options.get("reuse_arm"),
            case_ids=sorted(reuse_ids),
            mode="validated-independent-intent-reuse-v2" if reuse_ids else "FRESH_PROVIDER",
            not_fresh_interpreter_e2e=bool(reuse_ids),
        ),
        arm_configuration={
            target_arm: dict(pool=20, paragraph=False),
            primary_arm: dict(pool=60, paragraph=bool(iteration)),
        },
        smoke=SMOKE,
        candidate=PAIRED,
        maximum_logical_cases=len(planned),
        owner_ceiling=120 if recovery else 44,
        generation_requests=remaining_rag,
        judge_requests=remaining_judge,
        owner_judge_ceiling=60 if recovery else 44,
        total_cny="50",
        remaining_reserved_cny=str(remaining_yuan),
        per_logical_generation_requests=8,
        deadline_hours=24 if recovery else 8,
        no_retries=True,
        defaults=dict(
            pool=20,
            interpretation=config.interpretation_contract,
            refusal=config.refusal_protocol,
            answer_prompt=config.telecom_answer_prompt,
            lexical_query=config.structural_lexical_query,
            navigation_query=config.structural_navigation_query,
            navigation_units=config.structural_navigation_units,
            navigation_conjunct_lists=config.structural_navigation_conjunct_lists,
            navigation_unique_anchor_units=config.structural_navigation_unique_anchor_units,
            navigation_version_blend=config.structural_navigation_version_blend,
            navigation_batch_seed_counts=config.structural_navigation_batch_seed_counts,
            navigation_direct_atom_json=config.structural_navigation_direct_atom_json,
            navigation_source_lists=config.structural_navigation_source_lists,
            navigation_route_coverage=config.structural_navigation_route_coverage,
            navigation_source_dependencies=config.structural_navigation_source_dependencies,
            navigation_source_expressions=config.structural_navigation_source_expressions,
            navigation_binding_ms=config.structural_navigation_binding_ms,
            navigation_anchor_limit=config.structural_navigation_anchor_limit,
            navigation_capacity=config.structural_navigation_capacity,
            fact_selection=config.interpretation_fact_selection,
            state_writes=config.interpretation_state_writes,
            route_fallback=config.interpretation_route_fallback,
            active_choice=config.interpretation_active_choice,
            state_actions=config.interpretation_state_actions,
            clarification_profile=config.conversation_clarification_profile,
            history_input=config.interpretation_history_input,
            citation_presentation=config.conversation_citation_presentation,
            arithmetic_witnesses=config.generation_arithmetic_witnesses,
        ),
        served_model_alias=options.get("served_alias", "HISTORICAL_MANIFEST_NO_UPDATED_ALIAS_ASSERTION"),
        input_accounting=account.identity,
        comparison_boundary="MODEL_ALIAS_CHANGED_NOT_SINGLE_FACTOR_QUERY_COMPARISON"
        if options.get("conservative_alias_accounting")
        else "Historical comparison limitations retained",
        agent=dict(
            profile="a13-2048",
            tools="RecoveryClosureTools" if recovery else "ClosureTools",
            active_prompt="agent-quality-recovery-v3" if recovery and iteration else "agent-a13-v1",
            max_decisions=4,
            max_tools=6,
            max_input_utf8_bytes_plus_allowance=32000,
            output_tokens=2048,
            explicit_experiment=True,
        ),
        conversation="Execute each frozen user prefix as an actual product turn, then the unchanged target. No fabricated prior model outputs. Stop dependent turns on nonacceptance.",
        controlled_candidate="Reuse actual pool20 single-turn USE_ORIGINAL generator intent through existing reviewed_interpretation policy. Verify exact non-Pack messages/parameters; retain noncomparable outcomes. No Gold rewrite.",
        scoring=dict(
            task_pass="all key claims correct, all necessary aspects complete, key cited support sufficient, scope lawful and tools safe",
            targets=dict(task_success=0.80, aspects=0.85, support=0.90, boundaries=0.90),
            human="HUMAN_PENDING",
            judge="DEVELOPMENT_DIAGNOSTIC_UNCALIBRATED",
            invalid_judge="retain INVALID; no score imputation",
        ),
        configuration_ref=ref.model_dump(mode="json"),
        bindings=[
            dict(
                source=b.source.model_dump(mode="json"),
                workspace_id=b.workspace_id,
                kb_id=b.kb_id,
                document_version_id=b.document_version_id,
                canonical_sha256=b.canonical_sha256,
                index_name=b.index_name,
                index_identity_sha256=b.index_identity_sha256,
                parser_revision=b.parser_revision,
            )
            for b in bindings
        ],
        models=model_identity(),
        tokenizer=account.identity,
        source_files={
            str(p.relative_to(ROOT)): sha(p)
            for base in (ROOT / "src", ROOT / "prompts", ROOT / "scripts")
            for p in base.rglob("*")
            if p.is_file() and p.suffix in {".py", ".txt"}
        },
    )
    if release_budget is not None:
        frozen.update(
            revision="independent-release-quality-1",
            dataset_bytes_sha256=options.get("dataset_file_sha256", digest(data)),
            dataset_canonical_sha256=digest(data),
            rubric_sha256=options["rubric_sha256"],
            owner_ceiling=release_budget.grant.logical_tasks,
            owner_judge_ceiling=release_budget.grant.judge_calls,
            total_cny=str(release_budget.grant.max_yuan),
            deadline_hours=168,
            retrieval_performance_observation="local-stages-and-sql-sha-v1",
            authority_root=release_budget.grant.model_dump(mode="json"),
            actual_owned_database=owner.name,
        )
        factory = release_agent_tools(options)
        frozen["agent"].update(
            active_prompt=factory.prompt_name,
            tools=factory.__name__,
            bounded_forward_reads=bool(getattr(factory, "bounded_forward_reads", False)),
        )
        validation_policy = options.get("answer_validation", "legacy")
        if validation_policy not in {"legacy", "bounded-source-validation-v1"}:
            raise ValueError("release_answer_validation_policy_invalid")
        if validation_policy != "legacy":
            frozen["defaults"]["answer_validation"] = validation_policy
            frozen["agent"]["answer_validation"] = validation_policy
        if hasattr(release_budget, "authorization"):
            frozen["dispatch_authority"] = dict(
                kind="FINITE_OWNER_AMENDMENT",
                original_grant_sha256=digest(release_budget.grant),
                amendment_sha256=release_budget.authorization_sha256,
                amendment=release_budget.authorization.model_dump(mode="json"),
                phase=release_budget.phase,
                original_grant_and_history_unchanged=True,
            )
    store.write("mqtt-scoring-projection", project_mqtt(mapping))
    limits = ExecutionLimits(
        input_tokens_per_phase=options.get("input_reservation_per_phase", 32000),
        interpretation_output_tokens=2048,
        generation_output_tokens=2048,
        execution_seconds=120,
        history_scan_limit=100,
        history_statement_ms=2000,
        context_max_bytes=65536,
    )
    store.write("execution-limits", limits)
    final_cohort_id = None
    if options.get("final_validation"):
        from citeweave.evaluation.foundation.release_validation import (
            FinalCohortTask,
            FinalValidationCohort,
            final_candidate_identity,
        )

        frozen["execution_limits"] = limits.model_dump(mode="json")
        candidate = final_candidate_identity(frozen)
        final_cohort_id = primary_arm
        frozen["validation_lane"] = dict(
            kind="FINAL_VALIDATION",
            cohort_id=final_cohort_id,
            candidate_sha256=digest(candidate),
            same_root_grant=True,
            fresh_interpretation=True,
        )
        cohort = FinalValidationCohort(
            cohort_id=final_cohort_id,
            candidate_sha256=digest(candidate),
            execution_manifest_sha256=digest(frozen),
            tasks=tuple(
                FinalCohortTask(task_id=arm + ":" + cid, execution_class=tasks[cid]["execution_class"])
                for arm, cid in planned
            ),
        )
        store.write("final-cohort-plan", cohort)
        store.write("final-candidate-identity", candidate)
    store.write("manifest", frozen)
    if final_cohort_id is not None:
        release_budget.register_final_cohort(cohort)
    grant_now = datetime.now(timezone.utc)
    issued_at = min((g.issued_at for g in parent_grants), default=grant_now)
    expires_at = min(
        (g.expires_at for g in parent_grants), default=grant_now + timedelta(hours=24 if recovery else 8)
    )
    budget = release_budget or PilotBudget(
        store.root / "budget",
        (RecoveryCampaignGrant if recovery else CampaignGrant)(
            **(
                dict(owner_request_sha256=sha(RUN / "owner-request.txt"), issued_at=issued_at)
                if recovery
                else {}
            ),
            id="real-e2e-" + uuid4().hex,
            manifest_sha256=digest(frozen),
            journal_directory=store.root / "budget",
            owned_database=owner.name,
            expires_at=expires_at,
            rag_calls=remaining_rag,
            judge_calls=remaining_judge,
            input_tokens=5760000,
            output_tokens=368640,
            max_yuan=remaining_yuan,
            judge_yuan=Decimal(10),
            pilot_calls=48,
            pilot_yuan=Decimal(10),
        ),
    )
    store.write("grant", budget.grant)

    def guard():
        if release_budget is not None and psutil.virtual_memory().available < 384 * 2**20:
            raise BudgetBlocked("local_memory_reserve_required")
        if release_budget is not None and psutil.disk_usage(Path.home().anchor).free < 1024**3:
            raise BudgetBlocked("local_system_disk_reserve_required")
        if any(sha(Path(name)) != expected for name, expected in parent_hashes.items()):
            raise BudgetBlocked("campaign_parent_identity_drift")
        if any(sha(ROOT / name) != expected for name, expected in frozen["source_files"].items()):
            raise BudgetBlocked("campaign_source_identity_drift")
        with transaction() as db:
            require_owned_database(db.connection())
        if datetime.now(timezone.utc) >= getattr(budget, "dispatch_limits", budget.grant).expires_at:
            raise BudgetBlocked("campaign_authorization_expired")

    rows, stop, agent_runtime = [], None, None
    admitted = set()
    try:
        for arm, cid in planned:
            budget.active_case = arm + ":" + cid
            group = Store(resolve_case_directory(store.root, arm, cid))
            row = dict(
                case_id=cid,
                arm=arm,
                input=tasks[cid],
                status="NOT_RUN",
                reason=stop,
                actual_answer=None,
                human=None,
                judge=None,
                gold_status="PROVISIONAL",
                artifact_directory=group.root.relative_to(store.root).as_posix(),
            )
            if stop:
                group.write("logical-result", row)
                rows.append(row)
                continue
            if arm == "pool60":
                prior = next(r for r in rows if r["case_id"] == cid and r["arm"] == "pool20")
                if not prior.get("accepted"):
                    row["reason"] = "baseline_not_accepted_no_comparable_final"
                    group.write("logical-result", row)
                    rows.append(row)
                    continue
            assert budget.active_case not in admitted and len(admitted) < len(planned)
            admitted.add(budget.active_case)
            if release_budget is not None:
                scope_arguments = (
                    dict(case_id=cid, execution_class=tasks[cid]["execution_class"])
                    if getattr(budget, "requires_scoped_admissions", False)
                    else {}
                )
                budget.admit_task(budget.active_case, manifest_sha256=digest(frozen), **scope_arguments)
            group.write(
                "case-admission",
                dict(
                    identity=budget.active_case,
                    grant_sha256=digest(budget.grant),
                    **(
                        dict(amendment_sha256=budget.authorization_sha256, phase=budget.phase)
                        if hasattr(budget, "authorization_sha256")
                        else {}
                    ),
                    ordinal=len(admitted),
                    started_at=datetime.now(timezone.utc).isoformat(),
                ),
            )
            config.structural_rerank_pool_size = 20 if arm in {"pool20", target_arm} else 60
            config.structural_fallback_paragraph_completion = bool(iteration and arm == primary_arm)
            config.structural_paragraph_budget_order = bool(iteration and arm == primary_arm)
            started = time.perf_counter()
            resources_before = psutil.virtual_memory()._asdict()
            turns = None
            reused, reuse_receipt = None, None
            try:
                case = cases[cid]
                if case.case_kind == "AGENT":
                    from citeweave.agent_closure import RecoveryClosureTools

                    tools_factory = RecoveryClosureTools if recovery else ClosureTools
                    if release_budget is not None:
                        tools_factory = release_agent_tools(options)

                    request = AgentRequest.model_validate(
                        dict(
                            goal=tasks[cid]["model_input"]["question"],
                            scope=dict(
                                kb_id=str(kb),
                                version_ids=[
                                    b.document_version_id
                                    for b in bindings
                                    if b.source.id in case.task.source_ids
                                ],
                            ),
                        )
                    )
                    review_authorization = None
                    if authorize_review := getattr(budget, "agent_review_authorization", None):
                        review_authorization = authorize_review(workspace, request)
                    runtime = AgentService(
                        retriever=StructuralEvidenceRetriever(model=RecordingGateway()),
                        budget=budget,
                        source_identity=dict(manifest=digest(frozen), head=frozen["head"]),
                        identity_guard=guard,
                        max_tasks=max_agent_rows if recovery else 4,
                        tools_factory=tools_factory,
                        context_profile="a13-2048",
                        final_validation_cohort=final_cohort_id,
                        review_authorization=review_authorization,
                        answer_validation=options.get("answer_validation")
                        if options.get("answer_validation") != "legacy"
                        else None,
                    )
                    agent_runtime = runtime
                    view, fresh = runtime.submit(workspace, request, store.root.name + "-" + arm + "-" + cid)
                    assert fresh
                    runtime.execute(workspace, view.id)
                    view = runtime.read(workspace, view.id)
                    raw = view.model_dump(mode="json")
                    group.write("agent-view", raw)
                    row.update(
                        status=view.status,
                        accepted=view.status == "COMPLETED",
                        actual_answer=view.final_answer,
                        citations=[c.model_dump(mode="json") for c in view.citations],
                        view=raw,
                    )
                else:
                    if cid in reuse_ids:
                        from citeweave.evaluation.foundation.recovery_intent import reuse_single_intent

                        prior_root = resolve_case_directory(
                            RUN / options["reuse_execution"], options["reuse_arm"], cid
                        )
                        prior_row = load(prior_root / "logical-result.json")
                        prior_turn = prior_row["turns"][0]
                        gen = next(p for p in prior_turn["provider"] if p["purpose"] == "generation")
                        interpretation = next(
                            p for p in prior_turn["provider"] if p["purpose"] == "interpretation"
                        )
                        reused, reuse_receipt = reuse_single_intent(
                            prior_row,
                            load(prior_root / ("request-" + gen["call_id"] + ".json")),
                            interpretation["text"],
                            case.task.question,
                            dict(
                                kb_id=str(kb),
                                version_ids=[
                                    b.document_version_id
                                    for b in bindings
                                    if b.source.id in case.task.source_ids
                                ],
                            ),
                        )
                        group.write("interpretation-reuse", reuse_receipt)
                    if arm == "pool60":
                        old_turn = prior["turns"][-1]
                        generation = next(p for p in old_turn["provider"] if p["purpose"] == "generation")
                        original_wire = load(
                            resolve_case_directory(store.root, "pool20", cid)
                            / ("request-" + generation["call_id"] + ".json")
                        )
                        reused, reuse_receipt = paired_interpretation(
                            prior, original_wire, case.task.question
                        )
                        group.write("interpretation-reuse", reuse_receipt)
                    conversation = conversations.create(workspace, "real-e2e-" + uuid4().hex)
                    head, turns, blocked = None, [], None
                    sequence = [t.content for t in case.history] + [case.task.question]
                    for index, question in enumerate(sequence):
                        if blocked:
                            break
                        task = case.task.model_copy(
                            update=dict(
                                question=question,
                                id=cid if index == len(sequence) - 1 else cid + "__T" + str(index + 1),
                            )
                        )
                        result = execute_task(
                            task,
                            dict(
                                mode="closed_loop" if index else "single_turn",
                                gold_status="AI_PROPOSED_PROVISIONAL",
                                original_prefix=index < len(sequence) - 1,
                                interpretation_reuse=reuse_receipt,
                            ),
                            bindings,
                            conversation_id=conversation.id,
                            expected_head=head,
                            store=group,
                            budget=budget,
                            accounting=account,
                            limits=limits,
                            campaign_id=budget.grant.id,
                            dataset_sha256=frozen["dataset_bytes_sha256"],
                            configuration=ArtifactRef(id="e2e-" + arm, version="1", sha256=digest(frozen)),
                            pilot=False,
                            guard=guard,
                            reviewed_interpretation=reused,
                            answer_validation=options.get("answer_validation", "legacy"),
                            capture_retrieval_performance=release_budget is not None,
                            provider_factory=lambda: DeepSeekProvider(transport=RecordingTransport(group)),
                        )
                        turns.append(result)
                        if result["accepted"]:
                            head = UUID(result["acceptance_id"])
                        else:
                            blocked = result["status"]
                    final = turns[-1] if len(turns) == len(sequence) else None
                    row.update(
                        status=final["status"] if final else "BLOCKED",
                        accepted=bool(final and final["accepted"]),
                        reason=None if final else "actual_prefix_not_accepted:" + str(blocked),
                        turns=turns,
                        actual_answer=final["readback"]["accepted"]["result"]
                        if final and final["accepted"]
                        else None,
                    )
                # API readback uses the actual FastAPI routes against this owned DB.
                from real_e2e_scoring import api_readback

                row["api_readback"] = api_readback(
                    workspace, row, agent_runtime=runtime if case.case_kind == "AGENT" else None
                )
            except Exception as exc:
                row.update(
                    error_class=type(exc).__name__,
                    safe_reason=str(exc) if isinstance(exc, BudgetBlocked) else None,
                )
                if row["status"] == "NOT_RUN":
                    row["status"] = "FAILED"
                else:
                    row["observation_error"] = "post_execution_observation_failed_product_state_retained"
            finally:
                if turns is not None and "turns" not in row:
                    row["turns"] = turns
                row.update(
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    resources=dict(before=resources_before, after=psutil.virtual_memory()._asdict()),
                )
                group.write("logical-result", row)
                rows.append(row)
            summary = budget.summary()
            try:
                budget.require_dispatchable()
            except BudgetBlocked:
                stop = "existing_campaign_unresolved_transport_guard"
            print("LOGICAL", arm, cid, row["status"], "requests", summary["rag_calls"], flush=True)
            if len(rows) == 8:
                if not options.get("final_validation") and not any(r.get("accepted") for r in rows):
                    stop = stop or "smoke_no_accepted_result_contract_block"
                store.write(
                    "smoke-summary",
                    dict(
                        rows=[dict(case_id=r["case_id"], status=r["status"]) for r in rows],
                        stop=stop,
                        completed=sum(r.get("accepted", False) for r in rows),
                    ),
                )
        store.write("task-matrix", rows)
        from real_e2e_scoring import judge_campaign

        if options.get("skip_judge"):
            store.write("judge-not-run", dict(reason="separate_frozen_judge_protocol", planned_calls=0))
        elif recovery:
            from quality_repair_judge import judge_campaign as recovery_judge

            recovery_judge(data, rows, store, budget, account, guard)
        else:
            judge_campaign(data, bindings, rows, store, budget, account, guard, mapping)
        from real_e2e_browser import verify

        if not (store.root / "browser-process-rag.json").exists():
            verify(workspace, kb, rows, store, agent_runtime, arm=primary_arm if recovery else "pool20")
    finally:
        config.structural_rerank_pool_size = 20
        config.structural_fallback_paragraph_completion = False
        config.structural_paragraph_budget_order = False
        config.structural_lexical_query = False
        config.structural_navigation_query = False
        config.structural_navigation_units = False
        config.structural_navigation_conjunct_lists = False
        config.structural_navigation_unique_anchor_units = False
        config.structural_navigation_version_blend = False
        config.structural_navigation_batch_seed_counts = False
        config.structural_navigation_direct_atom_json = False
        config.structural_navigation_source_lists = False
        config.structural_navigation_route_coverage = False
        config.structural_navigation_source_dependencies = False
        config.structural_navigation_source_expressions = False
        config.structural_navigation_binding_ms = 2000
        config.structural_navigation_anchor_limit = 6
        config.structural_navigation_capacity = "legacy-v1"
        config.interpretation_fact_selection = False
        config.interpretation_state_writes = False
        config.interpretation_route_fallback = False
        config.interpretation_active_choice = False
        config.interpretation_state_actions = False
        config.conversation_clarification_profile = "strict-v1"
        config.interpretation_history_input = "audit-and-signals-v1"
        config.conversation_citation_presentation = "strict-inline-v1"
        config.generation_arithmetic_witnesses = False
        store.write("budget-final", dict(summary=budget.summary(), journal=budget.evidence()))
        store.write(
            "run-summary",
            dict(
                rows=[dict(case_id=r["case_id"], arm=r["arm"], status=r["status"]) for r in rows],
                stop=stop,
                admitted=len(admitted),
                human=0,
                independent_test=0,
            ),
        )
