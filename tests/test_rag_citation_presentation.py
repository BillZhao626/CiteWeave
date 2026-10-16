import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_a12_research import citation

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_runtime import ProductionGenerator
from citeweave.generation_context import observe_context_budget
from citeweave.settings import settings


def run(monkeypatch, raw, citations, profile="observed-groups-v1", audit=True):
    import citeweave.conversation_runtime as module

    monkeypatch.setattr(settings(), "conversation_citation_presentation", profile)
    monkeypatch.setattr(module, "generation_messages", lambda *args: [])
    calls = SimpleNamespace(count=0)

    def call(*args):
        calls.count += 1
        return raw, SimpleNamespace(usage=None)

    calls.call = call
    context = SimpleNamespace(run_id=uuid4(), evidence=SimpleNamespace(citations=citations))
    if not audit:
        with pytest.raises(CoreConflict, match="normalization_audit_required"):
            ProductionGenerator(calls).generate(context)
        assert calls.count == 0
        return
    observations = []
    with observe_context_budget(observations):
        answer = ProductionGenerator(calls).generate(context)
    return answer, observations


@pytest.mark.parametrize("raw", ["TCP条件（E1、E2）", "Ceramic fracture (E1,E2)"])
def test_rag_candidate_preserves_observed_identity_and_raw_audit(monkeypatch, raw):
    citations = (citation(), citation(label="E2"))
    answer, audit = run(monkeypatch, raw, citations)
    assert "[E1][E2]" in answer.text and answer.citations == list(citations)
    assert audit[0]["raw_answer"] == raw
    changes = json.loads(audit[0]["transformations_json"])
    assert changes[0]["identities"][0]["evidence_id"] == str(citations[0].evidence_id)


@pytest.mark.parametrize("raw", ["Unknown（E99）", "Unseen (E2)", "Malformed [E01]", "Bare E1"])
def test_rag_candidate_cannot_fabricate_or_resurrect_citations(monkeypatch, raw):
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        run(monkeypatch, raw, (citation(),))


def test_rag_legacy_is_strict_and_optin_requires_audit_before_dispatch(monkeypatch):
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        run(monkeypatch, "Observed (E1)", (citation(),), profile="strict-inline-v1")
    run(monkeypatch, "Observed (E1)", (citation(),), audit=False)


def test_rag_cannot_merge_ambiguous_version_labels(monkeypatch):
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        run(monkeypatch, "Observed (E1)", (citation(), citation()))
