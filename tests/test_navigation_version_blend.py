"""Authored scope/trace controls; never natural-language quality measurements."""

from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture
from test_navigation_query import catalogue

from citeweave.conversation_contract import Scope
from citeweave.document_profiles import content_hash
from citeweave.evaluation.foundation.contracts import ArtifactRef, Source
from citeweave.evaluation.foundation.navigation_observation import observe_navigation
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evidence import Block, EvidenceSpan, bind_span, digest
from citeweave.navigation_contract import NavigationRoute, NavigationSelection
from citeweave.navigation_retrieval import NavigationRetriever
from citeweave.settings import Settings


def fixture_retriever(monkeypatch, *, foreign=False, bad_branch=None):
    import citeweave.navigation_retrieval as module

    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    first = Fixture(uuid4(), scope)
    second = Fixture(first.workspace, scope, first.document)
    block = Block.model_validate(second.atom.block).model_copy(
        update=dict(block_id="outside-selected-node", text="The receiver preserves the valid message.")
    )
    span = bind_span(block, 0, len(block.text), block.text)
    second.ids = [str(span.id)]
    second.atom = NS(
        id=span.id,
        version_id=second.version,
        text=span.quote,
        block=block.model_dump(mode="json"),
        evidence=span.model_dump(mode="json"),
    )
    second.artifact = first.artifact
    second.binding = first.binding
    second.parent.content_ids = second.ids
    second.child.update(span_ids=second.ids, binding=first.binding)
    second.child["row"].artifact_id = first.artifact
    second.child["row"].retrieval_text = span.quote
    second.child["row"].text_hash = digest(span.quote)
    second.child["row"].membership_hash = content_hash(second.ids)
    if foreign:
        second.version = uuid4()
        second.child["row"].version_id = second.version
    children = {str(f.child_id): f.child for f in (first, second)}
    atoms = {str(f.atom.id): f.atom for f in (first, second)}
    repository = NS(
        snapshot=first.snapshot,
        builds=first.repository.builds,
        children=lambda ids: {i: children[i] for i in ids},
        atoms=lambda ids: {i: atoms[i] for i in ids},
    )
    monkeypatch.setattr(module, "StructuralRepository", lambda snapshot: repository)
    monkeypatch.setattr(
        module,
        "node_members",
        lambda snapshot, selection: {"N1": (first.binding, (str(first.child_id),))},
    )
    calls = []

    def branch(binding, snapshot, name, vector, cancelled, *, member_ids=None):
        calls.append((name, member_ids, vector))
        if member_ids is not None:
            return first.branch(binding, snapshot, name, vector, cancelled)
        hits = second.branch(binding, snapshot, name, vector, cancelled) + first.branch(
            binding, snapshot, name, vector, cancelled
        )
        if bad_branch == "duplicate":
            return hits + hits
        if bad_branch == "nonfinite":
            hits[0].score = float("nan")
        if bad_branch == "oversized":
            return [NS(id=str(uuid4()), score=1.0, payload={}) for _ in range(41)]
        return hits

    selection = NavigationSelection(
        catalogue=catalogue(first), routes=(NavigationRoute(alias="N1", query="receiver message conditions"),)
    )
    model = FakeModel()
    if foreign or bad_branch:
        model.structural_rerank = lambda *args: pytest.fail("Rejected recall must not reach BGE")
    retriever = NavigationRetriever(
        first.snapshot,
        selection=selection,
        model=model,
        branch_query=branch,
        unit_profile=True,
        unique_anchor_units=True,
        version_blend=True,
    )
    source = Source(
        id="original",
        family="original",
        version="1",
        sha256="0" * 64,
        license="MIT-original",
        domain="synthetic",
        structure="pdf",
        provenance="authored scope fixture",
    )
    binding = ProductEvidenceBinding(
        source=source,
        workspace_id=str(first.workspace),
        kb_id=str(scope.kb_id),
        document_id=str(first.document),
        document_version_id=str(first.version),
        canonical_sha256=first.binding.canonical_sha,
        parser_revision="original-fixture",
        index_name=first.binding.index_name,
        index_identity_sha256="a" * 64,
        blocks=tuple(Block.model_validate(f.atom.block) for f in (first, second)),
        spans=tuple(EvidenceSpan.model_validate(f.atom.evidence) for f in (first, second)),
    )
    resolver = EvidenceResolver(
        (binding,), workspace_id=first.workspace, kb_id=scope.kb_id, require_ready=False
    )
    config = ArtifactRef(id="fixture-config", version="1", sha256="b" * 64)
    return first, second, retriever, resolver, config, calls


