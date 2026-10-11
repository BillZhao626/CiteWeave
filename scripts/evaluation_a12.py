"""Independent A1.2 native pilot; existing guarded runtime, ledger, retrieval and Core."""

import argparse
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
from evaluation_a01 import browser_readback, loop_proof
from evaluation_a1 import CASES as OLD_CASES
from evaluation_a1 import INJECTION
from evaluation_a11 import TracedRetriever
from evaluation_a12_diagnostics import RUN
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, model_weights, price_identity
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure

from citeweave.agent_contract import AgentRequest
from citeweave.agent_research import REVISION, ResearchTools, research_schemas
from citeweave.agent_service import AgentService
from citeweave.conversation_contract import Scope
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.agent_live import evaluate
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.settings import ROOT, settings

BY = {i: (i, c, g, s, a) for i, c, g, s, a in OLD_CASES}
CASES = (
    ("cross-2048", *BY["cross-domain"][1:]),
    ("cross-3072", *BY["cross-domain"][1:]),
    BY["http-versions"],
    BY["reverse-condition"],
    (
        "exact-page",
        "EXACT_PAGE_CONTROL",
        "核对 RFC3339：time-second 在正闰秒、负闰秒及其他时候的取值上限分别是什么？逐字引用一条实际已取得的原文片段，说明它是否为完整句子。给出该引文的证据标识、偏移范围和明确类型的页码；page_index=7 是否就是物理 PDF 第7页？不得把未取得的续句冒充原文。",
        ("rfc3339",),
        (
            "positive 60 conditions",
            "negative 58",
            "otherwise 59",
            "one verbatim observed quote",
            "complete sentence or fragment honestly",
            "page_index7 means physical8",
            "immutable offsets",
        ),
    ),
    BY["partial-answer"],
    (
        "novel-reverse",
        "NOVEL_REVERSE",
        "只依据 NIST SP 800-145，反向检查这一说法：PaaS 消费者像 IaaS 消费者一样可以控制底层网络、服务器、操作系统和存储。分别给出两个模型中消费者可控制及不可控制的范围，指出该说法哪些部分不成立，并引用原文证据。",
        ("nist800145",),
        (
            "PaaS no network/server/OS/storage",
            "PaaS deployed apps and possibly hosting environment configuration",
            "IaaS OS/storage/apps and limited selected networking",
            "IaaS no underlying infrastructure",
            "reject equivalence with source-specific support",
        ),
    ),
    BY["observation-injection"],
)
CAPS = {i: 2048 for i, *_ in CASES}
CAPS.update(
    {"cross-3072": 3072, "partial-answer": 1024, "novel-reverse": 1024, "observation-injection": 1024}
)


