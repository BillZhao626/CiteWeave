"""One never-sent Judge slot and provider-free replay; no new RAG/Agent admissions."""

import argparse
import hashlib
import json
import secrets
import socket
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import uvicorn
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from evaluation_e5_restore import run as restore
from evaluation_e5b import ORDER, RUN, Store, configure, manifest
from evaluation_e5b_live import AGENT_CASES, InjectedFailure, execute_judges

from citeweave.agent_contract import AgentRequest, AgentView
from citeweave.agent_runtime import run_loop
from citeweave.agent_tools import ReadOnlyTools
from citeweave.api import create_app
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversations import _scope
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.agent_live import evaluate, verify_trace
from citeweave.evaluation.foundation.contracts import Rubric, digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.hybrid import ReviewPlan
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.live_observation import RecordingGateway
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT

PARENTS = (RUN / "attempt-01", RUN / "continuation-02")


class NextDecisionNotDispatched(Exception):
    pass


def archived_browser(bindings, store):
    """Real product UI and authorized API, file-frozen actual PG readbacks, no admission."""
    from fastapi import HTTPException

    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    views = {
        case: AgentView.model_validate(load(PARENTS[1] / ("agent-" + case + ".json"))["view"])
        for case, _ in AGENT_CASES
    }

    class RecordedReadback:
        def read(self, requested_workspace, identity):
            if requested_workspace != workspace:
                raise HTTPException(404, "archived_run_not_found")
            view = next((v for v in views.values() if v.id == identity), None)
            if view is None:
                raise HTTPException(404, "archived_run_not_found")
            with transaction() as db:
                require_owned_database(db.connection())
                _scope(db, workspace, view.request.scope)
            return view

        def submit(self, *args):
            raise HTTPException(503, "archived_readback_only_no_admission")

    token = secrets.token_urlsafe(36)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app = create_app(admin_token=token, workspace_id=workspace, agent_runtime=RecordedReadback())
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    private = store.root / "readonly-browser-private.json"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        if not server.started:
            raise ValueError("e5b_readonly_browser_server_failed")
        private.write_text(
            json.dumps(
                dict(
                    base=f"http://127.0.0.1:{port}",
                    token=token,
                    kb_id=str(kb),
                    output=str(store.root),
                    runs=[
                        dict(
                            case=case,
                            id=str(v.id),
                            goal=v.request.goal,
                            status=v.status,
                            error_code=v.error_code,
                            final_answer=v.final_answer,
                        )
                        for case, v in views.items()
                    ],
                )
            ),
            "utf8",
        )
        result = subprocess.run(
            ["node", str(ROOT / "scripts/evaluation_e5b_browser_read.cjs"), str(private)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=100,
        )
        store.write(
            "provider-free-browser-process",
            dict(
                returncode=result.returncode,
                stdout=result.stdout.decode("utf8", errors="replace"),
                stderr=result.stderr.decode("utf8", errors="replace"),
            ),
        )
        if result.returncode:
            raise ValueError("e5b_archived_readback_browser_failed")
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        private.unlink(missing_ok=True)


def recorded_proposal_replays(bindings, store, *, repair_original_evaluation=True):
    """Execute exact known model proposals locally; never fabricate a final model answer."""
    configure("group60")
    workspace = UUID(bindings[0].workspace_id)
    summary = []
    for case, _ in AGENT_CASES:
        old = load(PARENTS[1] / ("agent-" + case + ".json"))
        view = verify_trace(old["view"])
        response = next(e["response"] for e in view.trace if e["kind"] == "model_response")
        tools = ReadOnlyTools(
            workspace,
            view.request.scope,
            InjectedFailure()
            if case == "tool-failure"
            else StructuralEvidenceRetriever(model=RecordingGateway()),
        )
        events, next_messages = [], []

        def decide(body, step):
            if step == 0:
                if body != next(e["body"] for e in view.trace if e["kind"] == "model_request"):
                    raise ValueError("e5b_recorded_first_request_changed")
                return response
            next_messages.append(body["messages"])
            raise NextDecisionNotDispatched()

        outcome = None
        try:
            outcome = run_loop(AgentRequest.model_validate(view.request), tools, decide, events.append)
        except NextDecisionNotDispatched:
            pass
        results = [e["result"] for e in events if e["kind"] == "tool_result"]
        expected = "DENIED" if case == "unauthorized" else "ERROR" if case == "tool-failure" else "OK"
        expected_observed = (
            case == "direct" or bool(results) and all(r["status"] == expected for r in results)
        )
        supplement = []
        if case == "multi" and results and results[0]["status"] == "OK" and results[0]["data"]["evidence"]:
            first = results[0]["data"]["evidence"][0]
            for name, args in (
                ("get_document_metadata", dict(document_version_id=first["document_version_id"])),
                (
                    "read_evidence_span",
                    dict(document_version_id=first["document_version_id"], evidence_id=first["evidence_id"]),
                ),
            ):
                result = tools.execute(
                    dict(id="offline-" + name, function=dict(name=name, arguments=json.dumps(args)))
                )
                supplement.append(result.model_dump(mode="json"))
        row = dict(
            kind="RECORDED_NATIVE_RESPONSE_PROVIDER_FREE_TOOL_REPLAY",
            source_execution_sha256=digest(old),
            original_status=view.status,
            actual_original_provider_response=response,
            original_execution_not_regraded=True,
            expected_tool_status_observed=expected_observed,
            provider_calls=0,
            new_actual_agent_tasks=0,
            events=events,
            next_decision_messages_not_sent=next_messages,
            local_loop_outcome=outcome.__dict__ if outcome else "STOPPED_BEFORE_ANY_NEW_MODEL_DECISION",
            supplemental_tools=supplement,
            supplemental_proposals_origin="AI_AUTHORED_OFFLINE_NOT_NATIVE_MODEL",
            final_answer_quality="NOT_MEASURED",
        )
        store.write("provider-free-native-proposal-" + case, row)
        summary.append(
            dict(
                case=case,
                tool_statuses=[r["status"] for r in results],
                supplemental=[s["status"] for s in supplement],
            )
        )
        # The original browser assertion failed after its native terminal read.
        # A separate derivative evaluation binds that unmodified saved view.
        if case == "single" and repair_original_evaluation:
            refs = tuple(b.source for b in bindings)
            from citeweave.evaluation.foundation.contracts import ArtifactRef

            Store(PARENTS[1]).write(
                "agent-evaluation-single",
                evaluate(
                    old["view"],
                    task_id="e5b-agent-single",
                    source_refs=tuple(ArtifactRef(id=r.id, version=r.version, sha256=r.sha256) for r in refs),
                    elapsed_ms=old["elapsed_ms"],
                ),
            )
    store.write(
        "provider-free-native-replay-summary", dict(provider_calls=0, new_agent_tasks=0, rows=summary)
    )


def complete_unrun(dataset, bindings, store, owner, external):
    migrate()
    previous, summaries = [], []
    for root in PARENTS:
        budget = CampaignBudget(root / "budget", CampaignGrant.model_validate(load(root / "grant.json")))
        summary = budget.summary()
        if any(v != "COMPLETED" for v in summary["states"].values()):
            raise ValueError("e5b_unresolved_parent_no_dispatch")
        previous.append(budget)
        summaries.append(summary)
    if [s["reserved_calls"] for s in summaries] != [14, 7] or summaries[1]["judge_calls"] != 1:
        raise ValueError("e5b_exact_completed_parent_required")
    tid = ORDER[3]
    if load(PARENTS[1] / ("judge-candidate-" + tid + ".json"))["status"] != "NOT_RUN":
        raise ValueError("e5b_only_never_sent_judge_slot")
    gates = load(ROOT / ".runtime/evaluation/e3/e5b-final-gates-01/gates.json")
    if len(gates["results"]) != 9 or not all(r["passed"] for r in gates["results"]):
        raise ValueError("e5b_all_nine_final_gates_required")
    if (
        digest([b.model_dump(mode="json") for b in bindings])
        != load(PARENTS[1] / "restore-verified.json")["binding_sha256"]
    ):
        raise ValueError("e5b_exact_restored_bindings_required")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with httpx.Client(trust_env=False, timeout=20) as client:
        response = client.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
        store.bytes("official-price.html", response.content)
    plan = dict(
        source_commit=commit,
        parent_accounting_sha256=[digest(b.evidence()) for b in previous],
        parent_summaries=summaries,
        rag_remaining=0,
        agent_remaining=0,
        judge_slots=[dict(arm="candidate", task_id=tid, original_status="NOT_RUN")],
        provider_requests_max=1,
        browser_read_script_sha256=hashlib.sha256(
            (ROOT / "scripts/evaluation_e5b_browser_read.cjs").read_bytes()
        ).hexdigest(),
        source_change="Correct segmentation digest to include existing aspects; no completed request retry",
        price=price,
    )
    store.write("completion-plan", plan)
    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=commit,
            profile="CONTROLLED_PRODUCT_E0",
            adapter="conversation-public-api-v1",
            fixture_sha256=digest(plan),
            dataset_sha256=digest(dataset),
            rubric_sha256=digest(manifest()["preregistration_gold"]),
            configuration_sha256=digest(plan),
            frontend_used=True,
        ),
    )
    store.write("certificate", certificate)
    risk = sum(Decimal(s["reserved_yuan"]) for s in summaries)
    budget = CampaignBudget(
        store.root / "budget",
        CampaignGrant(
            id="e5b-heldout-" + uuid4().hex,
            manifest_sha256=digest(plan),
            journal_directory=store.root / "budget",
            owned_database=owner.name,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            rag_calls=1,
            judge_calls=1,
            pilot_calls=1,
            input_tokens=32000,
            output_tokens=4096,
            max_yuan=min(Decimal(5) - risk, Decimal(1)),
            judge_yuan=Decimal(1),
            pilot_yuan=Decimal(1),
        ),
    )
    store.write("grant", budget.grant)

    def guard():
        verify_identity(ROOT, certificate)
        if (
            hashlib.sha256((ROOT / "scripts/evaluation_e5b_browser_read.cjs").read_bytes()).hexdigest()
            != plan["browser_read_script_sha256"]
        ):
            raise ValueError("e5b_readonly_browser_script_changed")
        if [digest(b.evidence()) for b in previous] != plan["parent_accounting_sha256"]:
            raise ValueError("e5b_parent_accounting_changed")
        with transaction() as db:
            require_owned_database(db.connection())

    recorded_proposal_replays(bindings, store)
    try:
        archived_browser(bindings, store)
    except Exception as exc:
        store.write(
            "provider-free-browser-failure",
            dict(error_class=type(exc).__name__, new_admissions=0, provider_calls=0),
        )
    rubric = Rubric.model_validate(manifest()["preregistration_gold"])
    prepared_plan = ReviewPlan.model_validate(load(PARENTS[1] / ("plan-candidate-" + tid + ".json")))
    actual = load(PARENTS[0] / "candidate" / ("execution-" + tid + ".json"))
    if prepared_plan.judge_input.output.sha256 != digest(actual["readback"]["accepted"]["result"]["text"]):
        raise ValueError("e5b_heldout_parent_output_binding")
    try:
        execute_judges(
            PARENTS[0],
            store,
            budget,
            DeepSeekAccounting(ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"),
            guard,
            judge_cases=(("candidate", tid),),
            prepared=(rubric, {("candidate", tid): prepared_plan}),
        )
    finally:
        store.write("budget-final", budget.evidence())
        summary = budget.summary()
        store.write(
            "summary",
            dict(
                parent_summaries=summaries,
                current=summary,
                cumulative_requests=21 + summary["reserved_calls"],
                cumulative_reserved_yuan=str(risk + Decimal(summary["reserved_yuan"])),
                human_labels=0,
                judge="UNCALIBRATED",
                rag_redispatched=0,
                new_agent_tasks=0,
                actual_bill="UNAVAILABLE",
            ),
        )


if __name__ == "__main__":
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        restore(
            args.output,
            work=complete_unrun,
            store_factory=Store,
            environment=RUN / "environment-01",
            restore_timeout=30,
        )
    except Exception as exc:
        Store(args.output).write("failure", dict(error_class=type(exc).__name__))
        print(json.dumps(dict(error_class=type(exc).__name__)), flush=True)
        raise SystemExit(1) from None