def test_same_version_outside_node_evidence_has_truthful_separate_trace(monkeypatch):
    first, second, retriever, resolver, config, calls = fixture_retriever(monkeypatch)
    chunks, _ = retriever.retrieve("receiver message conditions", [str(first.version)])
    assert {c.text for c in chunks} == {first.atom.text, second.atom.text}
    assert [(name, members) for name, members, _ in calls] == [
        ("dense", (str(first.child_id),)),
        ("dense", None),
        ("bm25", (str(first.child_id),)),
        ("bm25", None),
    ]
    assert calls[0][2] == calls[1][2] and calls[2][2] == calls[3][2]
    obs = retriever.route_observations[0]
    assert obs["allowed_ids"] == [str(first.child_id)]
    assert obs["rrf_pool"] == [str(first.child_id), str(second.child_id)]
    assert len(retriever.pack.seed_child_ids) == 2
    trace = observe_navigation(
        retriever, resolver, configuration=config, trace_ref="authored-blend", successful_retrieval=True
    )
    assert trace.revision == "evaluation-navigation-components-v3"
    stages = {s.stage: s for s in trace.stages}
    assert stages["Q1:dense"].candidates[0].candidate_id == str(first.child_id)
    assert stages["Q1:version_dense"].candidates[0].candidate_id == str(second.child_id)
    assert all(c.score is None for c in stages["Q1:pool"].candidates)
    assert ("Q1:scope_interleave", "Q1:pool", "FILTER") in trace.edges
    assert not stages["generation_context"].complete


def test_zero_token_unit_is_observed_but_cannot_abort_other_evidence(monkeypatch):
    first, second, retriever, _, _, _ = fixture_retriever(monkeypatch)
    model = retriever.model
    original_call, original_rank = model.call, model.structural_rerank
    ranked_inputs = []

    def count(path, body):
        response = original_call(path, body)
        response["counts"] = [
            0 if t == first.atom.text else n for t, n in zip(body["texts"], response["counts"], strict=True)
        ]
        return response

    def rank(question, texts):
        ranked_inputs.append(texts)
        assert first.atom.text not in texts
        return original_rank(question, texts)

    model.call, model.structural_rerank = count, rank
    before = first.atom.text, first.child["row"].retrieval_text
    chunks, _ = retriever.retrieve("receiver message conditions", [str(first.version)])
    assert [c.text for c in chunks] == [second.atom.text]
    assert ranked_inputs == [[second.atom.text]]
    observation = retriever.route_observations[0]
    assert str(first.child_id) in observation["rrf_pool"]
    rejected = [r for r in observation["unit_rejections"] if r["reason"] == "whole_unit_no_tokens"]
    assert len(rejected) == 1 and rejected[0]["measured_context_tokens"] == 0
    assert rejected[0]["evidence_ids"] == first.ids
    assert (first.atom.text, first.child["row"].retrieval_text) == before


@pytest.mark.parametrize(
    "tamper", ["version", "query_vector", "unknown_hit", "rank", "interleave", "canonical_anchor"]
)
def test_broader_trace_cannot_masquerade_as_another_scope_or_query(monkeypatch, tamper):
    first, _, retriever, resolver, config, _ = fixture_retriever(monkeypatch)
    retriever.retrieve("receiver message conditions", [str(first.version)])
    obs = retriever.route_observations[0]
    if tamper == "version":
        obs["source_version_id"] = str(uuid4())
    elif tamper == "query_vector":
        obs["version_branches"][0]["query_vector"] = [0.0, 1.0]
    elif tamper == "unknown_hit":
        obs["version_branches"][0]["hits"][0]["id"] = str(uuid4())
    elif tamper == "rank":
        obs["version_branches"][0]["hits"][0]["rank"] = 2
    elif tamper == "canonical_anchor":
        obs["unit_pool"][0]["canonical_anchor_child_id"] = str(uuid4())
    else:
        obs["scope_interleave_order"].reverse()
    with pytest.raises(ValueError, match="navigation_observation_"):
        observe_navigation(retriever, resolver, configuration=config, trace_ref="tampered-blend")


@pytest.mark.parametrize("bad_branch", ["duplicate", "nonfinite", "oversized"])
def test_broad_branch_bounds_reject_before_any_reranking(monkeypatch, bad_branch):
    first, _, retriever, _, _, _ = fixture_retriever(monkeypatch, bad_branch=bad_branch)
    with pytest.raises(ValueError, match="navigation_version_branch_"):
        retriever.retrieve("receiver message conditions", [str(first.version)])


