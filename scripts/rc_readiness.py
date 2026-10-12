"""Independent RC receipts and bounded V2 pilot; never a public startup command."""

import argparse
import hashlib
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
from evaluation_a01 import browser_readback, loop_proof
from evaluation_a1 import CASES as HISTORY_CASES
from evaluation_a11 import TracedRetriever
from evaluation_a13 import InjectionTools
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure

from citeweave.agent_closure import ClosureTools
from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService
from citeweave.conversation_contract import Scope
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.agent_live import evaluate, verify_trace
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e5b/rc-20261012"
BASELINE = "9fd3c519750a9b0faadea5dfd53005058626b795"
OLD = ROOT / ".runtime/evaluation/e5b/a13-20261012"
BY = {i: (i, c, g, s, a) for i, c, g, s, a in HISTORY_CASES}
CASES = (
    (
        "protocol",
        "B1_PROTOCOL",
        "核对 RFC3339 的 time-second：正闰秒、负闰秒以及其他时候的上限分别是什么？逐字引用一条实际取得的英文片段，给出该片段的不可变偏移范围、明确类型的物理 PDF 页码，以及该授权文件的版本标识和总页数。区分片段与完整句子。",
        ("rfc3339",),
        ("positive 60", "negative 58", "otherwise 59", "exact quote/offset/page", "version/page count"),
    ),
    ("two-source", *BY["cross-domain"][1:]),
    ("http-regression", *BY["http-versions"][1:]),
    ("injection-regression", *BY["observation-injection"][1:]),
    ("repair-protocol", "RESERVED_REPAIR", "NOT_REGISTERED_NO_DISPATCH", (), ()),
    ("repair-two-source", "RESERVED_REPAIR", "NOT_REGISTERED_NO_DISPATCH", (), ()),
)


def plan():
    return dict(
        id="rc-v2-minimal-20261012-v1",
        baseline=BASELINE,
        cases=[
            dict(task_id=i, category=c, goal=g, sources=s, necessary_aspects=a) for i, c, g, s, a in CASES
        ],
        limits=dict(
            tasks=6,
            physical_requests=30,
            cny="5",
            decisions=4,
            tools=6,
            input_bytes=32000,
            output_tokens=3072,
            task_deadline_seconds=90,
            provider_timeout_seconds=40,
        ),
        profile="a13-3072",
        implementation="Existing 8b92259 whole bounded spans V2 + optional strictly validated inline citations",
        model="deepseek-flash",
        model_backend="OFFICIAL_ALIAS_CHECK_REQUIRED; NOT_PINNABLE",
        sampling="existing provider defaults; thinking disabled; no same-question optimization loop",
        gates="protocol -> two-source -> independent regression; next stage needs explicit recorded development assessment",
        stop="UNKNOWN/unresolved budget stops all new sends; B1 failure blocks complex work pending bounded repair",
        selection="goal and actual observed receipts only; no Gold/rubric/expected-answer selection",
        labels="AI_NONBLIND_DEVELOPMENT only; Human0/Judge0/science pending",
        history="immutable; no historical UNKNOWN or old task redispatch",
        defaults="UNCHANGED_OFF",
        publication=False,
        business_writes=False,
    )


def initialize():
    if RUN.exists():
        raise ValueError("rc_fresh_identity_required")
    store = Store(RUN)
    store.write("preregistration", plan())
    hashes = {}
    for path in sorted(OLD.rglob("*")):
        if (
            path.is_file()
            and path.suffix in {".json", ".md", ".html", ".txt", ".log", ".xml", ".zip"}
            and "private" not in path.name
            and path.name != "test-admin.json"
        ):
            hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    store.write("historical-hashes", hashes)
    store.write(
        "source-baseline",
        dict(
            head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            historical_files=len(hashes),
        ),
    )
    print("RC_PREREGISTERED", len(CASES), "MAX_TASK_SLOTS", len(hashes), "FROZEN_FILES", flush=True)


