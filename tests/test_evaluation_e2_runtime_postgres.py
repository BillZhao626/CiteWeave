"""Real isolated PG Acceptance with synthetic models and mocked provider HTTP.

This verifies the E2 observation/dispatch seam, not real semantic/model quality.
"""

import json
from uuid import uuid5

import httpx
import pytest
from conversation_evidence_fixtures import FakeModel
from pydantic import SecretStr
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import SyntheticAccounting, policy
from test_evaluation_e2_runtime import response, setup

from citeweave import conversations as core
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.conversation_runtime import ProductionRuntime
from citeweave.db import transaction
from citeweave.evaluation.foundation import e2_runtime as harness
from citeweave.evaluation.foundation.component_observation import observe_components
from citeweave.evaluation.foundation.contracts import ArtifactRef, Source, Task, digest
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evidence import Block, EvidenceSpan
from citeweave.llm import DeepSeekProvider
from citeweave.provider_accounting import request_hash
from citeweave.settings import settings


@pytest.mark.parametrize("invalid_interpretation", [False, True])
def test_observed_real_interpretation_generation_and_durable_acceptance(
    evidence_case, tmp_path, monkeypatch, invalid_interpretation
):
    sample, fixture = evidence_case
    count, requests = 0, []
    # Reuse finite synthetic journal initialization; no external provider exists.
    with transaction() as db:
        database = harness.require_isolated_database(db)
    _, _, budget, store = setup(tmp_path, monkeypatch, lambda r: None, database=database)
    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-key-never-sent"))

    def handler(request):
        nonlocal count
        count += 1
        body = json.loads(request.content)
        requests.append(body)
        assert (
            budget.summary()["states"][uuid5(run.id, ("interpretation", "generation")[count - 1]).hex]
            == "DISPATCHED"
        )
        content = (
            json.dumps(dict(topic_relation="continue", dependency="none", relevant_sources=[], facts=[]))
            if count == 1
            else fixture.atom.text + " [E1]"
        )
        if invalid_interpretation:
            content = "not a structured interpretation"
        return response(content, prompt_tokens=73)

    providers = []

    def factory():
        purpose = ("interpretation", "generation")[len(providers)]
        value = harness.ObservingProvider(
            DeepSeekProvider(
                transport=httpx.MockTransport(handler),
                circuit=type("Circuit", (), {"change": lambda *args: None})(),
            ),
            budget=budget,
            store=store,
            accounting=SyntheticAccounting(),
            task_id="synthetic-task",
            call_id=uuid5(run.id, purpose).hex,
            purpose=purpose,
            pilot=True,
            guard=lambda: None,
        )
        providers.append(value)
        return value

    runtime = ProductionRuntime(
        policy(sample, draft=False), SyntheticAccounting(), model=FakeModel(), provider_factory=factory
    )
    runtime.retriever = StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch)
    run = core.admit(*sample[:2], "e2-observed-real-pg", sample[2], runtime.prepare())
    retrieval = []
    with harness.observe_retrieval(retrieval):
        if invalid_interpretation:
            with pytest.raises(CoreConflict, match="interpretation_format_schema"):
                runtime.execute(sample[0], run)
        else:
            accepted = runtime.execute(sample[0], run)
    read = core.read_run_id(*sample[:2], run.id)
    durable = harness.provider_readback(run.id, database)
    if invalid_interpretation:
        assert read.run.status == "UNKNOWN" and read.accepted is None
        assert count == 1 and retrieval == []
        # The transport response is known complete; product rejection is kept
        # separately. It is neither relabeled accepted nor blindly retried.
        assert providers[0].observation["status"] == "COMPLETED"
        assert durable["phases"][0]["state"] == "COMPLETED"
        assert set(budget.summary()["states"].values()) == {"COMPLETED"}
        return
    assert accepted == read.accepted and read.run.status == "ACCEPTED"
    assert accepted.result.answer.citations == [fixture.citation]
    assert count == 2 and len(retrieval) == 1 and retrieval[0]["completed"]
    assert all(p.observation["status"] == "COMPLETED" for p in providers)
    assert {p["phase"] for p in durable["phases"]} == {"interpretation", "generation"}
    assert {p["request_hash"] for p in durable["phases"]} == {request_hash(b) for b in requests}
    assert budget.summary()["rag_calls"] == 2
    assert "candidate_history" in json.loads(requests[0]["messages"][1]["content"])
    assert accepted.result.evidence_pack.prompt_json in requests[1]["messages"][1]["content"]
    binding = ProductEvidenceBinding(
        source=Source(
            id="original-synthetic",
            family="synthetic",
            version="1",
            sha256="0" * 64,
            license="MIT",
            domain="synthetic",
            structure="synthetic_original_atom",
            provenance="test-authored",
        ),
        workspace_id=str(sample[0]),
        kb_id=str(sample[2].scope.kb_id),
        document_id=str(fixture.document),
        document_version_id=str(fixture.version),
        canonical_sha256=fixture.binding.canonical_sha,
        parser_revision="synthetic",
        index_name=fixture.binding.index_name,
        index_identity_sha256="a" * 64,
        blocks=(Block.model_validate(fixture.atom.block),),
        spans=(EvidenceSpan.model_validate(fixture.atom.evidence),),
    )
    resolver = EvidenceResolver(
        (binding,), workspace_id=sample[0], kb_id=sample[2].scope.kb_id, require_ready=False
    )
    actual = retrieval[0]["retriever"]
    component = observe_components(
        actual.snapshot,
        actual.candidates,
        actual.pack,
        resolver,
        configuration=ArtifactRef(id="synthetic", version="1", sha256="b" * 64),
        trace_ref="synthetic",
        generation_messages=requests[1]["messages"],
        successful_retrieval=True,
    )
    assert component.generation_messages_sha256 == digest(requests[1]["messages"])
    assert next(s for s in component.stages if s.stage == "generation_context").complete
    raw = (store.root / f"request-{providers[1].call_id}.json").read_bytes()
    assert request_hash(json.loads(raw)) == providers[1].observation["request_sha256"]
    assert digest(json.loads(raw)["messages"]) == component.generation_messages_sha256
    task = Task(
        id="synthetic-task",
        family_id="synthetic-family",
        split="Development",
        question=sample[2].question,
        source_ids=(binding.source.id,),
        source_groups=("synthetic",),
        correlation_keys=("synthetic",),
    )
    configuration = ArtifactRef(id="synthetic", version="1", sha256="b" * 64)
    expected = harness.execution_identity("synthetic-campaign", budget, "c" * 64, configuration, (binding,))
    record = dict(
        **expected,
        task_id=task.id,
        family_id=task.family_id,
        task_sha256=digest(task),
        conversation_id=str(run.conversation_id),
        run_id=str(run.id),
        expected_head=None,
        status="ACCEPTED",
        accepted=True,
        acceptance_id=str(accepted.id),
        readback=read.model_dump(mode="json"),
        provider_durable=durable,
        provider=[p.observation for p in providers],
    )
    harness.validate_existing_execution(record, expected, task, sample[0], store, (binding,), budget)
    altered = dict(record, expected_head="a" * 32)
    with pytest.raises(ValueError, match="durable_conflict"):
        harness.validate_existing_execution(altered, expected, task, sample[0], store, (binding,), budget)
    # Equivalent JSON with different whitespace is not the original wire body.
    path = store.root / f"request-{providers[1].call_id}.json"
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="provider_receipt_drift"):
        harness.validate_existing_execution(record, expected, task, sample[0], store, (binding,), budget)
