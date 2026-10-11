"""Dispatch only never-admitted A0/Judge tasks with a parent-deducted finite grant."""

import argparse
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from evaluation_e5_restore import run as restore
from evaluation_e5b import RUN, Store, configure, manifest
from evaluation_e5b_live import AGENT_CASES, JUDGE_CASES, execute_agents, execute_judges

from citeweave.agent_tools import ReadOnlyTools
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.live_observation import RecordingGateway
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT

PARENT = RUN / "attempt-01"


def parent_ceiling():
    grant = CampaignGrant.model_validate(load(PARENT / "grant.json"))
    previous = CampaignBudget(PARENT / "budget", grant)
    summary = previous.summary()
    if (
        any(s != "COMPLETED" for s in summary["states"].values())
        or summary["rag_calls"] != 14
        or summary["judge_calls"] != 0
    ):
        raise ValueError("e5b_unresolved_or_unexpected_parent_no_dispatch")
    for case, _ in AGENT_CASES:
        if load(PARENT / ("agent-" + case + ".json"))["status"] != "NOT_RUN":
            raise ValueError("e5b_only_never_admitted_agent_tasks")
    for arm, tid in JUDGE_CASES:
        if load(PARENT / ("judge-" + arm + "-" + tid + ".json"))["status"] != "NOT_RUN":
            raise ValueError("e5b_only_never_sent_judge_tasks")
    return grant, previous, summary


def continue_unrun(dataset, bindings, store, owner, external):
    migrate()
    old_grant, previous, old = parent_ceiling()
    if load(PARENT / "restore-verified.json")["binding_sha256"] != digest(
        [b.model_dump(mode="json") for b in bindings]
    ):
        raise ValueError("e5b_continuation_exact_snapshot_required")
    gates = load(ROOT / ".runtime/evaluation/e3/e5b-preflight-05/gates.json")
    if not all(r["passed"] for r in gates["results"]) or len(gates["results"]) != 9:
        raise ValueError("e5b_continuation_gates_required")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with httpx.Client(trust_env=False, timeout=20) as client:
        response = client.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
        store.bytes("official-price.html", response.content)
    plan = dict(
        id="e5b-a0-unrun-continuation",
        version="1",
        parent=PARENT.relative_to(ROOT).as_posix(),
        parent_certificate=digest(load(PARENT / "certificate.json")),
        parent_grant=digest(old_grant),
        parent_budget=digest(previous.evidence()),
        parent_summary=old,
        source_commit=commit,
        price=price,
        authorized_tasks=dict(rag_remaining=0, agent=AGENT_CASES, judge=JUDGE_CASES),
        physical_requests=28,
        agent_max_decisions=4,
        max_tools=6,
        no_retries=True,
        source_change="Supply required existing local model adapter; actual RAG source/calls unchanged",
        shared_total_cny="5",
        sharing="One parent-deducted remaining ceiling; not additional authorization",
    )
    store.write("continuation-plan", plan)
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
    budget = CampaignBudget(
        store.root / "budget",
        CampaignGrant(
            id="e5b-unrun-" + uuid4().hex,
            manifest_sha256=digest(plan),
            journal_directory=store.root / "budget",
            owned_database=owner.name,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            rag_calls=24,
            judge_calls=4,
            pilot_calls=24,
            input_tokens=old_grant.input_tokens - old["reserved_input_tokens"],
            output_tokens=old_grant.output_tokens - old["reserved_output_tokens"],
            max_yuan=Decimal(5) - Decimal(old["reserved_yuan"]),
            judge_yuan=Decimal(1),
            pilot_yuan=Decimal(4) - Decimal(old["reserved_yuan"]),
        ),
    )
    store.write("grant", budget.grant)

    def guard():
        verify_identity(ROOT, certificate)
        # Any change in the immutable parent accounting invalidates this residual grant.
        if digest(previous.evidence()) != plan["parent_budget"]:
            raise ValueError("e5b_parent_accounting_changed")
        with transaction() as db:
            require_owned_database(db.connection())

    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    selected = next(b for b in bindings if b.source.id == "rfc2119")
    scope = Scope(kb_id=kb, version_ids=(UUID(selected.document_version_id),))
    # Real provider-free tool construction/execution smoke precedes all native sends.
    configure("group60")
    model = RecordingGateway()
    tools = ReadOnlyTools(workspace, scope, StructuralEvidenceRetriever(model=model))
    search = tools.execute(
        dict(
            id="offline-preflight-search",
            function=dict(
                name="search_evidence",
                arguments=json.dumps({"query": "RFC2119 MUST REQUIRED SHALL absolute requirement"}),
            ),
        )
    )
    if search.status != "OK" or not search.data["evidence"]:
        store.write("preflight-tool-failure", search)
        raise ValueError("e5b_real_tool_preflight_failed")
    evidence = search.data["evidence"][0]
    read = tools.execute(
        dict(
            id="offline-preflight-read",
            function=dict(
                name="read_evidence_span",
                arguments=json.dumps(
                    {
                        "document_version_id": selected.document_version_id,
                        "evidence_id": evidence["evidence_id"],
                    }
                ),
            ),
        )
    )
    metadata = tools.execute(
        dict(
            id="offline-preflight-metadata",
            function=dict(
                name="get_document_metadata",
                arguments=json.dumps({"document_version_id": selected.document_version_id}),
            ),
        )
    )
    if read.status != "OK" or metadata.status != "OK":
        raise ValueError("e5b_real_read_metadata_preflight_failed")
    store.write(
        "real-tools-provider-free-preflight",
        dict(
            provider_calls=0,
            search=search.model_dump(mode="json"),
            read=read.model_dump(mode="json"),
            metadata=metadata.model_dump(mode="json"),
            model_calls=model.observations,
        ),
    )
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    stop = None
    try:
        stop = execute_agents(bindings, store, budget, guard, commit, workspace, kb)
        stop = execute_judges(PARENT, store, budget, accounting, guard, stop)
    finally:
        store.write("budget-final", budget.evidence())
        current = budget.summary()
        store.write(
            "summary",
            dict(
                parent=old,
                current=current,
                cumulative_reserved_yuan=str(
                    Decimal(old["reserved_yuan"]) + Decimal(current["reserved_yuan"])
                ),
                cumulative_requests=old["reserved_calls"] + current["reserved_calls"],
                stop=stop,
                human_labels=0,
                judge="UNCALIBRATED",
                rag_redispatched=0,
            ),
        )
        for identity, goal in AGENT_CASES:
            if not (store.root / ("agent-" + identity + ".json")).exists():
                store.write(
                    "agent-" + identity,
                    dict(task_id=identity, goal=goal, status="NOT_RUN", reason="local_setup_failure"),
                )
        for arm, tid in JUDGE_CASES:
            if not (store.root / ("judge-" + arm + "-" + tid + ".json")).exists():
                store.write(
                    "judge-" + arm + "-" + tid,
                    dict(task_id=tid, arm=arm, status="NOT_RUN", reason="local_setup_failure"),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    try:
        restore(
            args.output,
            work=continue_unrun,
            store_factory=Store,
            environment=RUN / "environment-01",
            restore_timeout=30,
        )
    except Exception as exc:
        Store(args.output).write("failure", dict(error_class=type(exc).__name__))
        print(json.dumps(dict(error_class=type(exc).__name__)), flush=True)
        raise SystemExit(1) from None
