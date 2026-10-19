"""Exact selector equivalence and failure boundaries; no model-quality claims."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest
from test_evidence_selection import fixture

from citeweave.evidence_selection import select_evidence
from citeweave.seed_token_batching import select_seed_batched


class Counter:
    def __init__(self, reject=False):
        self.reject = reject
        self.calls = []

    def count(self, texts):
        self.calls.append(list(texts))
        return [{"bge": 4096 if self.reject and "BAD" in text else len(text) // 4 + 1} for text in texts]


def inputs(sources=4, size=20, reject=False):
    _, _, original, repository, atoms = fixture(sources=sources, text_size=size)
    children, candidates, ordered = {}, {}, []
    for source in range(sources):
        base = original[f"c{source}-1"]
        for position in (1, 2, 3):
            identity = f"unit-{source}-{position}"
            children[identity] = dict(
                base, span_ids=[f"a{source}-{position}"], selection_anchor_id=str(base["row"].id)
            )
            candidates[identity] = NS(
                document_id=f"d{source}", selection_reason="not_selected", seed_rank=None
            )
            ordered.append(identity)
    if reject:
        atoms["a0-1"].text = "BAD " + atoms["a0-1"].text
        atoms["a0-1"].evidence["end_offset"] = len(atoms["a0-1"].text)
    material = {eid: atoms[eid] for child in children.values() for eid in child["span_ids"]}
    return (
        ordered,
        candidates,
        children,
        repository,
        dict(parent_expansion=False, seed_atoms=material, seed_limit=12, seed_anchor_limit=6),
    )


@pytest.mark.parametrize("sources", [1, 2, 4, 6])
@pytest.mark.parametrize("size", [20, 180, 700])
@pytest.mark.parametrize("reject", [False, True])
def test_exact_pack_and_candidate_outcomes_include_unplanned_rejection_paths(sources, size, reject):
    ordered, candidates, children, repository, options = inputs(sources, size, reject)
    left, right = deepcopy(candidates), deepcopy(candidates)
    original = deepcopy((candidates, children, options["seed_atoms"]))
    baseline, batched = Counter(reject), Counter(reject)
    old_chunks, old_pack = select_evidence(ordered, left, children, repository, baseline, **options)
    new_chunks, new_pack = select_seed_batched(ordered, right, children, repository, batched, **options)
    assert new_pack.model_dump(mode="json") == old_pack.model_dump(mode="json")
    assert [chunk.id for chunk in new_chunks] == [chunk.id for chunk in old_chunks]
    assert {key: vars(value) for key, value in left.items()} == {
        key: vars(value) for key, value in right.items()
    }
    assert (candidates, children, options["seed_atoms"]) == original
    if not reject and sources == 4 and size == 20:
        assert len(baseline.calls) == 13 and len(batched.calls) == 1
    if reject and sources > 1:
        assert len(batched.calls) > 1  # Missing exact prefixes actually get counted.


def test_planning_pass_cannot_construct_an_evidence_pack(monkeypatch):
    import citeweave.evidence_selection as module

    ordered, candidates, children, repository, options = inputs()
    constructor = module.EvidencePack
    created = []

    def build(**fields):
        created.append(fields)
        return constructor(**fields)

    monkeypatch.setattr(module, "EvidencePack", build)
    counter = Counter()
    _, pack = select_seed_batched(ordered, candidates, children, repository, counter, **options)
    assert len(created) == 1 and pack.serialized_tokens > 0
    assert created[0]["seed_tokens"] > 0  # Optimistic planning counts cannot escape.


@pytest.mark.parametrize("failure", ["timeout", "short", "negative", "boolean", "not_list"])
def test_actual_count_errors_do_not_create_a_pack_or_mutate_candidates(monkeypatch, failure):
    import citeweave.evidence_selection as module

    ordered, candidates, children, repository, options = inputs()
    before = deepcopy(candidates)
    monkeypatch.setattr(module, "EvidencePack", lambda **fields: pytest.fail("No actual counts, no Pack"))

    class Broken:
        def count(self, texts):
            if failure == "timeout":
                raise TimeoutError("authored_count_timeout")
            if failure == "short":
                return []
            if failure == "not_list":
                return ({"bge": 1} for _ in texts)
            return [{"bge": -1 if failure == "negative" else True} for _ in texts]

    with pytest.raises((ValueError, TimeoutError)):
        select_seed_batched(ordered, candidates, children, repository, Broken(), **options)
    assert candidates == before


@pytest.mark.parametrize("bound", ["texts", "bytes", "candidates"])
def test_prefetch_bounds_reject_before_tokenizer_contact(monkeypatch, bound):
    import citeweave.seed_token_batching as module

    ordered, candidates, children, repository, options = inputs()
    if bound == "texts":
        monkeypatch.setattr(module, "MAX_TEXTS", 1)
    elif bound == "bytes":
        monkeypatch.setattr(module, "MAX_BYTES", 1)
    else:
        ordered = ordered * 6  # More than the unchanged60-unit candidate ceiling.
    counter = Counter()
    with pytest.raises(ValueError, match="seed_batch_.*bound"):
        select_seed_batched(ordered, candidates, children, repository, counter, **options)
    assert counter.calls == []


@pytest.mark.parametrize("change", ["expansion", "missing_atoms"])
def test_only_complete_seed_material_and_no_parent_expansion_are_accepted(change):
    ordered, candidates, children, repository, options = inputs()
    if change == "expansion":
        options["parent_expansion"] = True
    else:
        del options["seed_atoms"]
    counter = Counter()
    with pytest.raises(ValueError, match="seed_batch_requires_complete_seed_only_material"):
        select_seed_batched(ordered, candidates, children, repository, counter, **options)
    assert counter.calls == []


def test_empty_pool_gets_actual_final_count_and_no_optimistic_receipt():
    _, _, _, repository, _ = inputs()
    counter = Counter()
    _, pack = select_seed_batched(
        [], {}, {}, repository, counter, parent_expansion=False, seed_atoms={}, seed_limit=6
    )
    assert len(counter.calls) == 1 and pack.serialized_tokens > 0 and not pack.spans


def test_enabled_navigation_uses_batching_without_changing_real_anchor_pack_or_trace(monkeypatch):
    from conversation_evidence_fixtures import FakeModel
    from test_navigation_version_blend import fixture_retriever

    from citeweave.evaluation.foundation.navigation_observation import observe_navigation
    from citeweave.navigation_retrieval import NavigationRetriever

    first, _, baseline, resolver, config, _ = fixture_retriever(monkeypatch)
    batched = NavigationRetriever(
        first.snapshot,
        selection=baseline.selection,
        model=FakeModel(),
        branch_query=baseline.branch_query,
        unit_profile=True,
        unique_anchor_units=True,
        version_blend=True,
        batch_seed_counts=True,
    )
    baseline.retrieve("receiver message conditions", [str(first.version)])
    batched.retrieve("receiver message conditions", [str(first.version)])
    assert batched.pack.model_dump(mode="json") == baseline.pack.model_dump(mode="json")
    assert batched.selection_order == baseline.selection_order
    assert batched.route_observations == baseline.route_observations
    observed = observe_navigation(
        batched, resolver, configuration=config, trace_ref="authored-batch", successful_retrieval=True
    )
    assert observed.revision == "evaluation-navigation-components-v3"


def test_navigation_batch_profile_requires_explicit_enablement():
    from uuid import uuid4

    from conversation_evidence_fixtures import Fixture
    from test_navigation_query import catalogue

    from citeweave.conversation_contract import Scope
    from citeweave.navigation_contract import NavigationRoute, NavigationSelection
    from citeweave.navigation_retrieval import NavigationRetriever
    from citeweave.settings import Settings

    assert Settings.model_fields["structural_navigation_batch_seed_counts"].default is False
    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selection = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="message"),)
    )
    for enabled, unit in [(True, False), (1, True)]:
        with pytest.raises(ValueError, match="batch_seed_counts_require_explicit_unit_profile"):
            NavigationRetriever(
                fixture.snapshot, selection=selection, unit_profile=unit, batch_seed_counts=enabled
            )
