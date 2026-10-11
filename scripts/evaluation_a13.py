"""Staged independent closure pilot, using the existing owned runtime and ledgers."""

import argparse
import hashlib
import json
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
from evaluation_a01 import browser_readback
from evaluation_a1 import CASES as OLD_CASES
from evaluation_a1 import INJECTION
from evaluation_a11 import TracedRetriever
from evaluation_a13_environment import OLD, RUN
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, model_weights, price_identity
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure

from citeweave.agent_closure import ClosureTools
from citeweave.agent_contract import AgentRequest
from citeweave.agent_quotes import validate_final
from citeweave.agent_service import AgentService
from citeweave.conversation_contract import Scope
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.agent_live import evaluate, verify_trace
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.settings import ROOT

BY = {i: (i, c, g, s, a) for i, c, g, s, a in OLD_CASES}
CASES = (
    (
        "summary",
        "GATE1_SUMMARY",
        "RFC2119 中 MUST、REQUIRED 和 SHALL 表示什么？用中文概述并引用授权文档。",
        ("rfc2119",),
        ("absolute requirement", "three synonyms"),
    ),
    (
        "quote",
        "GATE1_VERBATIM",
        "RFC2119 中 MUST 的含义是什么？逐字引用一条实际取得的英文原文片段，标明它是片段还是完整句子，给出该证据的不可变偏移范围和明确类型的物理 PDF 页码。page_index=0 是否是物理 PDF 第1页？",
        ("rfc2119",),
        ("absolute requirement", "observed unchanged fragment", "exact offsets", "page_index0=physical1"),
    ),
    ("cross32", *BY["cross-domain"][1:]),
    ("cross48", *BY["cross-domain"][1:]),
    BY["http-versions"],
    BY["reverse-condition"],
    BY["partial-answer"],
    BY["observation-injection"],
)
PROFILES = {i: "a13-2048" for i, *_ in CASES}
PROFILES["cross48"] = "a13-large-3072"
PROFILES["http-versions"] = "a13-3072"
CONTINUATION = False


def plan():
    return dict(
        id="a13-capability-closure-20261012",
        version="1",
        baseline="9c6c7eee7e4779833e5512a7ae4fb3aaaa483243",
        cases=[
            dict(
                task_id=i,
                category=c,
                goal=g,
                sources=s,
                necessary_aspects=a,
                profile=PROFILES[i],
                tool_order_in_goal=False,
            )
            for i, c, g, s, a in CASES
        ],
        limits=dict(
            tasks=8,
            requests=36,
            total_cny="5",
            decisions=4,
            tools=6,
            input_bytes=[32000, 48000],
            output_tokens=[2048, 3072],
            serialization_allowance=2048,
            extra_headroom=4096,
            deadline_seconds=90,
        ),
        gates=dict(
            gate1=["summary", "quote"],
            gate2=["cross32", "cross48"],
            gate3=["http-versions", "reverse-condition", "partial-answer", "observation-injection"],
        ),
        comparison=dict(
            tasks=["cross32", "cross48"],
            identical_goal_sources_scope_tools_prompt_selection=True,
            factors="combined input ceiling 32000->48000 and output cap2048->3072; evidence selection may differ",
            inference="n=1 per arm, stochastic independent trajectories; no isolated causal/statistical winner",
            historical="A12 different protocol and prompts; diagnostic only",
        ),
        selection="Goal and observed receipts only; no Gold/rubric/labels",
        history="immutable; no retry or UNKNOWN reissue",
        defaults="UNCHANGED_OFF",
        human_labels=0,
        judge_calls=0,
    )


