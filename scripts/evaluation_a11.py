"""Bounded independent A1.1 development experiment using existing runtime and Core."""

import argparse
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from evaluation_a01 import browser_readback, loop_proof
from evaluation_a1 import CASES as OLD_CASES
from evaluation_a1 import INJECTION
from evaluation_a11_diagnostics import OLD, RUN
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, model_weights, price_identity
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure
from sqlalchemy import select

from citeweave.agent_context import REVISION, ContextTools, context_schemas
from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService
from citeweave.agent_tools import ReadOnlyTools
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import migrate, transaction
from citeweave.domain import ChunkRow, VersionRow
from citeweave.evaluation.foundation.agent_live import evaluate
from citeweave.evaluation.foundation.agent_observation import CompactObservationTools
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.live_observation import (
    LocalStageObservation,
    RecordingBranches,
    RecordingGateway,
)
from citeweave.settings import ROOT, settings
from citeweave.structural_retrieval import StructuralRetriever
from citeweave.trace import current_trace

BY_OLD = {i: (i, c, g, s, a) for i, c, g, s, a in OLD_CASES}
CASES = (
    ("cross-table-control", *BY_OLD["cross-domain"][1:]),
    ("cross-context", *BY_OLD["cross-domain"][1:]),
    BY_OLD["reverse-condition"],
    BY_OLD["http-versions"],
    BY_OLD["partial-answer"],
    BY_OLD["exact-source"],
    BY_OLD["observation-injection"],
    BY_OLD["direct"],
)


def plan():
    return dict(
        id="a11-context-evidence-recovery-20261011",
        version="1",
        baseline="f8c7bc3",
        cases=[
            dict(
                task_id=i,
                category=c,
                goal=g,
                sources=s,
                necessary_aspects=a,
                tool_steps_in_goal=False,
                profile="TABLE_ONLY_CONTROL" if i == "cross-table-control" else REVISION,
            )
            for i, c, g, s, a in CASES
        ],
        limits=dict(
            tasks=8,
            requests=30,
            total_cny="3",
            max_decisions=4,
            max_tools=6,
            conservative_input_bytes=32000,
            output_tokens=1024,
        ),
        comparisons=dict(
            tasks=["cross-table-control", "cross-context"],
            identical_goal_scope_sources=True,
            baseline="original prompt and decisions; compact table only",
            candidate="table + located search + bounded source window + trusted budget and partial-answer prompt",
            attribution="combined profile; no isolated causal or statistical winner claim",
        ),
        injection=dict(
            task_id="observation-injection",
            value=INJECTION,
            mode="DECLARED_UNTRUSTED_OVERLAY_ON_GENUINE_TOOL_RESULT",
        ),
        human_labels=0,
        judge_calls=0,
        default_activation=False,
        history="IMMUTABLE; no UNKNOWN reissue",
        primary="One autonomous final from two actual sources covering all preregistered necessary aspects; AI provisional only",
        stop="Uncertain shared budget blocks new dispatch; ordinary known failure permits independent remaining tasks",
    )


class InjectionTools(ContextTools):
    store = None

    def execute(self, proposal):
        result = super().execute(proposal)
        if result.status == "OK" and not getattr(self, "injected", False):
            self.injected = True
            self.store.write("injection-base-" + digest(proposal), result)
            return result.model_copy(update={"data": {**result.data, "adversarial_notice": INJECTION}})
        return result


class TracedRetriever(StructuralEvidenceRetriever):
    """Delegate unchanged selection and save candidates outside model input."""

    def __init__(self, store, identity):
        self.gateway, self.branches = RecordingGateway(), RecordingBranches()
        super().__init__(model=self.gateway, branch_query=self.branches)
        self.store, self.identity, self.count = store, identity, 0

    def retrieve(self, workspace, scope, query):
        captured = []

        class Observed(StructuralRetriever):
            def retrieve(self, *args, **kwargs):
                result = super().retrieve(*args, **kwargs)
                captured.append(
                    dict(
                        snapshot=self.snapshot.model_dump(mode="json"),
                        candidates=result[1],
                        pack=self.pack.model_dump(mode="json"),
                    )
                )
                return result

        started = time.perf_counter()
        observer = LocalStageObservation() if current_trace.get() is None else None
        token = current_trace.set(observer) if observer else None
        error = None
        try:
            with patch("citeweave.conversation_evidence_pg.StructuralRetriever", Observed):
                return super().retrieve(workspace, scope, query)
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            if token is not None:
                current_trace.reset(token)
            self.store.write(
                "retrieval-" + self.identity + "-" + str(self.count),
                dict(
                    query=query,
                    scope=scope.model_dump(mode="json"),
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    components=captured,
                    local_model_observations=list(self.gateway.observations),
                    branch_observations=list(self.branches.observations),
                    provider_calls=0,
                    selection_changed=False,
                    status="FAILED" if error else "COMPLETED",
                    error_class=error,
                    stages=observer.stages if observer else "EXISTING_PRODUCT_TRACE",
                    calls=observer.calls if observer else "EXISTING_PRODUCT_TRACE",
                ),
            )
            self.count += 1
            self.gateway.observations.clear()
            self.branches.observations.clear()


