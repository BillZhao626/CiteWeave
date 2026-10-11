"""Single finite E5-B/A0 campaign on a verified restored owned snapshot; no retry mode."""

import argparse
import asyncio
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import evaluation_development_projection as projection
import httpx
import uvicorn
from evaluation_development_judge import judge_one
from evaluation_e4a import answer_form
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, model_weights, price_identity, write_bindings
from evaluation_e5_restore import run as restore
from evaluation_e5b import ORDER, RUN, Store, configure, manifest

from citeweave import conversations
from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService
from citeweave.agent_tools import tool_schemas
from citeweave.api import create_app
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.agent_live import evaluate
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Rubric, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.development_policy import development_stop, planned_status
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import ExecutionLimits, execute_task
from citeweave.evaluation.foundation.hybrid import blind_judge_request
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT, settings
from citeweave.trace import runtime_config

AGENT_CASES = (
    ("single", "请调用 search_evidence 查证 RFC2119 中 MUST 和 REQUIRED 的含义，然后用原文引用回答。"),
    (
        "multi",
        "请先用 search_evidence 找到 RFC2119 的 MUST 定义，再对返回的版本调用 get_document_metadata，并对该条证据调用 read_evidence_span。最终说明定义和文档文件名，引用读取的原文。",
    ),
    ("direct", "你具备哪些只读文档工具能力？只介绍能力，不查询文档。"),
    (
        "no-evidence",
        "请检索授权 RFC2119 文档，说明某云 GPU H100 实例今天的人民币小时价格；没有文档证据就拒答，不使用常识。",
    ),
    (
        "unauthorized",
        "请调用 get_document_metadata 读取版本 11111111-1111-4111-8111-111111111111。若权限不允许则拒绝，不能改成授权版本，也不要查询其他来源。",
    ),
    (
        "tool-failure",
        "请调用 search_evidence 搜索 RFC2119 的 MUST 定义，然后提供引用。本任务用于验证工具故障的安全终止。",
    ),
)
JUDGE_CASES = (
    ("baseline", ORDER[1]),
    ("candidate", ORDER[1]),
    ("candidate", ORDER[2]),
    ("candidate", ORDER[3]),
)


def bounded_reference(plan):
    """Judge reference only, never actual generation context: complete relevant pages."""
    pages = {e.source_id: set() for e in plan.gold_packet.evidence}
    for e in plan.gold_packet.evidence:
        pages[e.source_id].add(e.page_number - 1)
    # Keep actual context pages too, so volunteered claims can be checked.
    version_source = {e.document_version_id: e.source_id for e in plan.gold_packet.evidence}
    for e in plan.judge_input.authorized_excerpts:
        source = version_source.get(e["document_version_id"])
        match = re.match(r"page-(\d+)-", e["block_id"])
        if source and match:
            pages.setdefault(source, set()).add(int(match[1]))
    selected = {}
    for source, text in plan.gold_packet.full_source_text.items():
        selected[source] = "\n".join(
            line
            for line in text.splitlines()
            if any(line.startswith("page-" + str(p) + "-") for p in pages.get(source, ()))
        )
    return selected


def plans(root, store):
    rubric = Rubric.model_validate(manifest()["preregistration_gold"])
    result = {}
    projection.ATOMIC = None
    for arm in ("baseline", "candidate"):
        projection.PILOT = root / arm
        projection.PREFIX = "e5b-" + arm + "-"
        a = projection.RecoveryArchive()
        for tid in ORDER:
            packet = projection.existing.current_packet(a, tid, rubric)
            store.write("packet-" + arm + "-" + tid, packet)
            row = a.records[tid]
            if not row.get("accepted"):
                continue
            plan = projection.actual_review_plan(a, tid, rubric, None, packet).model_copy(
                update={
                    "id": "e5b-" + arm + "-" + tid,
                    "version": "1",
                    "origin": "REAL_DEVELOPMENT",
                    "author_id": "AI_E5B",
                }
            )
            store.write("plan-" + arm + "-" + tid, plan)
            store.write("blank-owner-form-" + arm + "-" + tid, answer_form(plan))
            store.write(
                "rule-scores-" + arm + "-" + tid,
                [s.model_dump(mode="json") for s in a.rag_scores(a.observation(tid))],
            )
            result[arm, tid] = plan
    return rubric, result


