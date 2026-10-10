"""Opt-in public PDFs through REAL product ingestion, PG, E5/BGE and Qdrant.

The PG fixture owns a UUID DB; this test creates/deletes only its own external
collections. No provider, broker, paid Judge or synthetic READY metadata.
CW_E1B_OUTPUT must select a new ignored directory before running.
"""

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from conversation_evidence_fixtures import require_isolated_database
from qdrant_client import QdrantClient
from sqlalchemy import select
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark

from citeweave import catalog, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.conversation_runtime import generation_messages
from citeweave.db import transaction
from citeweave.document_profiles import PARSER_REVISION
from citeweave.domain import IndexRow, IngestionJobRow, RetrievalChildRow, VersionRow
from citeweave.embeddings import E5
from citeweave.evaluation.foundation.component_observation import observe_components, retrieve_observed
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.coverage import coverage_report
from citeweave.evaluation.foundation.e1b_controls import measured_noise, range_controls
from citeweave.evaluation.foundation.e1b_preparation import (
    LOCATIONS,
    TASK_PLAN,
    USGS_SOURCE,
    indexed_candidates,
)
from citeweave.evaluation.foundation.e1b_reporting import diagnostic_stage_report
from citeweave.evaluation.foundation.gold_workflow import build_packet, render_packet
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity, verify_identity
from citeweave.evaluation.foundation.live_observation import RecordingBranches, RecordingGateway
from citeweave.evaluation.foundation.public_sample import prepare_public_sample
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, load_pg_binding, verify_pg_binding
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evidence import digest as bytes_digest
from citeweave.index import QdrantIndex
from citeweave.model_client import ModelGateway
from citeweave.settings import ROOT, settings
from citeweave.structural_repository import capture
from citeweave.structural_retrieval import StructuralRetriever
from citeweave.trace import runtime_config


def weight_manifest():
    manifest = json.loads((ROOT / ".runtime/models.json").read_text())
    result = {}
    for model, record in manifest.items():
        base = Path(record["local_path"])
        files = {}
        for file in sorted(base.rglob("*")):
            if (
                file.is_file()
                and file.suffix in {".json", ".safetensors", ".model"}
                and "onnx" not in file.parts
            ):
                if not file.resolve().is_relative_to((ROOT / ".cache").resolve()):
                    raise ValueError("model_file_outside_project_cache")
                value = hashlib.sha256()
                with file.open("rb") as stream:
                    while chunk := stream.read(1024 * 1024):
                        value.update(chunk)
                files[file.relative_to(base).as_posix()] = value.hexdigest()
        if "model.safetensors" not in files or "tokenizer.json" not in files:
            raise ValueError("model_weights_or_tokenizer_missing")
        result[model] = dict(revision=record["revision"], license=record["license"], files=files)
    return result


def comparable(retriever):
    # Model timings are observations, excluded from semantic equivalence.
    return dict(
        candidates=[
            dict(
                id=c.candidate_id,
                evidence=c.evidence_ids,
                rrf_rank=c.rrf_rank,
                bge_input=c.bge.input_rank if c.bge else None,
                bge_rank=c.bge.output_rank if c.bge else None,
            )
            for c in retriever.candidates
        ],
        pack=retriever.pack.model_dump(mode="json"),
    )


