"""Existing structural retrieval executes unchanged; synthetic transport is explicit."""

from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture

from citeweave.conversation_contract import Scope as DocumentScope
from citeweave.evaluation.foundation.component_observation import (
    observe_components,
    range_stage_report,
    retrieve_observed,
)
from citeweave.evaluation.foundation.contracts import ArtifactRef, Source
from citeweave.evaluation.foundation.real_evidence import (
    EvidenceResolver,
    ProductEvidenceBinding,
    RangeBinding,
)
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup
from citeweave.evidence import Block, EvidenceSpan
from citeweave.structural_retrieval import StructuralRetriever


def observed():
    workspace = uuid4()
    scope = DocumentScope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(workspace, scope)
    retriever = StructuralRetriever(
        fixture.snapshot, model=FakeModel(), repository=fixture.repository, branch_query=fixture.branch
    )
    _, candidates = retriever.retrieve("damaged message", [str(fixture.version)])
    source = Source(
        id="original",
        family="original",
        version="1",
        sha256="0" * 64,
        license="MIT-original",
        domain="synthetic",
        structure="pdf",
        provenance="original fixture",
    )
    binding = ProductEvidenceBinding(
        source=source,
        workspace_id=str(workspace),
        kb_id=str(scope.kb_id),
        document_id=str(fixture.document),
        document_version_id=str(fixture.version),
        canonical_sha256=fixture.binding.canonical_sha,
        parser_revision="original-fixture",
        index_name=fixture.binding.index_name,
        index_identity_sha256="a" * 64,
        blocks=(Block.model_validate(fixture.atom.block),),
        spans=(EvidenceSpan.model_validate(fixture.atom.evidence),),
    )
    resolver = EvidenceResolver((binding,), workspace_id=workspace, kb_id=scope.kb_id, require_ready=False)
    config = ArtifactRef(id="fixture-config", version="1", sha256="b" * 64)
    trace = observe_components(
        fixture.snapshot,
        candidates,
        retriever.pack,
        resolver,
        configuration=config,
        trace_ref="original-fixture-trace",
        successful_retrieval=True,
    )
    return fixture, retriever, resolver, config, trace


def test_existing_product_parallel_branches_and_generation_missing():
    _, _, _, _, trace = observed()
    stages = {s.stage: s for s in trace.stages}
    assert stages["dense"].candidates[0].rank == stages["bm25"].candidates[0].rank == 1
    assert ("dense", "bm25", "FILTER") not in trace.edges
    assert stages["bge"].complete and not stages["generation_context"].complete
    assert stages["pack"].evidence_ids == stages["bge"].evidence_ids


def test_successful_product_wrapper_records_time_without_second_retrieval():
    fixture, retriever, resolver, config, _ = observed()
    calls = []
    original = retriever.retrieve

    def counted(question, versions):
        calls.append(question)
        return original(question, versions)

    retriever.retrieve = counted
    _, trace = retrieve_observed(
        retriever,
        "damaged message",
        [str(fixture.version)],
        resolver,
        configuration=config,
        trace_ref="actual-synthetic-product",
    )
    assert calls == ["damaged message"] and trace.retrieval_elapsed_ms >= 0
    assert trace.stages[0].complete
    partial = observe_components(
        fixture.snapshot,
        retriever.candidates,
        retriever.pack,
        resolver,
        configuration=config,
        trace_ref="unattested-export",
    )
    assert not partial.stages[0].complete and not partial.stages[2].complete


def test_pack_present_is_not_proof_of_model_input_and_wrong_text_is_rejected():
    f, r, resolver, c, _ = observed()
    with pytest.raises(ValueError, match="generation_context"):
        observe_components(
            f.snapshot,
            r.candidates,
            r.pack,
            resolver,
            configuration=c,
            trace_ref="trace",
            generation_messages=[{"role": "user", "content": "other context"}],
        )
    trace = observe_components(
        f.snapshot,
        r.candidates,
        r.pack,
        resolver,
        configuration=c,
        trace_ref="trace",
        generation_messages=[{"role": "user", "content": r.pack.prompt_json}],
    )
    assert trace.stages[-1].complete


def test_partial_or_degraded_reranker_is_missing_not_fusion_rank():
    f, r, resolver, c, _ = observed()
    candidates = [x.model_copy(update={"bge": None}) for x in r.candidates]
    trace = observe_components(f.snapshot, candidates, r.pack, resolver, configuration=c, trace_ref="trace")
    assert not next(s for s in trace.stages if s.stage == "bge").complete
    assert not next(s for s in trace.stages if s.stage == "bge").candidates


def test_and_or_ranges_and_gold_pending_do_not_become_quality_pass():
    f, _, resolver, _, trace = observed()
    span = EvidenceSpan.model_validate(f.atom.evidence)
    range_ = RangeBinding(
        source_id="original",
        source_version="1",
        source_sha256="0" * 64,
        canonical_sha256=f.binding.canonical_sha,
        parser_revision="original-fixture",
        block_id=span.block_id,
        start_offset=span.start_offset,
        end_offset=span.end_offset,
        quote_sha256=span.quote_sha256,
        page_number=1,
    )
    groups = (SupportGroup(group_id="required", alternatives=[[range_], [range_]]),)
    aspects = (Aspect(aspect_id="behavior", description="original", required_groups=["required"]),)
    report = range_stage_report(trace, resolver, groups, aspects, gold_status="PENDING", gold_ref="proposal")
    assert report["stages"]["pack"]["diagnostic_covered_groups"] == ["required"]
    assert all(s["status"] == "MISSING" for s in report["stages"]["pack"]["scores"])
    assert all(e["status"] == "UNKNOWN" for e in report["edges"])