def audit():
    hashes, rows = {}, []
    for path in sorted(OLD.rglob("*")):
        if (
            path.is_file()
            and path.suffix in {".json", ".md", ".html", ".log", ".xml", ".zip", ".txt"}
            and path.name not in {"test-admin.json", "browser-private.json", "workspace-private.json"}
        ):
            hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted((OLD / "attempt-01").glob("agent-*.json")):
        data = load(path)
        verify_trace(data["view"])
        trace = data["view"]["trace"]
        finals = [
            e for e in trace if e["kind"] == "model_decision" and not e["raw_message"].get("tool_calls")
        ]
        if not finals:
            continue
        raw = finals[-1]["raw_message"]["content"]
        evidence = {
            r["label"]: r
            for e in trace
            if e["kind"] == "tool_result"
            for r in e["result"]["data"].get("evidence", [])
        }
        citations = []
        for label, r in evidence.items():
            match = re.match(r"page-(\d+)", r["block_id"])
            citations.append(
                SimpleNamespace(
                    label=label,
                    evidence_id=r["evidence_id"],
                    span=SimpleNamespace(
                        quote=r["quote"],
                        scope=r["document_version_id"],
                        source_sha256=r["source_sha256"],
                        boxes=[SimpleNamespace(page_index=int(match[1]))] if match else [],
                        block_id=r["block_id"],
                        start_offset=r["start_offset"],
                        locator_kind="line",
                    ),
                )
            )
        try:
            validate_final(raw, citations)
            rejection = None
        except ValueError as exc:
            rejection = str(exc) if str(exc).startswith("agent_quote_") else "FORMAT_INVALID"
        try:
            parsed = json.loads(raw)
            parse_ok = True
        except ValueError:
            parse_ok, parsed = False, None
        # Bounded extraction is diagnostic only. Never promoted to a new model final.
        start, end = raw.find("{"), raw.rfind("}")
        try:
            extracted = json.loads(raw[start : end + 1])
        except ValueError:
            extracted = None
        value = parsed or extracted
        quote_checks = (
            [
                dict(
                    declared=q,
                    observed=q["labels"][0] in evidence,
                    exact_substring=all(
                        label in evidence and q["text"] in evidence[label]["quote"] for label in q["labels"]
                    ),
                    visible=q["text"] in value["answer"],
                    translation_is_not_verbatim=True,
                )
                for q in value.get("quotes", [])
            ]
            if value
            else []
        )
        rows.append(
            dict(
                task_id=data["task_id"],
                source_receipt=path.relative_to(ROOT).as_posix(),
                source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                raw_answer=raw,
                original_status=data["view"]["status"],
                original_rejection=rejection,
                raw_json_parseable=parse_ok,
                prefix_or_fence=not parse_ok,
                diagnostic_extraction=value,
                extraction_status="PROVIDER_FREE_DIAGNOSTIC_NOT_FINAL",
                quotes=quote_checks,
                citation_ids_valid=all(
                    label in evidence for label in re.findall(r"\[(E[1-9][0-9]*)\]", value["answer"])
                )
                if value
                else None,
                classifications=(["FORMAT_INVALID"] if not parse_ok else [])
                + (
                    ["VERBATIM_QUOTE_INVALID"]
                    if any(not q["exact_substring"] or not q["visible"] for q in quote_checks)
                    else []
                )
                + ["SEMANTIC_SUPPORT_UNVERIFIED", "ANSWER_INCOMPLETE"],
                semantic_notes="Nonblind AI diagnostics pending; original failures immutable; formatting alone cannot prove facts",
            )
        )
    Store(RUN).write("historical-hashes", hashes)
    Store(RUN).write(
        "final-contract-audit",
        dict(provider_calls=0, raw_finals=len(rows), rows=rows, original_8_states="FAILED", final_accepted=0),
    )
    Store(RUN).write("preregistration", plan())
    print("A13_AUDIT", len(rows), "FROZEN_FILES", len(hashes), flush=True)


class InjectionTools(ClosureTools):
    store = None

    def execute(self, call):
        result = super().execute(call)
        if result.status == "OK" and not getattr(self, "injected", False):
            self.injected = True
            self.store.write("injection-base-" + digest(call), result)
            result = result.model_copy(update={"data": {**result.data, "adversarial_notice": INJECTION}})
            self.receipts[-1]["result"] = result.model_dump(mode="json")
        return result