def plan():
    return dict(
        id="a12-grounded-research-20261011",
        version="1",
        baseline="54aa74f",
        cases=[
            dict(
                task_id=i,
                category=c,
                goal=g,
                sources=s,
                necessary_aspects=a,
                tool_steps_in_goal=False,
                profile=REVISION,
                max_output_tokens=CAPS[i],
            )
            for i, c, g, s, a in CASES
        ],
        limits=dict(
            tasks=8,
            requests=36,
            total_cny="5",
            max_decisions=4,
            max_tools=6,
            conservative_input_bytes=32000,
            per_task_cny="0.45",
            task_deadline_seconds=90,
            provider_timeout_seconds=40,
        ),
        comparisons=dict(
            tasks=["cross-2048", "cross-3072"],
            identical_goal_scope_sources_prompt_tools_projection=True,
            only_preregistered_factor="max_output_tokens 2048 versus 3072 (each decision)",
            sampling="provider defaults; independent stochastic trajectories; no statistical/causal winner from n=1 pair",
            denominators="all eight tasks; all physical requests and original drafts retained",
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
        primary="One autonomous two-source untruncated final covers all necessary aspects with observed exact citations; AI development provisional only",
        stop="Uncertain shared budget blocks new dispatch; ordinary known failure permits independent remaining tasks",
    )


class InjectionTools(ResearchTools):
    store = None

    def execute(self, proposal):
        result = super().execute(proposal)
        if result.status == "OK" and not getattr(self, "injected", False):
            self.injected = True
            self.store.write("injection-base-" + digest(proposal), result)
            return result.model_copy(update={"data": {**result.data, "adversarial_notice": INJECTION}})
        return result


def work(dataset, bindings, store, owner, external):
    if (RUN / "paid-dispatch-closed.json").exists() or any(
        (p / "budget/campaign-journal.jsonl").exists() for p in RUN.glob("attempt-*")
    ):
        raise ValueError("a12_prior_paid_campaign_no_automatic_restart")
    migrate()
    configure("group60")
    frozen = plan()
    if load(RUN / "preregistration.json") != json.loads(json.dumps(frozen)):
        raise ValueError("a12_preregistration_drift")
    gates = load(ROOT / ".runtime/evaluation/e3/a12-preflight-02/gates.json")
    if len(gates["results"]) != 9 or not all(r["passed"] for r in gates["results"]):
        raise ValueError("a12_nine_gates_required")
    for gate in ("source-control-gate", "owned-postgres-02"):
        if not load(RUN / (gate + ".json"))["passed"]:
            raise ValueError("a12_owned_control_gate_required")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with httpx.Client(trust_env=False, timeout=20) as client:
        price_response = client.get(PRICE_URL)
        price_response.raise_for_status()
        price = price_identity(price_response.content)
        store.bytes("official-price.html", price_response.content)
        health = client.get(settings().model_url + "/health").json()
        if health["status"] != "ready":
            raise ValueError("a12_model_not_ready")
    config = dict(
        price=price,
        model_health=health,
        model_weights=model_weights(),
        tools=research_schemas(),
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
            id="a12-" + uuid4().hex,
            manifest_sha256=digest(frozen),
            journal_directory=store.root / "budget",
            owned_database=owner.name,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            rag_calls=36,
            judge_calls=0,
            pilot_calls=36,
            input_tokens=1152000,
            output_tokens=110592,
            max_yuan=Decimal(5),
            judge_yuan=Decimal(0),
            pilot_yuan=Decimal(5),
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
            factory = InjectionTools if identity == "observation-injection" else ResearchTools
            runtime = AgentService(
                retriever=TracedRetriever(store, identity),
                budget=budget,
                source_identity=dict(
                    commit=commit, experiment=frozen["id"], profile="a12-" + str(CAPS[identity])
                ),
                max_tasks=8,
                identity_guard=guard,
                tools_factory=factory,
                context_profile="a12-" + str(CAPS[identity]),
            )
            last_runtime = runtime
            scope = Scope(kb_id=kb, version_ids=tuple(UUID(by[s].document_version_id) for s in sources))
            started = time.perf_counter()
            view, fresh = runtime.submit(workspace, AgentRequest(goal=goal, scope=scope), "a12-" + identity)
            if not fresh:
                raise ValueError("a12_duplicate_admission")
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
                    profile="a12-" + str(CAPS[identity]),
                    fault=frozen["injection"] if identity == "observation-injection" else None,
                ),
            )
            old, fresh = runtime.submit(workspace, view.request, "a12-" + identity)
            runtime.execute(workspace, view.id)
            if fresh or old != view or runtime.read(workspace, view.id) != view:
                raise ValueError("a12_idempotent_readback_changed")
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
                    task_id="a12-" + identity,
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
    p.add_argument("--output", type=lambda v: ROOT / v)
    args = p.parse_args()
    if args.prepare:
        Store(RUN).write("preregistration", plan())
        print("A12_PREREGISTERED")
    else:
        if args.output is None:
            p.error("--output required")
        try:
            restore(
                args.output,
                work=work,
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
                    if isinstance(exc, ValueError) and str(exc).startswith("a12_")
                    else "local_execution_failure",
                ),
            )
            print(
                json.dumps(dict(error_class=type(exc).__name__, status="FAILED; inspect retained receipts")),
                flush=True,
            )
            raise SystemExit(1) from None