def test_broad_hit_from_another_version_rejects_before_reranking(monkeypatch):
    first, _, retriever, _, _, _ = fixture_retriever(monkeypatch, foreign=True)
    with pytest.raises(ValueError, match="navigation_hit_version_mismatch"):
        retriever.retrieve("receiver message conditions", [str(first.version)])


def test_version_blend_is_explicit_and_defaults_off():
    assert Settings.model_fields["structural_navigation_version_blend"].default is False
    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selection = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="message"),)
    )
    for value, unit in [(True, False), (1, True)]:
        with pytest.raises(ValueError, match="version_blend_requires_explicit_unit_profile"):
            NavigationRetriever(fixture.snapshot, selection=selection, unit_profile=unit, version_blend=value)


@pytest.mark.parametrize("condition", ["unused_parent", "selected_parent_too_large", "corrupt_raw_text"])
def test_geometry_reads_only_complete_in_pool_parents_and_keeps_read_bound(condition):
    import copy

    from citeweave.navigation_unit_retrieval import retrieve_units

    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selected_id = str(fixture.child_id)
    outside = copy.deepcopy(fixture.child)
    outside_id = str(uuid4())
    outside["row"].id = outside_id
    outside["parent"].id = uuid4()
    outside["parent"].content_ids = ["unused-" + str(n) for n in range(2001)]
    outside["span_ids"] = ["unused-0"]
    outside["row"].retrieval_text = "This raw hit is outside the admitted pool."
    outside["row"].text_hash = digest(outside["row"].retrieval_text)
    requested = []

    def atoms(ids):
        requested.append(set(ids))
        if len(ids) > 2000:
            raise ValueError("evidence_read_limit")
        assert set(ids) == set(fixture.ids)
        return {str(fixture.atom.id): fixture.atom}

    if condition == "selected_parent_too_large":
        fixture.parent.content_ids = fixture.ids + ["selected-" + str(n) for n in range(2000)]
    elif condition == "corrupt_raw_text":
        outside["row"].text_hash = "0" * 64
    repository = NS(snapshot=fixture.snapshot, atoms=atoms)
    selection = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="message"),)
    )
    model = FakeModel()
    if condition != "unused_parent":
        model.structural_rerank = lambda *args: pytest.fail("Invalid material must not reach BGE")
    retriever = NS(
        repository=repository,
        model=model,
        route_observations=[dict(rrf_pool=[selected_id], query="message")],
        version_blend=True,
        unique_anchor_units=False,
        selection=selection,
    )
    children = {selected_id: fixture.child, outside_id: outside}
    if condition == "unused_parent":
        chunks, _ = retrieve_units(retriever, "message", children, 0)
        assert requested == [set(fixture.ids)] and chunks[0].text == fixture.atom.text
        assert any(c.candidate_id == outside_id for c in retriever.candidates)
    else:
        with pytest.raises(ValueError, match="evidence_read_limit|child_text_hash_mismatch"):
            retrieve_units(retriever, "message", children, 0)


def test_repeated_unit_keeps_first_real_anchor_and_separate_route_discovery():
    import copy

    from citeweave.navigation_unit_retrieval import retrieve_units

    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    first = fixture.child
    second = copy.deepcopy(first)
    second["row"].id = uuid4()
    a, b = str(first["row"].id), str(second["row"].id)
    atoms = {str(fixture.atom.id): fixture.atom}
    selection = NavigationSelection(
        catalogue=catalogue(fixture),
        routes=(
            NavigationRoute(alias="N1", query="first condition"),
            NavigationRoute(alias="N1", query="second condition"),
        ),
    )
    retriever = NS(
        repository=NS(snapshot=fixture.snapshot, atoms=lambda ids: atoms),
        model=FakeModel(),
        route_observations=[
            dict(rrf_pool=[a], query="first condition"),
            dict(rrf_pool=[b], query="second condition"),
        ],
        version_blend=True,
        unique_anchor_units=True,
        selection=selection,
    )
    _, candidates = retrieve_units(retriever, "both conditions", {a: first, b: second}, 0)
    left, right = [obs["unit_pool"][0] for obs in retriever.route_observations]
    assert left["unit_id"] == right["unit_id"]
    assert left["anchor_child_id"] == a and right["anchor_child_id"] == b
    assert left["canonical_anchor_child_id"] == right["canonical_anchor_child_id"] == a
    unit = next(c for c in candidates if c.candidate_id == left["unit_id"])
    assert unit.anchor_child_id == a and unit.evidence_ids == tuple(left["evidence_ids"])
    assert retriever.pack.seed_child_ids == [a]
