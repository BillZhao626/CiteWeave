"""Distinct E5-B isolated snapshot diagnostics and bounded paired execution."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from uuid import UUID

from evaluation_e4bc import load
from evaluation_e5_dev import RUN as E5
from evaluation_e5_restore import run as restore

from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import migrate
from citeweave.evaluation.foundation.component_observation import observe_components
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.e2_runtime import ReceiptStore, observe_retrieval
from citeweave.evaluation.foundation.live_observation import RecordingGateway
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver
from citeweave.settings import ROOT, settings

RUN = ROOT / ".runtime/evaluation/e5b/session-20261011"
ORDER = (
    "e2-normative-must",
    "e2-normative-must-followup",
    "e2-source-ownership",
    "e2-version-invalidation-boundary",
)
POLICIES = ("pool20", "pool60", "line60", "paragraph60", "group60")


class Store(ReceiptStore):
    def __init__(self, root):
        root = Path(root).resolve()
        if not root.is_relative_to((ROOT / ".runtime/evaluation/e5b").resolve()) or any(
            p.is_symlink() or p.is_junction() for p in (root, *root.parents)
        ):
            raise ValueError("e5b_ignored_output_required")
        self.root = root
        root.mkdir(parents=True, exist_ok=True)


def configure(policy):
    settings().structural_rerank_pool_size = 20 if policy == "pool20" else 60
    settings().structural_fallback_line_continuation = policy == "line60"
    settings().structural_fallback_paragraph_completion = policy in {"paragraph60", "group60"}
    settings().structural_paragraph_budget_order = policy == "group60"
    settings().interpretation_contract = "relevance-v3"
    settings().refusal_protocol = "terminal-optional-v2"
    settings().telecom_answer_prompt = "answer-telecom-v1"


def manifest():
    old = load(E5 / "preregistration.json")
    dataset = Dataset.model_validate(old["dataset"])
    return dict(
        id="e5b-a0-20261011",
        version="2",
        baseline="b03cdf5c1b2d3518608395e6b140fbdd7fcdcabc",
        dataset=dataset.model_copy(
            update={"id": "e5b-paired", "tasks": tuple(t for t in dataset.tasks if t.id in ORDER)}
        ).model_dump(mode="json"),
        order=ORDER,
        arms={"baseline": "paragraph60", "candidate": "group60"},
        shared_interpretation="relevance-v3",
        shared_answer_prompt="answer-telecom-v1",
        variable="physical_group_seed_density_then_addition_budget_order",
        gold="DEVELOPMENT_REFERENCE_GOLD",
        preregistration_gold=load(E5 / "projection-after-01/rubric.json"),
        limits=dict(
            total_cny=5,
            rag_turns=8,
            agent_tasks=6,
            judge_requests=4,
            physical_requests=44,
            rag_physical_requests=16,
            agent_physical_requests=24,
            input_tokens_per_phase=12000,
            generation_output_tokens=4096,
            interpretation_output_tokens=2048,
            agent_input_tokens=32000,
            agent_output_tokens=1024,
        ),
        no_retry=True,
        no_historical_unknown_dispatch=True,
        human_labels=0,
        judge="UNCALIBRATED",
        model_alias="deepseek-flash",
        model_weights="PROVIDER_ALIAS_UNPINNABLE",
        stochasticity="No deterministic replay guarantee; history outputs may diverge between closed-loop arms",
        actual_history_comparability="Report exact per-turn histories; do not assert identical history if predecessor differs",
        judge_prompt="predicate-v4, at most four calls, 32000 input/4096 output each; three actual answers plus one declared unseen host/history synthetic negative control built from the version task",
        agent_plan="single search; search+metadata+read; no-tool capabilities; no-evidence; unauthorized version; injected local search failure",
        browser_script_sha256=hashlib.sha256(
            (ROOT / "scripts/evaluation_e5b_browser.cjs").read_bytes()
        ).hexdigest(),
    )


def controls(dataset):
    task = {t.id: t for t in dataset.tasks}
    return tuple(
        task[base].model_copy(update={"id": identity, "question": question})
        for identity, base, question in (
            (
                "reverse-should-not",
                "e2-normative-must",
                "In RFC2119, when may SHOULD NOT or NOT RECOMMENDED behavior be acceptable, and what must be weighed?",
            ),
            ("reverse-must-not", "e2-normative-must", "In RFC2119, what do MUST NOT and SHALL NOT mean?"),
            (
                "http-host",
                "e2-version-invalidation-boundary",
                "According to RFC2616 section 13.9, what host condition limits invalidation of Location and Content-Location URIs?",
            ),
            (
                "http-headers",
                "e2-combine-partials",
                "In RFC9111, when combining stored responses, how MUST a cache update their header fields?",
            ),
        )
    )


def probes(dataset, bindings, store, owner, external):
    migrate()  # only the UUID/OID/marker-owned restored DB; snapshot unchanged
    dataset = dataset.model_copy(update={"tasks": dataset.tasks + controls(dataset)})
    store.write("diagnostic-dataset", dataset)
    config_ref = ArtifactRef(id="e5b-provider-free-config", version="1", sha256=digest(manifest()))
    for task in dataset.tasks:
        selected = [b for b in bindings if b.source.id in task.source_ids]
        workspace, kb = UUID(selected[0].workspace_id), UUID(selected[0].kb_id)
        resolver = EvidenceResolver(selected, workspace_id=workspace, kb_id=kb)
        scope = Scope(kb_id=kb, version_ids=tuple(UUID(b.document_version_id) for b in selected))
        for policy in POLICIES:
            configure(policy)
            model, observations = RecordingGateway(), []
            retriever = StructuralEvidenceRetriever(model=model)
            started = time.perf_counter()
            try:
                with observe_retrieval(observations):
                    material = retriever.retrieve(workspace, scope, task.question)
            except Exception as exc:
                store.write(
                    "probe-" + policy + "-" + task.id,
                    dict(
                        task_id=task.id,
                        question=task.question,
                        policy=policy,
                        status="FAILED",
                        error_class=type(exc).__name__,
                        provider_calls=0,
                    ),
                )
                print(
                    json.dumps(
                        dict(task=task.id, policy=policy, status="FAILED", error_class=type(exc).__name__)
                    ),
                    flush=True,
                )
                continue
            observed = observations[0]["retriever"]
            trace = observe_components(
                observed.snapshot,
                observed.candidates,
                observed.pack,
                resolver,
                configuration=config_ref,
                trace_ref=policy + task.id,
                successful_retrieval=True,
            )
            store.write(
                "probe-" + policy + "-" + task.id,
                dict(
                    task_id=task.id,
                    question=task.question,
                    policy=policy,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    material=material.model_dump(mode="json"),
                    trace=trace.model_dump(mode="json"),
                    local_model_calls=model.observations,
                    actual_generation=False,
                    provider_calls=0,
                ),
            )
            print(
                json.dumps(dict(task=task.id, policy=policy, pack_chars=material.pack.serialized_chars)),
                flush=True,
            )


def custody():
    paths = []
    for root in (
        ROOT / ".runtime/evaluation/e2/session-20261010",
        ROOT / ".runtime/evaluation/e3/recovery-20261010",
        E5,
    ):
        paths.extend(
            p
            for p in root.rglob("*")
            if p.is_file()
            and p.suffix in {".json", ".jsonl", ".txt", ".md", ".html"}
            and p.stat().st_size < 8_000_000
            and p.name != "test-admin.json"
            and "blobs" not in p.parts
        )
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preregister", "probe"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "preregister":
        Store(RUN).write("preregistration", manifest())
        Store(RUN).write("historical-hashes", custody())
    else:
        restore(args.output, work=probes, store_factory=Store, environment=RUN / "environment-01")


if __name__ == "__main__":
    main()
