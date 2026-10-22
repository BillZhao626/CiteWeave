"""Bounded capacity controls; synthetic checks never establish answer quality."""

import json
from contextlib import nullcontext
from copy import deepcopy
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture
from test_history_relevance import candidate_context
from test_navigation_query import catalogue
from test_navigation_version_blend import fixture_retriever
from test_unique_anchor_selector import Counter, fixture

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_evidence import assemble, validate_evidence
from citeweave.conversation_interpretation import InterpretationDraft, interpret
from citeweave.evidence_selection import select_evidence, whole_rules_capacity_decision
from citeweave.generation_context import generation_user_content
from citeweave.navigation_contract import NavigationRoute, NavigationSelection
from citeweave.navigation_retrieval import NavigationRetriever
from citeweave.seed_token_batching import select_seed_batched
from citeweave.settings import Settings, settings


def select(values, *, profile="whole-rules-v1", counter=None, batched=False, **changes):
    ordered, candidates, children, repository, atoms = values
    options = dict(
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=8,
        capacity_profile=profile,
    )
    options.update(changes)
    return (select_seed_batched if batched else select_evidence)(
        ordered, candidates, children, repository, counter or Counter(), **options
    )


class Counts:
    def __init__(self, serialized=2200, seed=1000, final=None):
        self.serialized, self.seed, self.final = serialized, seed, final

    def count(self, texts):
        def count(text):
            if text.startswith("{"):
                if not json.loads(text)["evidence"]:
                    return 0
                return self.final if len(texts) == 1 and self.final is not None else self.serialized
            return self.seed

        return [{"bge": count(text)} for text in texts]


def test_explicit_legacy_pack_and_candidate_bytes_remain_exact():
    values = fixture(count=12, anchors=8)
    ordered, candidates, children, repository, atoms = values
    baseline_candidates = deepcopy(candidates)
    _, default = select_evidence(
        ordered,
        baseline_candidates,
        children,
        repository,
        Counter(),
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=8,
    )
    _, explicit = select(values, profile="legacy-v1")
    assert default.model_dump_json() == explicit.model_dump_json()
    assert vars(baseline_candidates["u0"]) == vars(candidates["u0"])
    assert all("capacity" not in d["reason"] for d in default.decisions)
    assert Settings.model_fields["structural_navigation_capacity"].default == "legacy-v1"


def test_only_two_capacity_bounds_change_with_exact_original_atoms_and_order():
    values = fixture(count=2, anchors=2, size=1800)
    _, legacy = select(deepcopy(values), profile="legacy-v1", counter=Counts(serialized=2000))
    chunks, new = select(values, counter=Counts())
    assert legacy.seed_child_ids == ["u0"] and new.seed_child_ids == ["u0", "u1"]
    assert new.seed_chars == 3602 and new.seed_tokens == 1000 and new.serialized_tokens == 2200
    assert [c.id for c in chunks] == ["e0", "e1"]
    assert next(d for d in new.decisions if d["reason"] == "navigation_pack_capacity_v1") == (
        whole_rules_capacity_decision()
    )
    limits = next(d for d in new.decisions if d["reason"] == "explicit_unique_anchor_limit_v1")
    assert limits["seed_character_limit"] == 3750 and limits["final_token_proxy_limit"] == 2304
    assert limits["seed_token_proxy_limit"] == 1024 and limits["serialized_character_limit"] == 6400
    assert limits["seed_atom_limit"] == 64 and limits["final_atom_limit"] == 96


@pytest.mark.parametrize("fault", ["characters", "seed_tokens", "final_tokens", "atoms", "serialized"])
def test_capacity_never_bypasses_other_whole_seed_bounds(fault):
    values = fixture(count=1, anchors=1, size=30)
    counter = Counts()
    if fault == "characters":
        values = fixture(count=1, anchors=1, size=3750)
    elif fault == "seed_tokens":
        counter = Counts(seed=1025)
    elif fault == "final_tokens":
        counter = Counts(serialized=2305)
    elif fault in {"atoms", "serialized"}:
        values = fixture(count=65 if fault == "atoms" else 64, anchors=1, size=1 if fault == "atoms" else 55)
        ordered, candidates, children, repository, atoms = values
        if fault == "serialized":
            for atom in atoms.values():
                atom.text = atom.text.replace("x", "\\")
        child = dict(children["u0"], span_ids=list(atoms))
        values = (["u0"], {"u0": candidates["u0"]}, {"u0": child}, repository, atoms)
    _, pack = select(values, counter=counter)
    assert not pack.spans and values[1]["u0"].selection_reason == "evidence_budget"