def test_real_component_chain_public_sources_and_noninvasive_observation(monkeypatch):
    supplied = os.getenv("CW_E1B_OUTPUT")
    if not supplied:
        pytest.skip("CW_E1B_OUTPUT new local receipt directory required")
    output = Path(supplied).resolve()
    assert output.is_relative_to((ROOT / ".runtime/evaluation/e1b").resolve()) and not output.exists()
    store = ArtifactStore(output)
    config = settings()
    old_blobs = config.blob_root
    config.blob_root = output / "blobs"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    workspace = uuid4()
    model = ModelGateway()
    client = QdrantClient(url=config.qdrant_url, check_compatibility=False)
    before = {c.name for c in client.get_collections().collections}
    owned = []
    jobs, bindings = [], []
    models = weight_manifest()
    raw, _, _, _, _ = prepare_public_sample(ROOT / ".runtime/evaluation/corpus")
    usgs_path = Path(os.environ["CW_E1B_USGS_PDF"]).resolve()
    assert usgs_path.is_relative_to((ROOT / ".runtime/evaluation/e1b").resolve())
    assert bytes_digest(usgs_path.read_bytes()) == USGS_SOURCE.sha256
    sources = (*raw.sources, USGS_SOURCE)
    configuration = dict(
        product=runtime_config("telecom-structural-v1"),
        models=models,
        ingestion_profile="general-text-pdf-v1",
        parser=PARSER_REVISION,
        query_profile="telecom-structural-v1",
        observation="existing-retriever-once-v1",
        equivalence="exact candidates/ranks/Pack; timings excluded",
        paid_calls=0,
    )
    fixture = dict(
        sources=[s.model_dump(mode="json") for s in sources], locations=LOCATIONS, task_plan=TASK_PLAN
    )
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    identity = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=head,
            profile="E1B_PROVIDER_FREE",
            adapter="real-components-v1",
            fixture_sha256=digest(fixture),
            dataset_sha256=digest(TASK_PLAN),
            rubric_sha256=digest("e1b-provisional-range-diagnostics-v1"),
            configuration_sha256=digest(configuration),
        ),
    )
    store.write("certificate", "recipe", identity)
    store.write("configuration", "frozen", configuration)
    store.write("fixture", "recipe", fixture)
    with httpx.Client(trust_env=False) as transport:
        health = transport.get(config.model_url + "/health", timeout=3).json()
        qversion = transport.get(config.qdrant_url, timeout=3).json()
    assert health["embedding"] == E5
    store.write(
        "environment",
        "before",
        dict(
            model=health,
            qdrant=qversion,
            original_collections=sorted(before),
            git_head=head,
            git_tree=subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT).decode().strip(),
            precision="float16 if CUDA; float32 if CPU, resident gateway policy",
            broker_worker="NOT_RUN",
        ),
    )
    try:
        with transaction() as db:
            require_isolated_database(db.connection())
        kb, _ = catalog.create_kb(
            workspace, schemas.KnowledgeBaseCreate(name="E1B real public Development"), uuid4().hex
        )
        for source in sources:
            path = (
                usgs_path
                if source.id == USGS_SOURCE.id
                else ROOT / ".runtime/evaluation/corpus" / (source.id + ".pdf")
            )
            assert bytes_digest(path.read_bytes()) == source.sha256
            result = catalog.upload(
                workspace,
                kb.id,
                path.read_bytes(),
                path.name,
                "USGS-public-domain-text"
                if source.id == USGS_SOURCE.id
                else "NIST-technical-series"
                if source.id == "nist800145"
                else "IETF-RFC-reference",
                uuid4().hex,
                None,
                "general-text-pdf-v1",
            )
            jobs.append(result.job.id)
            from citeweave.ingestion import run_ingestion

            started = time.perf_counter()
            run_ingestion(str(result.job.id))
            with transaction() as db:
                job = db.get(IngestionJobRow, result.job.id)
                version = db.get(VersionRow, result.version.id)
                store.write(
                    "ingestion",
                    source.id,
                    dict(
                        job=str(job.id),
                        version=str(version.id),
                        status=job.status,
                        events=job.events,
                        error_code=job.error_code,
                        collection=version.index_collection,
                        elapsed_ms=(time.perf_counter() - started) * 1000,
                    ),
                )
                assert job.status == version.status == "READY", source.id + ":" + str(job.error_code)
                binding = load_pg_binding(
                    db,
                    LocalBlobStore(config.blob_root),
                    source,
                    workspace_id=workspace,
                    kb_id=kb.id,
                    version_id=version.id,
                    expected_index=version.index_collection,
                    expected_canonical=version.canonical_key,
                    expected_parser=PARSER_REVISION,
                )
                # The external index verification is the product's exact payload/count verification.
                children = list(
                    db.scalars(select(RetrievalChildRow).where(RetrievalChildRow.version_id == version.id))
                )
                from citeweave.structural_ingestion import load_published

                index = db.get(IndexRow, version.index_collection)
                draft = load_published(db, index.artifact_id)
                external = QdrantIndex()
                try:
                    external.verify_children(
                        index.name,
                        draft["children"],
                        dict(
                            unit_kind=index.unit_kind,
                            artifact_id=str(index.artifact_id),
                            index_profile_hash=index.index_profile_hash,
                            embedding_identity=index.embedding_identity,
                            bm25_hash=index.bm25_hash,
                        ),
                        dict(workspace_id=str(workspace), kb_id=str(kb.id), version_id=str(version.id)),
                    )
                finally:
                    external.client.close()
                store.write(
                    "index",
                    source.id,
                    dict(
                        binding=binding.model_dump(mode="json"),
                        children=len(children),
                        external_count=client.count(index.name, exact=True).count,
                        collection_info=client.get_collection(index.name).model_dump(mode="json"),
                    ),
                )
                bindings.append(binding)
        dataset, gold, groups, aspects, metadata = indexed_candidates(bindings)
        store.write("dataset", "indexed", dataset)
        store.write("gold", "indexed", [g.model_dump(mode="json") for g in gold])
        store.write("task-metadata", "indexed", metadata)
        store.write("coverage", "indexed", coverage_report((SimpleNamespace(dataset=dataset, gold=gold),)))
        identity = capture_identity(
            ROOT,
            identity.binding.model_copy(
                update={
                    "dataset_sha256": digest(dataset),
                    "fixture_sha256": digest(
                        dict(
                            recipe=fixture,
                            bindings=[b.model_dump(mode="json") for b in bindings],
                            gold=[g.model_dump(mode="json") for g in gold],
                            groups={k: [g.model_dump(mode="json") for g in v] for k, v in groups.items()},
                            aspects={k: [a.model_dump(mode="json") for a in v] for k, v in aspects.items()},
                        )
                    ),
                }
            ),
        )
        store.write("certificate", "execution", identity)
        configuration_ref = ArtifactRef(
            id="real-components-config", version="1", sha256=digest(configuration)
        )
        planned = [t.id for t in dataset.tasks]
        store.write(
            "plan",
            "executions",
            dict(
                planned=planned,
                repeats=1,
                paired_observation_runs=2,
                primary="finite necessary-range coverage",
                semantic_quality="NOT_ASSESSED",
            ),
        )
        records = []
        for task, proposal in zip(dataset.tasks, gold, strict=True):
            verify_identity(ROOT, identity)
            selected = tuple(b for b in bindings if b.source.id in task.source_ids)
            resolver = EvidenceResolver(selected, workspace_id=workspace, kb_id=kb.id)
            with transaction() as db:
                for b in selected:
                    verify_pg_binding(db, LocalBlobStore(config.blob_root), b)
                body = schemas.QueryCreate(
                    kb_id=kb.id,
                    document_ids=[b.document_id for b in selected],
                    question=task.question,
                    profile="telecom-structural-v1",
                )
                snapshot = capture(
                    db,
                    workspace,
                    body,
                    [UUID(b.document_version_id) for b in selected],
                    model.query_tokens(task.question),
                )
            versions = [b.document_version_id for b in selected]
            plain = StructuralRetriever(snapshot, model=model)
            plain.retrieve(task.question, versions)
            observed_model, observed_branches = RecordingGateway(), RecordingBranches()
            observed = StructuralRetriever(snapshot, model=observed_model, branch_query=observed_branches)
            _, trace = retrieve_observed(
                observed,
                task.question,
                versions,
                resolver,
                configuration=configuration_ref,
                trace_ref=task.id,
            )
            equal = comparable(plain) == comparable(observed)
            store.write(
                "equivalence",
                task.id,
                dict(equal=equal, plain=comparable(plain), observed=comparable(observed)),
            )
            assert equal, "observation_equivalence_failed"
            assert (
                observed.pack.degraded is None and next(s for s in trace.stages if s.stage == "bge").complete
            )
            prompt = (ROOT / "prompts" / f"{config.telecom_answer_prompt}.txt").read_text(encoding="utf8")
            # Only the real production serializer is run, with explicit local intent DTO.
            # No Interpretation, Provider call or durable Conversation Acceptance is claimed.
            context = SimpleNamespace(
                original_question=task.question,
                retrieval_query=task.question,
                interpretation=SimpleNamespace(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
                history=[],
                working_state=[],
                evidence=SimpleNamespace(pack=observed.pack),
            )
            messages = generation_messages(context, prompt)
            trace = observe_components(
                snapshot,
                observed.candidates,
                observed.pack,
                resolver,
                configuration=configuration_ref,
                trace_ref=task.id,
                generation_messages=messages,
                successful_retrieval=True,
            )
            store.write("trace", task.id, trace)
            store.write("local-model-calls", task.id, observed_model.observations)
            store.write(
                "branches",
                task.id,
                sorted(observed_branches.observations, key=lambda r: (r["index"], r["branch"])),
            )
            store.write("candidates", task.id, [c.model_dump(mode="json") for c in observed.candidates])
            store.write("pack", task.id, observed.pack)
            store.write(
                "messages",
                task.id,
                dict(
                    messages=messages,
                    sha256=digest(messages),
                    origin="production-generation_messages with local intent DTO",
                    dispatched=False,
                    model_use="NOT_ASSESSED",
                ),
            )
            report = diagnostic_stage_report(
                trace, resolver, groups[task.id], aspects[task.id], gold_ref=digest(proposal)
            )
            store.write("attribution", task.id, report)
            store.write("range-controls", task.id, range_controls(resolver, groups[task.id]))
            store.write(
                "dense-noise", task.id, measured_noise(observed.candidates, resolver, groups[task.id])
            )
            rubric = ArtifactRef(
                id="e1b-indexed-review-rubric",
                version="1",
                sha256=digest("Independent source/aspect/answerability review; provisional."),
            )
            packet = build_packet(
                resolver=resolver,
                task=task,
                dataset=ArtifactRef(id=dataset.id, version=dataset.version, sha256=digest(dataset)),
                gold=proposal,
                groups=groups[task.id],
                aspects=aspects[task.id],
                rubric=rubric,
                instructions="Independently review facts, necessary aspects, alternatives, exact version and full-scope answerability. Partial requests also require explicit unsupported-part qualification. No model output is provided.",
                author_id="AI_CANDIDATE_AUTHOR",
                answerability=metadata[task.id]["answerability"],
                scope_limitations=dataset.limitations[0],
                packet_id=task.id,
            )
            store.write("packet", task.id, packet)
            for suffix, blind in (("blind", True), ("review", False)):
                (output / f"{task.id}-{suffix}.html").write_text(
                    render_packet(packet, blind=blind), encoding="utf8"
                )
            with transaction() as db:
                for b in selected:
                    verify_pg_binding(db, LocalBlobStore(config.blob_root), b)
            verify_identity(ROOT, identity)
            records.append(
                dict(
                    task=task.id,
                    complete=True,
                    equivalent=equal,
                    groups=report["stages"]["pack"]["covered_groups"],
                    required_groups=len(groups[task.id]),
                    findings=report["findings"],
                )
            )
        assert models == weight_manifest(), "resident_model_files_drift"
        store.write(
            "summary",
            "live",
            dict(
                real_components="REAL_COMPONENT_VERIFIED",
                planned=planned,
                attempted=len(records),
                completed=len(records),
                missing=0,
                runs=records,
                human_gold="PENDING",
                generator_dispatch="NOT_ASSESSED",
                judge="NOT_MEASURED",
                certificate=identity.identity_sha256,
            ),
        )
    finally:
        # Check PG-owned job/version/fence names; never derive ownership from a prefix alone.
        with transaction() as db:
            for row in db.scalars(select(IndexRow).where(IndexRow.workspace_id == workspace)):
                assert (
                    row.job_id in jobs
                    and row.name == f"cw3_v{row.version_id.hex}_j{row.job_id.hex}_f{row.fence}"
                )
                assert row.name not in before
                owned.append(row.name)
        for name in owned:
            if client.collection_exists(name):
                client.delete_collection(name)
        after = {c.name for c in client.get_collections().collections}
        store.write(
            "cleanup",
            "owned",
            dict(
                owned=owned,
                original_collections=sorted(before),
                after=sorted(after),
                unchanged=after == before,
            ),
        )
        client.close()
        config.blob_root = old_blobs
        assert after == before
