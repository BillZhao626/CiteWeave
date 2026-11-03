"""Source registration is input data, never inferred technical or Human truth."""

import json
from copy import deepcopy
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeGenerator, Fixture
from test_evidence_selection import Counter, fixture
from test_navigation_query import catalogue

from citeweave.agent_source_bootstrap import CataloguedClaimSourceTools
from citeweave.conversation_contract import Admission, CoreConflict, Scope
from citeweave.conversation_evidence import produce, validate_evidence
from citeweave.conversation_history import HistorySelection
from citeweave.conversation_interpretation import InterpretationDraft, InterpretationInput
from citeweave.evidence_selection import select_evidence
from citeweave.generation_context import generation_user_content
from citeweave.query_evidence import StructuralBinding
from citeweave.source_metadata import normalize_source_metadata


def registration():
    return normalize_source_metadata(
        dict(
            kind="VENDOR_CONTRIBUTION",
            version_label="original draft 0.8",
            publisher="Original synthetic contributor",
            source_manifest_sha256="a" * 64,
            registration="SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
            source_url="https://example.invalid/original",
            catalogue_status="approved",
        )
    )


def model_registration():
    return dict(
        kind="VENDOR_CONTRIBUTION",
        version_label="original draft 0.8",
        publisher="Original synthetic contributor",
        registration="SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
        catalogue_status="approved",
    )


def test_registration_is_counted_in_selection_budget_without_altering_original_spans():
    ordered, candidates, children, repo, atoms = fixture(sources=1)
    _, old = select_evidence(ordered, deepcopy(candidates), children, repo, Counter())
    repo.snapshot.bindings[0].source_metadata = registration()
    _, new = select_evidence(ordered, candidates, children, repo, Counter())
    payload = json.loads(new.prompt_json)
    assert payload["sources"][0]["source_metadata"] == model_registration()
    assert new.spans == old.spans and payload["evidence"] == json.loads(old.prompt_json)["evidence"]
    assert new.serialized_chars == len(new.prompt_json) > old.serialized_chars
    assert new.serialized_tokens == Counter().count([new.prompt_json])[0]["bge"] > old.serialized_tokens
    assert all(atoms[s.evidence_id].text == e["text"] for s, e in zip(new.spans, payload["evidence"]))


def test_registration_cannot_bypass_the_existing_pack_budget():
    ordered, candidates, children, repo, _ = fixture(sources=8, text_size=200)
    for b in repo.snapshot.bindings:
        b.source_metadata = registration() | {"publisher": "x" * 200, "version_label": "y" * 200}

    class DenseTokens:
        def count(self, texts):
            return [{"bge": len(t) // 2 + 1} for t in texts]

    _, pack = select_evidence(ordered, candidates, children, repo, DenseTokens())
    assert pack.serialized_chars <= 6400 and pack.serialized_tokens <= 2048
    assert len(pack.seed_child_ids) < 6
    assert any(c.selection_reason == "evidence_budget" for c in candidates.values())
    assert all(
        s["source_metadata"]["publisher"] == "x" * 200 for s in json.loads(pack.prompt_json)["sources"]
    )


def test_historical_snapshot_does_not_infer_registration_from_filename():
    ordered, candidates, children, repo, _ = fixture(sources=1)
    repo.snapshot.bindings[0].filename = "APPROVED-FINAL-standard-v99.pdf"
    _, old = select_evidence(ordered, deepcopy(candidates), children, repo, Counter())
    repo.snapshot.bindings[0].source_metadata = None
    _, replay = select_evidence(ordered, candidates, children, repo, Counter())
    assert replay.prompt_json == old.prompt_json
    assert "source_metadata" not in json.loads(replay.prompt_json)["sources"][0]


def test_binding_rejects_unregistered_classification():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    binding = Fixture(uuid4(), scope).binding.model_dump()
    with pytest.raises(ValueError, match="source_authority_requires_registered_manifest"):
        StructuralBinding.model_validate(binding | {"source_metadata": {"kind": "FORMAL_STANDARD"}})


def test_legacy_binding_serialization_preserves_historical_catalogue_identity():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    legacy = Fixture(uuid4(), scope).binding.model_dump(exclude={"source_metadata"})
    assert StructuralBinding.model_validate(legacy).model_dump() == legacy


def test_normal_input_keeps_metadata_and_rejects_a_forged_or_missing_projection():
    workspace = uuid4()
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    f = Fixture(workspace, scope)
    # Exercise the real selector instead of constructing a second expected Pack.
    f.binding.source_metadata = registration()
    from conversation_evidence_fixtures import FakeModel

    from citeweave.structural_retrieval import StructuralRetriever

    retriever = StructuralRetriever(
        f.snapshot, model=FakeModel(), branch_query=f.branch, repository=f.repository
    )
    retriever.retrieve("original source", [str(scope.version_ids[0])])
    material = f.material().model_copy(update={"pack": retriever.pack})
    validate_evidence(workspace, scope, material)
    context = InterpretationInput(
        conversation_id=uuid4(),
        turn_id=uuid4(),
        request=Admission(question="Explain the receiver rule.", scope=scope, expected_head=None),
        history=HistorySelection(head=None),
    )
    generator = FakeGenerator()
    produce(
        workspace,
        uuid4(),
        context,
        draft=InterpretationDraft(topic_relation="continue", dependency="none"),
        retriever=NS(retrieve=lambda *a, **kw: material),
        generator=generator,
        max_input_bytes=131072,
    )
    wire = generation_user_content(generator.inputs[0])
    assert json.loads(wire.splitlines()[-1])["sources"][0]["source_metadata"] == model_registration()
    for fault in ("omit", "promote"):
        altered = material.model_copy(deep=True)
        payload = json.loads(altered.pack.prompt_json)
        if fault == "omit":
            payload["sources"][0].pop("source_metadata")
        else:
            payload["sources"][0]["source_metadata"]["kind"] = "FORMAL_STANDARD"
        altered.pack.prompt_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        altered.pack.serialized_chars = len(altered.pack.prompt_json)
        with pytest.raises(CoreConflict, match="documentary_pack_content_conflict"):
            validate_evidence(workspace, scope, altered)


def test_agent_bootstrap_and_interpreter_catalogue_keep_the_same_registration(monkeypatch):
    workspace = uuid4()
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    f = Fixture(workspace, scope)
    f.binding.source_metadata = registration()
    outline = catalogue(f)
    monkeypatch.setattr("citeweave.agent_source_bootstrap.load_navigation_catalogue", lambda *a: outline)
    tools = CataloguedClaimSourceTools(workspace, scope, None)
    observed = tools.bootstrap_catalogue("Explain the original receiver rule.")
    assert observed["sources"][0]["source_metadata"] == model_registration()
    assert outline.model_payload()["sources"][0]["source_metadata"] == model_registration()
    assert not tools.citations  # Locator/registration metadata is not quoted body evidence.