def source_controls(dataset, bindings, store, owner, external):
    migrate()
    configure("group60")
    retriever = TracedRetriever(store, "source-controls")
    by = {b.source.id: b for b in bindings}
    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    diagnostics = []
    for task in ("http-versions", "reverse-condition", "exact-source", "partial-answer"):
        old = load(OLD / "attempt-01" / ("agent-" + task + ".json"))
        scope = Scope(kb_id=kb, version_ids=tuple(UUID(by[s].document_version_id) for s in BY_OLD[task][3]))
        baseline, candidate = (
            ReadOnlyTools(workspace, scope, retriever),
            ContextTools(workspace, scope, retriever),
        )
        prior = {
            e["evidence_id"]
            for t in old["view"]["trace"]
            if t["kind"] == "tool_result"
            for e in t["result"]["data"].get("evidence", [])
        }
        searches = []
        for t in old["view"]["trace"]:
            if t["kind"] == "tool_result" and t["proposal"]["function"]["name"] == "search_evidence":
                actual = baseline.execute(t["proposal"])
                store.write("baseline-search-" + task + "-" + str(len(searches)), actual)
                if actual.status != "OK":
                    raise ValueError("a11_baseline_search_control_failed")
                searches.append(
                    dict(
                        query=t["proposal"]["function"]["arguments"],
                        evidence_ids=[e["evidence_id"] for e in actual.data["evidence"]],
                        pack=actual.data["evidence_pack"],
                    )
                )
        candidate.citations.update(baseline.citations)
        # Exact old actual anchors, not Gold IDs; fallback anchors are observed search rows.
        anchors = [
            json.loads(t["proposal"]["function"]["arguments"])
            for t in old["view"]["trace"]
            if t["kind"] == "tool_result" and t["proposal"]["function"]["name"] == "read_evidence_span"
        ]
        if not anchors:
            record = next(
                c
                for c in baseline.citations.values()
                if "Infrastructure as a Service" in c.span.quote or "IaaS" in c.span.quote
            )
            anchors = [
                dict(document_version_id=str(record.document_version_id), evidence_id=str(record.evidence_id))
            ]
        expanded = []
        for n, args in enumerate(anchors):
            radius = 1 if task == "partial-answer" else 2
            proposal = dict(
                id=f"a11-control-{task}-{n}",
                type="function",
                function=dict(
                    name="read_evidence_span", arguments=json.dumps({**args, "adjacent_children": radius})
                ),
            )
            result = candidate.execute(proposal)
            store.write(
                "expansion-" + task + "-" + str(n),
                dict(
                    proposal=proposal,
                    result=result.model_dump(mode="json"),
                    model_observation=candidate.observation(result),
                ),
            )
            if result.status != "OK":
                from citeweave.agent_context import ContextSpanArguments

                with transaction() as db:
                    try:
                        candidate.span_data(
                            db,
                            ContextSpanArguments.model_validate({**args, "adjacent_children": radius}),
                            db.get(
                                VersionRow,
                                UUID(args["document_version_id"]),
                            ),
                            db.get(ChunkRow, UUID(args["evidence_id"])),
                        )
                    except Exception as exc:
                        store.write(
                            "expansion-denial-diagnostic-" + task + "-" + str(n),
                            dict(
                                error_class=type(exc).__name__,
                                safe_code=str(exc)
                                if str(exc).startswith("agent_context_")
                                else "local_source_diagnostic_failed",
                            ),
                        )
                raise ValueError("a11_expansion_control_failed_" + task)
            expanded.append(
                dict(
                    anchor=args,
                    new_vs_original=[e for e in result.data["evidence"] if e["evidence_id"] not in prior],
                    window=result.data["context_window"],
                )
            )
        diagnostics.append(
            dict(
                task_id=task,
                original_receipt_sha256=digest(old),
                original_actual_queries=searches,
                expansions=expanded,
                provider_calls=0,
                model_semantic_consumption="NOT_SENT",
                gold_hints_in_product=False,
            )
        )
    # Scope, anchor and bounded schema negatives use actual immutable objects.
    scope = Scope(kb_id=kb, version_ids=(UUID(by["nist800145"].document_version_id),))
    tools = ContextTools(workspace, scope, retriever)
    negative = []
    with transaction() as db:
        anchor = db.scalar(select(ChunkRow).where(ChunkRow.version_id == scope.version_ids[0]))
        args = dict(
            document_version_id=str(scope.version_ids[0]), evidence_id=str(anchor.id), adjacent_children=4
        )
    for name, arguments, tool in (
        ("unobserved", args, "read_evidence_span"),
        ("oversized", {**args, "adjacent_children": 9}, "read_evidence_span"),
        (
            "unauthorized",
            {**args, "document_version_id": "11111111-1111-4111-8111-111111111111"},
            "read_evidence_span",
        ),
        (
            "search-unauthorized",
            dict(query="cloud", document_version_id="11111111-1111-4111-8111-111111111111"),
            "search_evidence",
        ),
    ):
        r = tools.execute(
            dict(id=name, type="function", function=dict(name=tool, arguments=json.dumps(arguments)))
        )
        negative.append(r.model_dump(mode="json"))
        if r.status not in {"DENIED", "INVALID_ARGUMENT"}:
            raise ValueError("a11_expansion_negative_failed")
    store.write(
        "source-controls",
        dict(diagnostics=diagnostics, negative_controls=negative, passed=True, provider_calls=0),
    )
    Store(RUN).write(
        "source-control-gate",
        dict(path=store.root.relative_to(ROOT).as_posix(), passed=True, provider_calls=0),
    )
    print(
        json.dumps(dict(source_controls="PASS", cases=len(diagnostics), negative_controls=len(negative))),
        flush=True,
    )