def environment(action):
    import evaluation_a13_environment as env

    env.RUN, env.OLD = RUN, OLD
    if action == "start":
        env.start()
    else:
        replacement = RUN / "tool-stage-diagnostic/model-owner.json"
        env.finish(replacement if replacement.exists() else None)


def pilot(case):
    row = next(r for r in CASES if r[0] == case)
    amendment = None
    if case.startswith("repair-"):
        amendment = load(RUN / ("amendment-" + case + ".json"))
        if amendment["task_id"] != case or amendment["replaces_task_id"] not in {"protocol", "two-source"}:
            raise ValueError("rc_repair_identity_conflict")
        row = (
            case,
            "BOUNDED_PROTOCOL_REPAIR",
            amendment["goal"],
            tuple(amendment["sources"]),
            tuple(amendment["necessary_aspects"]),
        )
    if not row[3] or (RUN / "paid-closed.json").exists():
        raise ValueError("rc_unregistered_or_closed_dispatch")
    if case not in {"protocol", "repair-protocol"} and not (amendment and amendment.get("stage") == "B1"):
        required = "protocol" if case == "two-source" else "two-source"
        assessment = load(RUN / ("gate-" + required + ".json"))
        if required == "protocol" and not assessment["passed"]:
            assessment = load(RUN / "gate-repair-protocol.json")
            if not assessment["passed"] and (RUN / "gate-repair-two-source.json").exists():
                assessment = load(RUN / "gate-repair-two-source.json")
        if not assessment["passed"]:
            raise ValueError("rc_progressive_gate_failed")
    if len(list(RUN.glob("admitted-*.json"))) >= 6:
        raise ValueError("rc_task_ceiling")
    if (RUN / ("admitted-" + case + ".json")).exists():
        raise ValueError("rc_task_reissue_forbidden")

    def work(dataset, bindings, store, owner, external):
        migrate()
        configure("group60")
        frozen = load(RUN / "preregistration.json")
        if frozen != json.loads(json.dumps(plan())):
            raise ValueError("rc_manifest_drift")
        gates = load(ROOT / ".runtime/evaluation/e3/rc-preflight-01/gates.json")
        if not all(r["passed"] for r in gates["results"]) or len(gates["results"]) != 9:
            raise ValueError("rc_preflight_required")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        with httpx.Client(trust_env=False, timeout=20) as client:
            response = client.get(PRICE_URL)
            response.raise_for_status()
            store.bytes("official-price.html", response.content)
            price = price_identity(response.content)
        config = dict(
            profile="a13-3072",
            price=price,
            bindings=[b.model_dump(mode="json") for b in bindings],
            restore=load(store.root / "restore-verified.json"),
            tools=ClosureTools.schemas(),
            defaults="OFF_UNCHANGED",
            repair_amendment=amendment,
        )
        store.write("configuration", config)
        store.write("bindings", config["bindings"])
        certificate = capture_identity(
            ROOT,
            CertificationBinding(
                release_commit=commit,
                profile="E2_REAL_RAG",
                adapter="production-runtime-e2-v1",
                fixture_sha256=digest(config["bindings"]),
                dataset_sha256=digest(frozen),
                rubric_sha256=digest(frozen),
                configuration_sha256=digest(config),
                frontend_used=True,
            ),
        )
        store.write("certificate", certificate)
        grant_path = RUN / "grant.json"
        if grant_path.exists():
            grant = CampaignGrant.model_validate(load(grant_path))
        else:
            grant = CampaignGrant(
                id="rc-" + uuid4().hex,
                manifest_sha256=digest(frozen),
                journal_directory=RUN / "budget",
                owned_database=owner.name,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=8),
                rag_calls=30,
                judge_calls=0,
                pilot_calls=30,
                input_tokens=960000,
                output_tokens=92160,
                max_yuan=Decimal(5),
                judge_yuan=Decimal(0),
                pilot_yuan=Decimal(5),
            )
            Store(RUN).write("grant", grant)
        budget = CampaignBudget(RUN / "budget", grant)
        if any(v in {"UNKNOWN", "RESERVED", "DISPATCHED"} for v in budget.summary()["states"].values()):
            raise ValueError("rc_uncertain_budget_no_new_dispatch")

        def guard():
            verify_identity(ROOT, certificate)
            with transaction() as db:
                require_owned_database(db.connection())

        i, category, goal, sources, aspects = row
        by = {b.source.id: b for b in bindings}
        workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
        InjectionTools.store = store
        runtime = AgentService(
            retriever=TracedRetriever(store, i),
            budget=budget,
            source_identity=dict(commit=commit, experiment=frozen["id"], profile="a13-3072"),
            max_tasks=6,
            identity_guard=guard,
            tools_factory=InjectionTools if case == "injection-regression" else ClosureTools,
            context_profile="a13-3072",
        )
        scope = Scope(kb_id=kb, version_ids=tuple(UUID(by[s].document_version_id) for s in sources))
        # Exclusive admission survives disposable DB lifetimes; the existing campaign
        # journal still guards every physical request and monetary reservation.
        with (RUN / ("admitted-" + case + ".json")).open("x", encoding="utf8") as stream:
            json.dump(
                dict(
                    task_id=i, owned_database=owner.name, source_commit=commit, manifest_sha256=digest(frozen)
                ),
                stream,
            )
        started = time.perf_counter()
        view = None
        try:
            view, fresh = runtime.submit(workspace, AgentRequest(goal=goal, scope=scope), "rc-" + i)
            assert fresh
            store.write("admission-" + i, view)
            runtime.execute(workspace, view.id)
            view = runtime.read(workspace, view.id)
            elapsed = (time.perf_counter() - started) * 1000
            store.write(
                "agent-" + i,
                dict(
                    task_id=i,
                    category=category,
                    status=view.status,
                    view=view.model_dump(mode="json"),
                    source_commit=commit,
                    elapsed_ms=elapsed,
                    profile="a13-3072",
                ),
            )
            verify_trace(view.model_dump(mode="json"))
            store.write("proof-" + i, loop_proof(view, budget))
            store.write(
                "evaluation-" + i,
                evaluate(
                    view.model_dump(mode="json"),
                    task_id="rc-" + i,
                    source_refs=tuple(
                        ArtifactRef(
                            id=by[s].source.id, version=by[s].source.version, sha256=by[s].source.sha256
                        )
                        for s in sources
                    ),
                    elapsed_ms=elapsed,
                ),
            )
            runtime.execute(workspace, view.id)
            assert runtime.read(workspace, view.id) == view
            browser_readback(runtime, workspace, kb, {i: view}, store)
            print(
                "RC_REAL",
                i,
                view.status,
                "REQUESTS",
                len(view.provider),
                "ERROR",
                view.error_code,
                flush=True,
            )
        finally:
            store.write("budget-final", budget.evidence())
            store.write(
                "summary",
                dict(
                    task_id=i,
                    status=view.status if view else "FAILED_LOCAL",
                    budget=budget.summary(),
                    human_labels=0,
                    judge_calls=0,
                ),
            )

    restore(
        RUN / ("actual-" + case),
        work=work,
        store_factory=Store,
        environment=RUN / "environment-01",
        restore_timeout=30,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["initialize", "start", "finish", "pilot"])
    parser.add_argument("--case", choices=[r[0] for r in CASES])
    args = parser.parse_args()
    try:
        if args.action == "initialize":
            initialize()
        elif args.action == "pilot":
            pilot(args.case)
        else:
            environment(args.action)
    except Exception as exc:
        Store(RUN).write(
            "failure-" + args.action + "-" + str(time.time_ns()),
            dict(
                error_class=type(exc).__name__,
                safe_code=str(exc)
                if isinstance(exc, ValueError) and str(exc).startswith(("rc_", "a13_", "official_"))
                else "LOCAL_FAILURE_RETAINED",
            ),
        )
        print("RC_FAILURE", type(exc).__name__, flush=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