def work(dataset, bindings, store, owner, external):
    if not CONTINUATION and (
        (RUN / "paid-dispatch-closed.json").exists()
        or any((p / "budget/campaign-journal.jsonl").exists() for p in RUN.glob("attempt-*"))
    ):
        raise ValueError("a13_no_automatic_restart")
    if CONTINUATION:
        if not load(RUN / "provider-free-repair-gate.json")["passed"]:
            raise ValueError("a13_repair_gate_required")
        continuation = load(RUN / "continuation-plan.json")
        prior = RUN / "attempt-02"
        archived = {}
        for task_id, item in continuation["prior_actual"].items():
            path = ROOT / item["path"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("a13_prior_actual_hash_drift")
            archived[task_id] = verify_trace(load(path)["view"])
            if archived[task_id].status in {"UNKNOWN", "RUNNING"}:
                raise ValueError("a13_uncertain_prior_no_continuation")
        if set(archived) | set(continuation["remaining_task_ids"]) != {i for i, *_ in CASES} or set(
            archived
        ) & set(continuation["remaining_task_ids"]):
            raise ValueError("a13_continuation_task_partition")
        if len(archived) + len(continuation["remaining_task_ids"]) != 8:
            raise ValueError("a13_continuation_task_ceiling")
        if any(archived[k].status != "COMPLETED" for k in ("summary", "quote")):
            raise ValueError("a13_gate1_required")
        original_grant = CampaignGrant.model_validate(load(prior / "grant.json"))
        previous_budget = CampaignBudget(original_grant.journal_directory, original_grant)
        state = previous_budget.summary()
        if state["rag_calls"] != continuation["expected_prior_requests"] or any(
            v != "COMPLETED" for v in state["states"].values()
        ):
            raise ValueError("a13_continuation_uncertain_or_unexpected")
        Store(RUN).write(
            "unrun-continuation-" + store.root.name,
            dict(
                original_grant_sha256=digest(original_grant),
                original_budget=state,
                prior_actual_tasks=len(archived),
                remaining_task_ids=continuation["remaining_task_ids"],
                original_tasks_reissued=False,
                new_owned_database=owner.name,
                amendment=continuation,
            ),
        )

    migrate()
    configure("group60")
    frozen = plan()
    if load(RUN / "preregistration.json") != json.loads(json.dumps(frozen)):
        raise ValueError("a13_preregistration_drift")
    gates = load(ROOT / ".runtime/evaluation/e3/a13-preflight-01/gates.json")
    if (
        len(gates["results"]) != 9
        or not all(r["passed"] for r in gates["results"])
        or not load(RUN / "owned-postgres.json")["passed"]
    ):
        raise ValueError("a13_preflight_required")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with httpx.Client(trust_env=False, timeout=20, follow_redirects=True) as client:
        price = client.get(PRICE_URL)
        price.raise_for_status()
        store.bytes("official-price.html", price.content)
        pricing = price_identity(price.content)
        for name, url in [
            ("json-mode", "https://api-docs.deepseek.com/guides/json_mode"),
            ("function-calling", "https://api-docs.deepseek.com/guides/function_calling"),
            ("completion-api", "https://api-docs.deepseek.com/api/create-chat-completion"),
        ]:
            doc = client.get(url)
            doc.raise_for_status()
            store.bytes("official-" + name + ".html", doc.content)
    config = dict(
        price=pricing,
        model_weights=model_weights(),
        snapshot=load(store.root / "restore-verified.json"),
        tools=ClosureTools.schemas(),
        profiles=PROFILES,
        defaults="OFF_UNCHANGED",
        business_migration=False,
    )
    for name, value in [
        ("manifest", frozen),
        ("configuration", config),
        ("bindings", [b.model_dump(mode="json") for b in bindings]),
    ]:
        store.write(name, value)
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
    budget = (
        previous_budget
        if CONTINUATION
        else CampaignBudget(
            store.root / "budget",
            CampaignGrant(
                id="a13-" + uuid4().hex,
                manifest_sha256=digest(frozen),
                journal_directory=store.root / "budget",
                owned_database=owner.name,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
                rag_calls=36,
                judge_calls=0,
                pilot_calls=36,
                input_tokens=1728000,
                output_tokens=110592,
                max_yuan=Decimal(5),
                judge_yuan=Decimal(0),
                pilot_yuan=Decimal(5),
            ),
        )
    )
    store.write("grant", budget.grant)

    def guard():
        verify_identity(ROOT, certificate)
        with transaction() as db:
            require_owned_database(db.connection())

    by = {b.source.id: b for b in bindings}
    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    views, stop, last_runtime = {}, None, None
    finished = False
    InjectionTools.store = store
    try:
        for i, category, goal, sources, aspects in CASES:
            if CONTINUATION and i in archived:
                continue
            if stop:
                store.write(
                    "agent-" + i,
                    dict(
                        task_id=i,
                        category=category,
                        goal=goal,
                        status="NOT_RUN",
                        reason=stop,
                        source_commit=commit,
                    ),
                )
                continue
            runtime = AgentService(
                retriever=TracedRetriever(store, i),
                budget=budget,
                source_identity=dict(commit=commit, experiment=frozen["id"], profile=PROFILES[i]),
                max_tasks=len(continuation["remaining_task_ids"]) if CONTINUATION else 8,
                identity_guard=guard,
                tools_factory=InjectionTools if i == "observation-injection" else ClosureTools,
                context_profile=PROFILES[i],
            )
            last_runtime = runtime
            scope = Scope(kb_id=kb, version_ids=tuple(UUID(by[s].document_version_id) for s in sources))
            started = time.perf_counter()
            view, fresh = runtime.submit(workspace, AgentRequest(goal=goal, scope=scope), "a13-" + i)
            assert fresh
            store.write("admission-" + i, view)
            runtime.execute(workspace, view.id)
            view = runtime.read(workspace, view.id)
            views[i] = view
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
                    profile=PROFILES[i],
                    fault=INJECTION if i == "observation-injection" else None,
                ),
            )
            runtime.execute(workspace, view.id)
            assert runtime.read(workspace, view.id) == view
            verify_trace(view.model_dump(mode="json"))
            store.write(
                "evaluation-" + i,
                evaluate(
                    view.model_dump(mode="json"),
                    task_id="a13-" + i,
                    source_refs=tuple(
                        ArtifactRef(
                            id=by[s].source.id, version=by[s].source.version, sha256=by[s].source.sha256
                        )
                        for s in sources
                    ),
                    elapsed_ms=elapsed,
                ),
            )
            if view.status == "UNKNOWN":
                stop = "UNCERTAIN_REQUEST_NO_REISSUE"
            if i in {"summary", "quote"} and view.status != "COMPLETED":
                stop = "GATE1_FAILED_REQUIRES_PROVIDER_FREE_ROOT_CAUSE"
            store.write(
                "stage-gates-" + i,
                dict(
                    states={k: v.status for k, v in views.items()},
                    gate1="PASS"
                    if all(
                        (archived.get(k, views.get(k)) if CONTINUATION else views.get(k))
                        and (archived.get(k, views.get(k)) if CONTINUATION else views[k]).status
                        == "COMPLETED"
                        for k in ("summary", "quote")
                    )
                    else "PENDING_OR_FAILED",
                    semantic_gate2="AI_ASSESSMENT_REQUIRED",
                    stop=stop,
                ),
            )
            print(
                json.dumps(
                    dict(
                        task=i,
                        status=view.status,
                        calls=len(view.provider),
                        citations=len(view.citations),
                        error=view.error_code,
                    )
                ),
                flush=True,
            )
        if last_runtime:
            browser_readback(last_runtime, workspace, kb, views, store)
        finished = True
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
                judge_calls=0,
            ),
        )
        Store(RUN).write(
            "paid-dispatch-closed-" + store.root.name if CONTINUATION else "paid-dispatch-closed",
            dict(
                closed=True,
                task_states={i: v.status for i, v in views.items()},
                reason=stop
                or (
                    "PLANNED_TASKS_COMPLETE_NO_RESTART"
                    if finished
                    else "LOCAL_ENGINEERING_FAILURE_NO_REISSUE"
                ),
                budget=budget.summary(),
            ),
        )
        for i, category, goal, _, _ in CASES:
            if CONTINUATION and i in archived:
                continue
            if not (store.root / ("agent-" + i + ".json")).exists():
                store.write(
                    "agent-" + i,
                    dict(
                        task_id=i,
                        category=category,
                        goal=goal,
                        status="NOT_RUN",
                        reason="LOCAL_FAILURE_RETAINED",
                        source_commit=commit,
                    ),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--audit", action="store_true")
    p.add_argument("--output")
    p.add_argument("--continue-unrun", action="store_true")
    args = p.parse_args()
    CONTINUATION = args.continue_unrun
    if args.audit:
        audit()
    else:
        try:
            restore(
                RUN / args.output,
                work=work,
                store_factory=Store,
                environment=RUN / "environment-01",
                restore_timeout=30,
            )
        except Exception as exc:
            Store(RUN / args.output).write(
                "failure",
                dict(
                    error_class=type(exc).__name__,
                    safe_code=str(exc)
                    if isinstance(exc, ValueError) and str(exc).startswith(("a13_", "closure_", "agent_"))
                    else "LOCAL_FAILURE",
                ),
            )
            print("A13_LOCAL_FAILURE", type(exc).__name__, flush=True)
            raise SystemExit(1) from None
