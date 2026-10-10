"""Actual product routes / ProductionRuntime / isolated PG, synthetic HTTP/model.

CW_RUN_INTEGRATION=1 enables the existing UUID-database fixture. Its URL must be
local. It creates and drops only cw_conversation_test_<uuid>; no configured
application database is migrated. FakeModel and MockTransport prevent external
index/model/provider requests. Synthetic accounting is explicitly not token or
real-model quality evidence.
"""

import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import httpx
from conversation_evidence_fixtures import FakeModel
from pydantic import SecretStr
from sqlalchemy import select
from test_conversation_api import client
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import SyntheticAccounting, policy
from test_conversation_runtime_postgres import evidence_case as evidence_case
from test_runtime_reliability_postgres import counts, production

from citeweave import conversations as core
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_models import ConversationRunRow as Run
from citeweave.conversation_public import TurnSubmit
from citeweave.conversation_runtime import ProductionRuntime
from citeweave.db import transaction
from citeweave.domain import ProviderPhaseRow
from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Dataset,
    Experiment,
    Gold,
    Hypothesis,
    PlannedExecution,
    Rubric,
    Source,
    Task,
    digest,
)
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity
from citeweave.evaluation.foundation.metrics import default_registry
from citeweave.evaluation.foundation.preflight import metric_reference, preflight
from citeweave.evaluation.foundation.reporting import ArtifactStore, aggregate
from citeweave.evaluation.foundation.runner import (
    ControlledProductContext,
    ConversationRunner,
    ProductScopeBinding,
    outcome_to_receipt,
)
from citeweave.llm import DeepSeekProvider
from citeweave.provider_accounting import request_hash
from citeweave.settings import ROOT, settings


def public_request(sample):
    return TurnSubmit.model_validate(sample[2].model_dump(mode="json", exclude={"profile"}))


def prepare_controlled(case, runtime, scenario):
    """Freeze this fixture's actual source/task/scope/policy before dispatch."""
    sample, material = case
    source = Source(
        id="original-damaged-message",
        family="original-synthetic-runtime",
        version=str(material.version),
        sha256=digest(material.atom.text),
        license="MIT-original",
        domain="original-synthetic",
        structure="one-original-pdf-bbox-span",
        provenance="Original synthetic fixture text; source hash identifies this text, not a real PDF.",
    )
    task = Task(
        id=scenario,
        family_id="original-synthetic-runtime",
        split="Diagnostic",
        question=sample[2].question,
        source_ids=(source.id,),
        source_groups=(source.family,),
        correlation_keys=("same-original-synthetic-span",),
    )
    scope = ProductScopeBinding(
        task_id=task.id,
        workspace_id=sample[0],
        kb_id=sample[2].scope.kb_id,
        source_versions={source.id: material.version},
    )
    scope.resolve(task, public_request(sample), sample[0])
    dataset = Dataset(
        id="e0-product-" + scenario,
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license="MIT-original",
        provenance="Original fixture diagnostics; not semantic/generalization Gold.",
        sources=(source,),
        tasks=(task,),
    )
    gold = (
        Gold(
            id="e0-product-gold-" + scenario,
            version="1",
            task_id=task.id,
            status="PROVISIONAL",
            required_aspects=("Original damaged-message behavior",),
        ),
    )
    fixture_sources = (
        "tests/test_evaluation_foundation_postgres.py",
        "tests/conversation_evidence_fixtures.py",
        "tests/test_conversation_api.py",
        "tests/test_conversation_postgres.py",
        "tests/test_conversation_evidence_postgres.py",
        "tests/test_conversation_runtime_postgres.py",
        "tests/test_runtime_reliability_postgres.py",
    )
    fixture = {
        "profile": "original-synthetic-only",
        "scenario": scenario,
        "model": "FakeModel",
        "transport": "httpx.MockTransport",
        "accounting": "SyntheticAccounting",
        "files": {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in fixture_sources},
    }
    configuration = {
        "scenario": scenario,
        "provider_authorization": "NONE",
        "paid_calls": 0,
        "policy": runtime.policy.model_dump(mode="json"),
        "source_mapping": scope.model_dump(mode="json"),
        "readback_attempts": 2,
    }
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    binding = CertificationBinding(
        release_commit=head,
        fixture_sha256=digest(fixture),
        dataset_sha256=digest(dataset),
        rubric_sha256="0" * 64,
        configuration_sha256=digest(configuration),
    )
    registry = default_registry()
    identity = capture_identity(ROOT, binding)
    metric = metric_reference(registry, "necessary_evidence_recall", "1", identity)
    rubric = Rubric(
        id="e0-product-rubric",
        version="1",
        metric_refs=(metric,),
        critical_errors=("scope_or_version_mismatch", "false_acceptance"),
        review_policy="Mechanical product boundary test; semantic quality remains NOT_ASSESSED.",
    )
    identity = capture_identity(ROOT, binding.model_copy(update={"rubric_sha256": digest(rubric)}))
    experiment = Experiment(
        id="e0-product-" + scenario,
        dataset=ArtifactRef(id=dataset.id, version=dataset.version, sha256=digest(dataset)),
        gold=tuple(ArtifactRef(id=g.id, version=g.version, sha256=digest(g)) for g in gold),
        rubric=ArtifactRef(id=rubric.id, version=rubric.version, sha256=digest(rubric)),
        metric_plan=(metric,),
        certificate_sha256=identity.identity_sha256,
        hypothesis=Hypothesis(
            observation="Durable product boundary must survive controlled faults",
            observation_refs=("original E0 PostgreSQL fixture",),
            prediction="Preserve exact Run/Acceptance and terminal status",
            falsifier="False success, wrong scope, repeated model dispatch or missing plan",
            controls=("same original synthetic span",),
            primary_metrics=(metric.id,),
            hard_constraints=("no real inference or provider",),
            acceptance="Exact durable readback plus scenario assertions",
            failure="Any scenario assertion fails",
            stop="One bounded synthetic execution",
        ),
        arms={"controlled": {"scenario": scenario}},
        planned=(
            PlannedExecution(
                execution_id=scenario + "-1",
                task_id=task.id,
                family_id=task.family_id,
                arm_id="controlled",
                repeat=1,
                mode="single_turn",
            ),
        ),
        execution_kind="CONTROLLED_PRODUCT",
        uncertainty="One synthetic scenario; no semantic quality claim",
    )
    preflight(ROOT, experiment, dataset, gold, rubric, identity, configuration, fixture)
    return dict(
        experiment=experiment,
        dataset=dataset,
        gold=gold,
        rubric=rubric,
        identity=identity,
        configuration=configuration,
        fixture=fixture,
        task=task,
        scope=scope,
    )