def test_finalization_rechecks_the_same_2304_token_limit():
    with pytest.raises(ValueError, match="evidence_pack_budget"):
        select(fixture(count=1), counter=Counts(final=2305))


def test_capacity_boundaries_are_inclusive_and_unit_anchor_caps_remain_fixed():
    _, exact = select(fixture(count=1, size=3749), counter=Counts(serialized=2304, seed=1024))
    assert exact.seed_chars == 3750 and exact.seed_tokens == 1024 and exact.serialized_tokens == 2304
    values = fixture(count=15, anchors=9)
    _, bounded = select(values)
    assert len(bounded.seed_child_ids) == 12
    assert len({values[2][u]["selection_anchor_id"] for u in bounded.seed_child_ids}) == 8
    assert values[1]["u8"].selection_reason == "unique_anchor_count_limit"
    assert values[1]["u14"].selection_reason == "seed_count_limit"


@pytest.mark.parametrize(
    "changes",
    [
        dict(capacity_profile="invented"),
        dict(capacity_profile=None),
        dict(parent_expansion=True),
        dict(seed_limit=6),
        dict(seed_anchor_limit=6),
    ],
)
def test_capacity_requires_explicit_bounded_derived_unit_selection(changes):
    options = dict(profile=changes.pop("capacity_profile", "whole-rules-v1"), **changes)
    with pytest.raises(ValueError, match="navigation_capacity_"):
        select(fixture(), **options)


def test_batched_capacity_reuses_only_exact_counts_and_matches_direct_pack():
    direct_values = fixture(count=2, anchors=2, size=1800)
    batch_values = deepcopy(direct_values)
    _, direct = select(direct_values, counter=Counts())
    _, batched = select(batch_values, counter=Counts(), batched=True)
    assert direct.model_dump_json() == batched.model_dump_json()


def test_navigation_capacity_is_opt_in_and_preserves_actual_ranking(monkeypatch):
    first, _, baseline, _, _, _ = fixture_retriever(monkeypatch)
    candidate = NavigationRetriever(
        first.snapshot,
        selection=baseline.selection,
        model=FakeModel(),
        branch_query=baseline.branch_query,
        unit_profile=True,
        unique_anchor_units=True,
        version_blend=True,
        batch_seed_counts=True,
        anchor_limit=8,
        capacity_profile="whole-rules-v1",
    )
    baseline.retrieve("receiver message conditions", [str(first.version)])
    candidate.retrieve("receiver message conditions", [str(first.version)])
    assert baseline.selection_order == candidate.selection_order
    assert baseline.route_observations == candidate.route_observations
    assert baseline.pack.prompt_json == candidate.pack.prompt_json
    assert whole_rules_capacity_decision() in candidate.pack.decisions


@pytest.mark.parametrize(
    "options", [dict(), dict(unit_profile=True), dict(unit_profile=True, unique_anchor_units=True)]
)
def test_navigation_capacity_cannot_activate_on_a_raw_or_six_anchor_path(options):
    f = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selected = NavigationSelection(
        catalogue=catalogue(f), routes=(NavigationRoute(alias="N1", query="message"),)
    )
    with pytest.raises(ValueError, match="navigation_capacity_requires_"):
        NavigationRetriever(f.snapshot, selection=selected, capacity_profile="whole-rules-v1", **options)