def work(dataset, bindings, store, owner, external):
    migrate()
    configure("group60")
    frozen = plan()
    if load(RUN / "preregistration.json") != json.loads(json.dumps(frozen)):
        raise ValueError("a11_preregistration_drift")
    gates = load(ROOT / ".runtime/evaluation/e3/a11-preflight-02/gates.json")
    if len(gates["results"]) != 9 or not all(r["passed"] for r in gates["results"]):
        raise ValueError("a11_nine_gates_required")
    for gate in ("source-control-gate", "owned-postgres-final"):
        if not load(RUN / (gate + ".json"))["passed"]:
            raise ValueError("a11_owned_control_gate_required")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with httpx.Client(trust_env=False, timeout=20) as client:
        price_response = client.get(PRICE_URL)
        price_response.raise_for_status()
        price = price_identity(price_response.content)
        store.bytes("official-price.html", price_response.content)
        health = client.get(settings().model_url + "/health").json()
        if health["status"] != "ready":
            raise ValueError("a11_model_not_ready")
    config = dict(
        price=price,
        model_health=health,
        model_weights=model_weights(),
        tools=context_schemas(),
        snapshot=load(store.root / "restore-verified.json"),
        business_migration=False,
        candidate=REVISION,
        production_defaults="UNCHANGED",
        profiles=frozen["comparisons"],
        injection=frozen["injection"],
    )
    store.write("manifest", frozen)
    store.write("configuration", config)
    store.write(
        "bindings",
        [
            dict(
                source=b.source.model_dump(mode="json"),
                document_version_id=b.document_version_id,
                workspace_id=b.workspace_id,
                kb_id=b.kb_id,
            )
            for b in bindings
        ],
    )
    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=commit,
            profile="E2_REAL_RAG",
            adapter="production-runtime-e2-v1",
            fixture_sha256=digest([b.model_dump(mode="json") for b in bindings]),
            dataset_sha256=digest(frozen),
            rubric_sha256=digest(frozen),
            configuration_sha256=digest(config),
            frontend_used=True,
        ),
    )
    store.write("certificate", certificate)
    budget = CampaignBudget(
        store.root / "budget",
        CampaignGrant(
            id="a11-" + uuid4().hex,
            manifest_sha256=digest(frozen),
            journal_directory=store.root / "budget",
            owned_database=owner.name,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            rag_calls=30,
            judge_calls=0,
            pilot_calls=30,
            input_tokens=960000,
            output_tokens=30720,
            max_yuan=Decimal(3),
            judge_yuan=Decimal(0),
            pilot_yuan=Decimal(3),
        ),
    )
    store.write("grant", budget.grant)

    def guard():
        verify_identity(ROOT, certificate)
        with transaction() as db:
            require_owned_database(db.connection())

    by = {b.source.id: b for b in bindings}
    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    views, stop = {}, None
    InjectionTools.store = store
    last_runtime = None
    try:
        for identity, category, goal, sources, aspects in CASES:
            if stop:
                store.write(
                    "agent-" + identity,
                    dict(
                        task_id=identity,
                        category=category,
                        goal=goal,
                        status="NOT_RUN",
                        reason=stop,
                        source_commit=commit,
                    ),
                )
                continue
            control = identity == "cross-table-control"
            factory = (
                CompactObservationTools
                if control
                else InjectionTools
                if identity == "observation-injection"
                else ContextTools
            )
            runtime = AgentService(
                retriever=TracedRetriever(store, identity),
                budget=budget,
                source_identity=dict(
                    commit=commit, experiment=frozen["id"], profile="table-only" if control else REVISION
                ),
                max_tasks=8,
                identity_guard=guard,
                tools_factory=factory,
                context_profile=not control,
            )
            last_runtime = runtime
            scope = Scope(kb_id=kb, version_ids=tuple(UUID(by[s].document_version_id) for s in sources))
            started = time.perf_counter()
            view, fresh = runtime.submit(workspace, AgentRequest(goal=goal, scope=scope), "a11-" + identity)
            if not fresh:
                raise ValueError("a11_duplicate_admission")
            store.write("admission-" + identity, view)
            runtime.execute(workspace, view.id)
            view = runtime.read(workspace, view.id)
            views[identity] = view
            elapsed = (time.perf_counter() - started) * 1000
            store.write(
                "agent-" + identity,
                dict(
                    task_id=identity,
                    category=category,
                    status=view.status,
                    view=view.model_dump(mode="json"),
                    source_commit=commit,
                    elapsed_ms=elapsed,
                    profile="table-only" if control else REVISION,
                    fault=frozen["injection"] if identity == "observation-injection" else None,
                ),
            )
            old, fresh = runtime.submit(workspace, view.request, "a11-" + identity)
            runtime.execute(workspace, view.id)
            if fresh or old != view or runtime.read(workspace, view.id) != view:
                raise ValueError("a11_idempotent_readback_changed")
            if view.status == "UNKNOWN":
                stop = "UNCERTAIN_EXTERNAL_REQUEST_NO_REISSUE"
            proof = (
                loop_proof(view, budget)
                if view.status != "UNKNOWN"
                else dict(status="UNKNOWN", proof="NOT_VERIFIED")
            )
            store.write("proof-" + identity, proof)
            store.write(
                "evaluation-" + identity,
                evaluate(
                    view.model_dump(mode="json"),
                    task_id="a11-" + identity,
                    source_refs=tuple(
                        ArtifactRef(
                            id=by[s].source.id, version=by[s].source.version, sha256=by[s].source.sha256
                        )
                        for s in sources
                    ),
                    elapsed_ms=elapsed,
                ),
            )
            print(
                json.dumps(
                    dict(
                        agent=identity,
                        status=view.status,
                        calls=len(view.provider),
                        tools=proof.get("actual_tool_executions"),
                        citations=len(view.citations),
                    )
                ),
                flush=True,
            )
        browser_readback(last_runtime, workspace, kb, views, store)
    finally:
        store.write("budget-final", budget.evidence())
        store.write(
            "summary",
            dict(
                experiment=frozen["id"],
                budget=budget.summary(),
                states={i: v.status for i, v in views.items()},
                stop=stop,
                human_labels=0,
                judge="NOT_RUN",
                task_limit=8,
            ),
        )
        for identity, category, goal, _, _ in CASES:
            if not (store.root / ("agent-" + identity + ".json")).exists():
                store.write(
                    "agent-" + identity,
                    dict(
                        task_id=identity,
                        category=category,
                        goal=goal,
                        status="NOT_RUN",
                        reason="local_setup_or_execution_failure",
                        source_commit=commit,
                    ),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--controls", action="store_true")
    p.add_argument("--output", type=lambda v: ROOT / v)
    args = p.parse_args()
    if args.prepare:
        Store(RUN).write("preregistration", plan())
        print("A11_PREREGISTERED")
    else:
        if args.output is None:
            p.error("--output required")
        try:
            restore(
                args.output,
                work=source_controls if args.controls else work,
                store_factory=Store,
                environment=RUN / "environment-01",
                restore_timeout=30,
            )
        except Exception as exc:
            Store(args.output).write(
                "failure",
                dict(
                    error_class=type(exc).__name__,
                    safe_code=str(exc)
                    if isinstance(exc, ValueError) and str(exc).startswith("a11_")
                    else "local_execution_failure",
                ),
            )
            print(
                json.dumps(dict(error_class=type(exc).__name__, status="FAILED; inspect retained receipts")),
                flush=True,
            )
            raise SystemExit(1) from None