def record_controlled(prepared, outcome, sample):
    """Verify exact input/source mapping and export append-only execution files."""
    preflight(
        ROOT,
        prepared["experiment"],
        prepared["dataset"],
        prepared["gold"],
        prepared["rubric"],
        prepared["identity"],
        prepared["configuration"],
        prepared["fixture"],
    )
    versions = prepared["scope"].resolve(prepared["task"], public_request(sample), sample[0])
    experiment = prepared["experiment"]
    receipt = outcome_to_receipt(
        experiment,
        experiment.planned[0],
        outcome,
        {"public_readback": digest(outcome)},
        task=prepared["task"],
        expected=public_request(sample),
        allowed_version_ids=versions,
    )
    assert (
        receipt.status == outcome.status
        and receipt.certificate_sha256 == prepared["identity"].identity_sha256
    )
    assert receipt.input_tokens is None and receipt.provider_calls == 0 and receipt.estimated_cost is None
    selected = os.getenv("CW_E0_RECEIPT_DIR")
    if not selected:
        return receipt
    root = Path(selected).resolve()
    if not root.is_relative_to((ROOT / ".runtime").resolve()):
        raise ValueError("controlled_receipts_must_stay_in_project_runtime")
    store = ArtifactStore(root / ("execution-" + str(outcome.run.id)))
    for kind, value in (
        ("dataset", prepared["dataset"]),
        ("gold", prepared["gold"][0]),
        ("rubric", prepared["rubric"]),
        ("certificate", prepared["identity"]),
        ("experiment", experiment),
        ("configuration", prepared["configuration"]),
        ("fixture", prepared["fixture"]),
        ("source-mapping", prepared["scope"]),
        ("product-readback", outcome),
        ("execution-receipt", receipt),
        ("report", aggregate(experiment, (receipt,), ())),
    ):
        store.write(kind, "original-synthetic", value)
    return receipt


def attest(api, prepared):
    api.app.state.evaluation_controlled_context = ControlledProductContext(
        fixture_sha256=prepared["identity"].binding.fixture_sha256,
        configuration_sha256=prepared["identity"].binding.configuration_sha256,
    )
    return api