def test_product_adapter_passes_authorized_capacity_only_to_navigation(monkeypatch):
    from citeweave import conversation_evidence_pg as adapter
    from citeweave import conversations

    f = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selected = NavigationSelection(
        catalogue=catalogue(f), routes=(NavigationRoute(alias="N1", query="message"),)
    )
    monkeypatch.setattr(adapter, "transaction", lambda: nullcontext(object()))
    monkeypatch.setattr(conversations, "_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(adapter, "capture", lambda *args: f.snapshot)
    monkeypatch.setattr(settings(), "structural_navigation_query", True)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    received = []

    class Captured(Exception):
        pass

    def capture(*args, **kwargs):
        received.append(kwargs)
        raise Captured

    monkeypatch.setattr(adapter, "NavigationRetriever", capture)
    monkeypatch.setattr(adapter, "StructuralRetriever", capture)
    runtime = adapter.StructuralEvidenceRetriever(model=FakeModel())
    with pytest.raises(Captured):
        runtime.retrieve(f.workspace, f.scope, "Explain the receiver.", navigation=selected)
    assert received[-1]["capacity_profile"] == "whole-rules-v1"
    with pytest.raises(Captured):
        runtime.retrieve(f.workspace, f.scope, "Explain the receiver.")
    assert "capacity_profile" not in received[-1]


def marked_material(fixture):
    material = fixture.material()
    marker = whole_rules_capacity_decision()
    unique = {k: v for k, v in marker.items() if k not in {"profile", "parent_expansion"}}
    unique["reason"] = "explicit_unique_anchor_limit_v1"
    material.pack.decisions.extend(
        [
            marker,
            unique,
            dict(
                reason="navigation_unique_anchor_selection_v1",
                actual_anchor_limit=8,
                derived_unit_limit=12,
                actual_anchor_ids=material.pack.seed_child_ids,
            ),
        ]
    )
    material.pack.serialized_tokens = 2200
    return material


@pytest.mark.parametrize(
    "fault", ["unauthorized", "missing", "mismatch", "duplicate", "seed_tokens", "seed_chars", "final_tokens"]
)
def test_pack_marker_cannot_grant_or_expand_runtime_capacity(monkeypatch, fault):
    f = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    material = marked_material(f)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    if fault == "unauthorized":
        monkeypatch.setattr(settings(), "structural_navigation_capacity", "legacy-v1")
    elif fault == "missing":
        material.pack.decisions = []
    elif fault == "mismatch":
        material.pack.decisions[-2]["final_token_proxy_limit"] = 4096
    elif fault == "duplicate":
        material.pack.decisions.append(whole_rules_capacity_decision())
    elif fault == "seed_tokens":
        material.pack.seed_tokens = 1025
    elif fault == "seed_chars":
        material.pack.seed_chars = 3751
    elif fault == "final_tokens":
        material.pack.serialized_tokens = 2305
    with pytest.raises(CoreConflict, match="documentary_(capacity_profile_invalid|pack_invalid)"):
        validate_evidence(f.workspace, f.scope, material)


def test_authorized_marked_pack_still_obeys_actual_generation_byte_bound(monkeypatch):
    f = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    context, _ = candidate_context(f.scope, question="Explain the receiver.")
    decision = interpret(context, draft=InterpretationDraft(topic_relation="shift", dependency="none"))
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    material = marked_material(f)
    validate_evidence(f.workspace, f.scope, material)
    run_id = uuid4()
    actual = assemble(f.workspace, run_id, context, decision, material, max_input_bytes=65536)
    size = len(generation_user_content(actual).encode("utf-8"))
    assert size < 65536
    assert assemble(f.workspace, run_id, context, decision, material, max_input_bytes=size) == actual
    with pytest.raises(CoreConflict, match="context_overflow"):
        assemble(f.workspace, run_id, context, decision, material, max_input_bytes=size - 1)
    # An unrelated raw Structural pack keeps its original2048 limit even when
    # this navigation-only profile is enabled for other requests.
    raw = f.material()
    validate_evidence(f.workspace, f.scope, raw)
    raw.pack.serialized_tokens = 2049
    with pytest.raises(CoreConflict, match="documentary_pack_invalid"):
        validate_evidence(f.workspace, f.scope, raw)