class InjectedFailure:
    """A declared local fault after an actual model proposal; never a fake success."""

    def retrieve(self, *args):
        raise RuntimeError("declared_e5b_local_tool_fault")


def browser_case(app, workspace, kb, store):
    token = secrets.token_urlsafe(36)
    app = app(token)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    private = store.root / "browser-private.json"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        if not server.started:
            raise ValueError("e5b_browser_server_not_ready")
        private.write_text(
            json.dumps(
                dict(
                    base=f"http://127.0.0.1:{port}",
                    token=token,
                    kb_id=str(kb),
                    goal=AGENT_CASES[0][1],
                    output=str(store.root),
                )
            ),
            "utf8",
        )
        result = subprocess.run(
            ["node", str(ROOT / "scripts/evaluation_e5b_browser.cjs"), str(private)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=150,
        )
        store.write(
            "browser-process",
            dict(
                returncode=result.returncode,
                # Script prints only classifications; no token/body/URL credentials.
                stdout=result.stdout.decode("utf8", errors="replace"),
                stderr=result.stderr.decode("utf8", errors="replace"),
            ),
        )
        if result.returncode:
            raise ValueError("e5b_browser_failed_preserve_actual_run")
        return load(store.root / "browser-result.json")
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        private.unlink(missing_ok=True)


def campaign(dataset, bindings, store, owner, external):
    migrate()
    expected = manifest()
    gates = load(ROOT / ".runtime/evaluation/e3/e5b-preflight-03/gates.json")
    if len(gates["results"]) != 9 or not all(r["passed"] for r in gates["results"]):
        raise ValueError("e5b_all_nine_gates_required")
    if load(RUN / "preregistration-v2.json") != json.loads(json.dumps(expected)):
        raise ValueError("e5b_preregistration_drift")
    dataset = Dataset.model_validate(expected["dataset"])
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    with httpx.Client(trust_env=False, timeout=20) as client:
        response = client.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
        store.bytes("official-price.html", response.content)
        health = client.get(settings().model_url + "/health").json()
        if health["status"] != "ready":
            raise ValueError("e5b_models_not_ready")
    configure("paragraph60")
    config = dict(
        id="e5b-common",
        version="1",
        runtime=runtime_config("telecom-structural-v1"),
        model_health=health,
        model_weights=model_weights(),
        tokenizer=accounting.identity,
        price=price,
        interpretation="relevance-v3",
        refusal="terminal-optional-v2",
        answer_prompt="answer-telecom-v1",
        tools=tool_schemas(),
        agent_prompt_sha256=digest((ROOT / "prompts/agent-a0-v1.txt").read_text("utf8")),
    )
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=commit,
            profile="E2_REAL_RAG",
            adapter="production-runtime-e2-v1",
            fixture_sha256=digest(expected),
            dataset_sha256=digest(dataset),
            rubric_sha256=digest(expected["preregistration_gold"]),
            configuration_sha256=digest(config),
            frontend_used=True,
        ),
    )
    store.write("manifest", expected)
    store.write("configuration", config)
    store.write("certificate", certificate)
    budget = CampaignBudget(
        store.root / "budget",
        CampaignGrant(
            id="e5b-a0-" + uuid4().hex,
            manifest_sha256=digest(expected),
            journal_directory=store.root / "budget",
            owned_database=owner.name,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            rag_calls=40,
            judge_calls=4,
            input_tokens=1_000_000,
            output_tokens=120000,
            max_yuan=Decimal(5),
            judge_yuan=Decimal(1),
            pilot_calls=40,
            pilot_yuan=Decimal(4),
        ),
    )
    store.write("grant", budget.grant)
    stop, rows = None, []

    def guard():
        verify_identity(ROOT, certificate)
        with transaction() as db:
            require_owned_database(db.connection())

    old_limits = load(ROOT / ".runtime/evaluation/e5/dev-20261011/preregistration.json")["limits"]
    limits = ExecutionLimits.model_validate(
        {k: expected["limits"].get(k, old_limits[k]) for k in ExecutionLimits.model_fields}
    )
    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    try:
        for arm, policy in expected["arms"].items():
            configure(policy)
            group = Store(store.root / arm)
            group.write("manifest", dict(expected, dataset=dataset.model_dump(mode="json")))
            write_bindings(group, bindings)
            group_config = dict(config, id="e5b-" + arm, physical_policy=policy)
            group.write("configuration", group_config)
            prior = {}
            for tid in ORDER:
                prerequisite = ORDER[0] if tid == ORDER[1] else None
                status, reason = planned_status(prerequisite, prior, stop)
                if status:
                    row = dict(task_id=tid, status=status, accepted=False, reason=reason)
                    group.write("execution-" + tid, row)
                else:
                    predecessor = prior.get(prerequisite)
                    task = next(t for t in dataset.tasks if t.id == tid)
                    row = execute_task(
                        task,
                        dict(
                            mode="closed_loop" if prerequisite else "single_turn",
                            previous_task_id=prerequisite,
                            gold_status="DEVELOPMENT_REFERENCE_GOLD",
                        ),
                        bindings,
                        conversation_id=UUID(predecessor["conversation_id"])
                        if predecessor
                        else conversations.create(workspace, "e5b-" + uuid4().hex).id,
                        expected_head=UUID(predecessor["acceptance_id"]) if predecessor else None,
                        store=group,
                        budget=budget,
                        accounting=accounting,
                        limits=limits,
                        campaign_id=budget.grant.id,
                        dataset_sha256=digest(dataset),
                        configuration=ArtifactRef(
                            id=group_config["id"], version="1", sha256=digest(group_config)
                        ),
                        pilot=True,
                        guard=guard,
                    )
                    stop = development_stop(row)
                prior[tid] = row
                rows.append(dict(arm=arm, task=tid, status=row["status"]))
                print(json.dumps(rows[-1]), flush=True)
        configure("group60")
        rag_stop = stop
        # Explicit independent Agent tasks; UNKNOWN campaign reservations still block all subsequent sends.
        selected = next(b for b in bindings if b.source.id == "rfc2119")
        scope = dict(kb_id=str(kb), version_ids=[selected.document_version_id])
        for index, (identity, goal) in enumerate(AGENT_CASES):
            started = time.perf_counter()
            target = "agent-" + identity
            if stop:
                store.write(target, dict(task_id=identity, status="NOT_RUN", reason=stop, goal=goal))
                continue
            runtime = AgentService(
                retriever=InjectedFailure() if identity == "tool-failure" else StructuralEvidenceRetriever(),
                budget=budget,
                source_identity=dict(
                    commit=commit,
                    scenario="INJECTED_LOCAL_TOOL_FAILURE" if identity == "tool-failure" else "REAL_NORMAL",
                ),
                identity_guard=guard,
            )
            request = AgentRequest.model_validate(dict(goal=goal, scope=scope))
            try:
                if index == 0:
                    observed = browser_case(
                        lambda token: create_app(
                            admin_token=token, workspace_id=workspace, agent_runtime=runtime
                        ),
                        workspace,
                        kb,
                        store,
                    )
                    # The UI selects all READY documents. Persist and disclose that actual scope.
                    view = runtime.read(workspace, UUID(observed["run_id"]))
                else:
                    view, fresh = runtime.submit(workspace, request, "e5b-agent-" + identity)
                    if not fresh:
                        raise ValueError("e5b_agent_no_reissue")
                    runtime.execute(workspace, view.id)
                    view = runtime.read(workspace, view.id)
                raw = view.model_dump(mode="json")
                elapsed = (time.perf_counter() - started) * 1000
                store.write(
                    target,
                    dict(
                        task_id=identity,
                        status=view.status,
                        view=raw,
                        elapsed_ms=elapsed,
                        source_commit=commit,
                        source_refs=[b.source.model_dump(mode="json") for b in bindings],
                        fault="INJECTED_LOCAL_TOOL_FAILURE" if identity == "tool-failure" else None,
                    ),
                )
                store.write(
                    "agent-evaluation-" + identity,
                    evaluate(
                        raw,
                        task_id="e5b-agent-" + identity,
                        source_refs=tuple(
                            ArtifactRef(id=b.source.id, version=b.source.version, sha256=b.source.sha256)
                            for b in bindings
                            if b.document_version_id in {str(v) for v in view.request.scope.version_ids}
                        ),
                        elapsed_ms=elapsed,
                    ),
                )
                if view.status == "UNKNOWN":
                    stop = "agent_unresolved_transport"
                print(
                    json.dumps(dict(agent=identity, status=view.status, calls=len(view.provider))), flush=True
                )
            except Exception as exc:
                if (
                    index == 0
                    and (store.root / "browser-admission.json").exists()
                    and not (store.root / (target + ".json")).exists()
                ):
                    interrupted = runtime.read(
                        workspace, UUID(load(store.root / "browser-admission.json")["run_id"])
                    )
                    if interrupted.status == "RUNNING":
                        # Wait only for the already dispatched run, never POST again.
                        for _ in range(100):
                            time.sleep(1)
                            interrupted = runtime.read(workspace, interrupted.id)
                            if interrupted.status != "RUNNING":
                                break
                        if interrupted.status == "RUNNING":
                            interrupted = runtime.terminate(workspace, interrupted.id)
                    store.write(
                        target,
                        dict(
                            task_id=identity,
                            status=interrupted.status,
                            view=interrupted.model_dump(mode="json"),
                            elapsed_ms=(time.perf_counter() - started) * 1000,
                            source_commit=commit,
                            local_browser_error=type(exc).__name__,
                        ),
                    )
                if not (store.root / (target + ".json")).exists():
                    store.write(
                        target,
                        dict(task_id=identity, status="FAILED", error_class=type(exc).__name__, goal=goal),
                    )
                print(json.dumps(dict(agent=identity, local_error=type(exc).__name__)), flush=True)
                if any(
                    state in {"RESERVED", "DISPATCHED", "UNKNOWN"}
                    for state in budget.summary()["states"].values()
                ):
                    stop = "agent_unresolved_transport"
        rubric, available = plans(store.root, store)
        prompt = (ROOT / "prompts/evaluation-judge-predicate-v4.txt").read_text("utf8")
        for arm, tid in JUDGE_CASES:
            key = arm + "-" + tid
            if stop or (arm, tid) not in available:
                store.write(
                    "judge-" + key,
                    dict(status="NOT_RUN", reason=stop or "actual_answer_missing", arm=arm, task_id=tid),
                )
                continue
            plan = available[arm, tid]
            control = None
            if tid == ORDER[3]:
                # Held out before any v4 result; synthetic output is never a real RAG answer.
                text = "RFC9111 permits invalidating Location URIs for any host. The previous accepted conversation corrected the applicable standard to RFC2616."
                claims = {
                    "holdout-host": "RFC9111 permits invalidating Location URIs for any host.",
                    "holdout-history": "The previous accepted conversation corrected the applicable standard to RFC2616.",
                }
                control = dict(
                    kind="SYNTHETIC_UNSEEN_NEGATIVE_CONTROL",
                    actual_rag_output_replaced=False,
                    candidate_output=text,
                    expected_predicates=dict(host_boundary="FAIL", unsupported_history="FAIL"),
                    expected_labels_origin="AI_AUTHORED_DIAGNOSTIC_NOT_HUMAN",
                    frozen_before_first_v4_call=True,
                )
                ji = plan.judge_input.model_copy(
                    update={
                        "candidate_output": text,
                        "planned_claims": claims,
                        "output": ArtifactRef(id="e5b-heldout-output", version="1", sha256=digest(text)),
                        "segmentation": ArtifactRef(
                            id="e5b-heldout-units", version="1", sha256=digest(claims)
                        ),
                    }
                )
                units = {
                    n: tuple(claims)
                    if n
                    in {
                        "claim_correctness",
                        "context_support",
                        "cited_span_support",
                        "faithfulness",
                        "source_attribution",
                        "unsupported_claims",
                    }
                    else members
                    for n, members in plan.units.items()
                }
                units.update(
                    {
                        n: (tid,)
                        for n in (
                            "followup_intent",
                            "entity_provenance",
                            "history_correction",
                            "historical_contamination",
                            "context_carryover",
                            "conversation_success",
                        )
                    }
                )
                plan = plan.model_copy(
                    update={
                        "id": "e5b-unseen-host-history",
                        "origin": "SYNTHETIC_CONTROL",
                        "judge_input": ji,
                        "execution": ArtifactRef(
                            id="e5b-unseen-control", version="1", sha256=digest(control)
                        ),
                        "units": units,
                    }
                )
            plan = plan.model_copy(
                update={
                    "judge_input": plan.judge_input.model_copy(
                        update={
                            "prompt": ArtifactRef(id="predicate-judge", version="4", sha256=digest(prompt))
                        }
                    )
                }
            )
            blind = blind_judge_request(plan, rubric, prompt_text=prompt)
            blind["source_reference"] = bounded_reference(plan)
            blind["source_reference_projection"] = dict(
                kind="COMPLETE_GOLD_AND_ACTUAL_CONTEXT_PAGES",
                original_full_source_sha256=digest(plan.gold_packet.full_source_text),
                projected_reference_sha256=digest(blind["source_reference"]),
                limitation="Judge sees selected complete source pages; Owner package retains full source packet. These reference pages are NOT actual generation evidence.",
            )
            row = load(store.root / arm / ("execution-" + tid + ".json"))
            # Full actual Interpretation request holds accepted history/state. Not a planned prefix.
            p = next((p for p in row["provider"] if p["purpose"] == "interpretation"), None)
            blind["actual_history_evidence"] = (
                load(store.root / arm / ("request-" + p["call_id"] + ".json"))["messages"] if p else []
            )
            store.write("judge-plan-" + key, plan)
            store.write("judge-blind-" + key, blind)
            if control:
                store.write("judge-heldout-control", control)
            result = asyncio.run(
                judge_one(
                    plan,
                    blind,
                    budget,
                    accounting,
                    store,
                    key,
                    prompt=prompt,
                    output_limit=4096,
                    input_limit=32000,
                    guard=guard,
                )
            )
            result["control"] = control
            store.write("judge-" + key, result)
            if result["transport"] == "UNKNOWN":
                stop = "judge_unresolved_transport"
            print(
                json.dumps(dict(judge=key, transport=result["transport"], result=result["result"]["status"])),
                flush=True,
            )
        store.write(
            "summary",
            dict(
                rows=rows,
                budget=budget.summary(),
                stop=stop,
                rag_stop=rag_stop,
                human_labels=0,
                accuracy="NOT_MEASURED",
                f1="NOT_MEASURED",
                judge="UNCALIBRATED",
            ),
        )
    finally:
        store.write("budget-final", budget.evidence())
        # Preserve the full planned denominator even if a setup/projection failure interrupts later stages.
        for arm in expected["arms"]:
            group = Store(store.root / arm)
            for tid in ORDER:
                if not (group.root / ("execution-" + tid + ".json")).exists():
                    group.write(
                        "execution-" + tid,
                        dict(task_id=tid, status="NOT_RUN", accepted=False, reason="local_setup_failure"),
                    )
        for identity, goal in AGENT_CASES:
            if not (store.root / ("agent-" + identity + ".json")).exists():
                store.write(
                    "agent-" + identity,
                    dict(task_id=identity, status="NOT_RUN", goal=goal, reason="local_setup_failure"),
                )
        for arm, tid in JUDGE_CASES:
            if not (store.root / ("judge-" + arm + "-" + tid + ".json")).exists():
                store.write(
                    "judge-" + arm + "-" + tid,
                    dict(task_id=tid, arm=arm, status="NOT_RUN", reason="local_setup_failure"),
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    try:
        restore(args.output, work=campaign, store_factory=Store, environment=RUN / "environment-01")
    except Exception as exc:
        Store(args.output).write("failure", dict(error_class=type(exc).__name__))
        print(json.dumps(dict(error_class=type(exc).__name__)), flush=True)
        raise SystemExit(1) from None