def test_two_phase_controlled_product_runner_preserves_acceptance_and_ledger(evidence_case, monkeypatch):
    sample, fixture = evidence_case
    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-never-sent"))
    calls = []

    def transport(request):
        body = json.loads(request.content)
        with transaction() as db:
            phase = db.scalar(
                select(ProviderPhaseRow)
                .join(Run, Run.id == ProviderPhaseRow.conversation_run_id)
                .where(Run.conversation_id == sample[1], ProviderPhaseRow.state == "DISPATCHED")
            )
            assert phase is not None and phase.request_hash == request_hash(body)
        calls.append(body)
        text = (
            json.dumps(
                {
                    "topic_relation": "continue",
                    "dependency": "none",
                    "relevant_sources": [],
                    "facts": [
                        {
                            "kind": "topic",
                            "value": sample[2].question,
                            "origin": {"type": "current", "occurrence": 0},
                        }
                    ],
                }
            )
            if len(calls) == 1
            else fixture.atom.text + " [E1]"
        )
        chunks = [
            dict(choices=[dict(delta={"content": text}, finish_reason="stop")]),
            dict(choices=[], usage={"prompt_tokens": 73, "completion_tokens": 20}),
        ]
        return httpx.Response(
            200, text="".join("data: " + json.dumps(c) + "\n\n" for c in chunks) + "data: [DONE]\n\n"
        )

    runtime = ProductionRuntime(
        policy(sample, draft=False),
        SyntheticAccounting(),
        model=FakeModel(),
        provider_factory=lambda: DeepSeekProvider(
            transport=httpx.MockTransport(transport), circuit=SimpleNamespace(change=lambda *args: None)
        ),
    )
    runtime.retriever = StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch)
    prepared = prepare_controlled(evidence_case, runtime, "two-phase")
    runner = ConversationRunner(attest(client(sample[0], runtime), prepared), workspace_id=sample[0])
    outcome = runner.submit(sample[1], public_request(sample), "evaluation-controlled")
    assert outcome.status == "ACCEPTED" and len(calls) == 2
    assert outcome.result.result.citations == (fixture.citation,)
    assert outcome.trace.semantic_support == "NOT_ASSESSED"
    record_controlled(prepared, outcome, sample)
    assert counts(sample) == (1, 1, 2, 1)
    with transaction() as db:
        phases = list(
            db.scalars(select(ProviderPhaseRow).where(ProviderPhaseRow.conversation_run_id == outcome.run.id))
        )
        assert {phase.phase for phase in phases} == {"interpretation", "generation"}
        assert all(phase.state == "COMPLETED" and phase.transport_attempt == 1 for phase in phases)
    replay = runner.submit(sample[1], public_request(sample), "evaluation-controlled")
    assert replay.run == outcome.run and replay.result == outcome.result
    assert len(calls) == 2 and counts(sample) == (1, 1, 2, 1)


def test_unknown_submit_is_unavailable_until_explicit_known_run_readback(evidence_case, monkeypatch):
    sample, _ = evidence_case
    api, runtime, calls = production(evidence_case, monkeypatch, handler=lambda *args: httpx.Response(503))
    prepared = prepare_controlled(evidence_case, runtime, "provider-unknown")
    runner = ConversationRunner(attest(api, prepared), workspace_id=sample[0])
    submitted = runner.submit(sample[1], public_request(sample), "evaluation-unknown")
    assert submitted.status == "UNAVAILABLE" and submitted.result is None
    # Test oracle resolves the identity from PG. The production runner never
    # guesses a newest Run or repeats an uncertain POST to discover it.
    durable = core.read_run(sample[0], sample[1], "evaluation-unknown").run
    outcome = runner.readback(sample[1], durable.id, public_request(sample))
    assert outcome.status == "UNKNOWN" and outcome.result is None
    assert outcome.trace.metadata_availability == "no_accepted_bundle"
    record_controlled(prepared, outcome, sample)
    assert counts(sample) == (1, 1, 1, 0) and len(calls) == 1
    assert runner.readback(sample[1], durable.id, public_request(sample)).status == "UNKNOWN"
    assert len(calls) == 1


def test_lost_receipt_after_commit_recovers_only_by_get(evidence_case, monkeypatch):
    sample, _ = evidence_case
    api, runtime, calls = production(evidence_case, monkeypatch)
    execute = runtime.execute

    def lose(workspace, run):
        execute(workspace, run)
        raise RuntimeError("synthetic lost HTTP receipt after durable commit")

    monkeypatch.setattr(runtime, "execute", lose)
    prepared = prepare_controlled(evidence_case, runtime, "lost-acceptance-receipt")
    runner = ConversationRunner(attest(api, prepared), workspace_id=sample[0])
    submitted = runner.submit(sample[1], public_request(sample), "evaluation-lost")
    assert submitted.status == "UNAVAILABLE" and len(calls) == 1
    durable = core.read_run(sample[0], sample[1], "evaluation-lost").run
    readback = runner.readback(sample[1], durable.id, public_request(sample))
    assert readback.status == "ACCEPTED" and readback.result.acceptance_id == readback.trace.acceptance_id
    record_controlled(prepared, readback, sample)
    assert counts(sample) == (1, 1, 1, 1) and len(calls) == 1
