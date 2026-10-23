"""Bounded immutable-base extension; fixtures do not establish answer quality."""

from copy import deepcopy
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture
from test_navigation_version_blend import fixture_retriever
from test_unique_anchor_selector import Counter, fixture

from citeweave import evidence_selection as proposal
from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_evidence import CurrentEvidence, validate_evidence
from citeweave.evidence import EvidenceSpan, digest
from citeweave.evidence_selection import select_evidence as actual_selector
from citeweave.navigation_retrieval import NavigationRetriever
from citeweave.schemas import Citation
from citeweave.seed_token_batching import select_seed_batched
from citeweave.settings import Settings, settings


def select(values, *, profile="rule-extension-v1"):
    order, candidates, children, repo, atoms = values
    is_new = profile == "rule-extension-v1"
    return proposal.select_evidence(
        order,
        candidates,
        children,
        repo,
        Counter(),
        parent_expansion=False,
        seed_atoms=atoms,
        seed_limit=14 if is_new else 12,
        seed_anchor_limit=12 if is_new else 8,
        capacity_profile=profile,
    )


def old(values):
    order, candidates, children, repo, atoms = values
    return actual_selector(
        order,
        candidates,
        children,
        repo,
        Counter(),
        parent_expansion=False,
        seed_atoms=atoms,
        seed_limit=12,
        seed_anchor_limit=8,
        capacity_profile="whole-rules-v1",
    )


@pytest.mark.parametrize("count,anchors", [(2, 2), (12, 8), (18, 12), (22, 16), (60, 30)])
def test_every_base_identity_unit_anchor_and_quote_is_immutable(count, anchors):
    values = fixture(count=count, anchors=anchors)
    base_chunks, base = old(deepcopy(values))
    chunks, pack = select(values)
    before = {s.evidence_id for s in base.spans}
    after = {s.evidence_id for s in pack.spans}
    assert before <= after
    assert set(base.seed_child_ids) <= set(pack.seed_child_ids)
    for c in base_chunks:
        actual = next(x for x in chunks if x.id == c.id)
        assert actual.text == c.text and actual.version_id == c.version_id and actual.evidence == c.evidence
    receipt = next(d for d in pack.decisions if d["reason"] == "navigation_rule_extension_base_v1")
    assert receipt["base_evidence_ids"] == [s.evidence_id for s in base.spans]
    assert receipt["base_unit_ids"] == base.seed_child_ids
    assert receipt["base_anchor_ids"] == list(
        dict.fromkeys(values[2][i]["selection_anchor_id"] for i in base.seed_child_ids)
    )
    assert len(pack.seed_child_ids) <= 14


def test_new_larger_overlapping_span_cannot_replace_even_one_original_base_identity():
    values = fixture(count=10, anchors=10, size=20)
    atoms = values[-1]
    a, b = atoms["e0"], atoms["e8"]
    a.evidence["end_offset"] = 10
    a.text = a.text[:10]
    b.evidence["block_id"] = a.evidence["block_id"]
    b.evidence["end_offset"] = 21
    b.text = "0" + "x" * 20
    _, base = old(deepcopy(values))
    _, pack = select(values)
    assert "e0" in {s.evidence_id for s in base.spans}
    assert "e0" in {s.evidence_id for s in pack.spans}
    assert "e8" not in {s.evidence_id for s in pack.spans}
    assert values[1]["u8"].selection_reason == "monotonic_evidence_identity_replacement_rejected"
    assert "e9" in {s.evidence_id for s in pack.spans}


@pytest.mark.parametrize("count,anchors", [(1, 1), (15, 9), (30, 20)])
def test_original_whole_rules_profile_bytes_are_exact(count, anchors):
    values = fixture(count=count, anchors=anchors)
    _, base = old(deepcopy(values))
    _, copied = select(values, profile="whole-rules-v1")
    assert copied.model_dump_json() == base.model_dump_json()


def test_proposal_stops_at_fixed_unit_limit_instead_of_dropping_base_for_a_later_target():
    values = fixture(count=17, anchors=8)
    # Base already has twelve units; only two additions can coexist.
    _, base = old(deepcopy(values))
    _, pack = select(values)
    assert len(base.seed_child_ids) == 12 and len(pack.seed_child_ids) == 14
    assert set(base.seed_child_ids) <= set(pack.seed_child_ids)
    assert values[1]["u14"].selection_reason == "seed_count_limit"


def test_new_profile_keeps_old_settings_defaults():
    assert Settings.model_fields["structural_navigation_capacity"].default == "legacy-v1"
    assert Settings.model_fields["structural_navigation_anchor_limit"].default == 6


def test_no_append_preserves_the_verified_nonzero_base_token_receipt():
    values = fixture(count=2, anchors=2)
    _, baseline = old(deepcopy(values))
    _, extended = select(values)
    assert baseline.seed_tokens > 0
    assert extended.seed_tokens == baseline.seed_tokens
    assert extended.prompt_json == baseline.prompt_json


def test_extension_preserves_actual_routes_bge_and_candidate_order(monkeypatch):
    f, _, original, _, _, _ = fixture_retriever(monkeypatch)
    extension = NavigationRetriever(
        f.snapshot,
        selection=original.selection,
        model=FakeModel(),
        branch_query=original.branch_query,
        unit_profile=True,
        unique_anchor_units=True,
        version_blend=True,
        batch_seed_counts=True,
        anchor_limit=12,
        capacity_profile="rule-extension-v1",
    )
    original.retrieve("receiver message conditions", [str(f.version)])
    chunks, _ = extension.retrieve("receiver message conditions", [str(f.version)])
    assert extension.route_observations == original.route_observations
    assert extension.selection_order == original.selection_order
    assert proposal.rule_extension_capacity_decision() in extension.pack.decisions
    # Exercise the actual unit -> published child anchor conversion and the
    # documentary validator, rather than validating only hand-built markers.
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "rule-extension-v1")
    material = CurrentEvidence(
        snapshot=extension.snapshot,
        pack=extension.pack,
        citations=tuple(
            Citation(
                label=f"E{i}",
                evidence_id=c.id,
                document_version_id=c.version_id,
                filename=f.binding.filename,
                span=EvidenceSpan.model_validate(c.evidence),
                content_url=f"/v1/document-versions/{c.version_id}/content",
            )
            for i, c in enumerate(chunks, 1)
        ),
    )
    validate_evidence(f.workspace, f.scope, material)


def marked(f):
    m = f.material()
    d = proposal.rule_extension_capacity_decision()
    u = {k: v for k, v in d.items() if k not in {"profile", "parent_expansion"}}
    u["reason"] = "explicit_unique_anchor_limit_v1"
    ids = [s.evidence_id for s in m.pack.spans]
    units = [dict(unit_id="unit-original", anchor_child_id=m.pack.seed_child_ids[0], evidence_ids=ids)]
    m.pack.decisions = [
        d,
        u,
        dict(
            reason="navigation_unique_anchor_selection_v1",
            actual_anchor_limit=12,
            derived_unit_limit=14,
            actual_anchor_ids=m.pack.seed_child_ids,
        ),
        dict(reason="navigation-conjunct-units-v1", selected_unit_ids=["unit-original"], units=units),
        dict(
            reason="navigation_rule_extension_base_v1",
            authority="application_selector_receipt_not_source_authority",
            base_profile="whole-rules-v1",
            base_prompt_sha256=digest(m.pack.prompt_json),
            base_evidence_ids=ids,
            base_unit_ids=["unit-original"],
            base_anchor_ids=m.pack.seed_child_ids,
        ),
    ]
    return m


def test_explicit_profile_and_exact_base_receipt_validate_against_real_synthetic_span(monkeypatch):
    f = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "rule-extension-v1")
    m = marked(f)
    validate_evidence(f.workspace, f.scope, m)


@pytest.mark.parametrize(
    "fault",
    [
        "unauthorized",
        "different_declaration",
        "missing_base",
        "duplicate_base",
        "base_id",
        "base_hash",
        "base_unit",
        "base_anchor",
        "base_units_shape",
        "seed_tokens",
        "seed_atoms",
        "seed_chars",
        "final_tokens",
        "serialized_size",
    ],
)
def test_extension_declaration_and_receipt_cannot_grant_another_profile_or_missing_source(monkeypatch, fault):
    f = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "rule-extension-v1")
    m = marked(f)
    b = m.pack.decisions[-1]
    if fault == "unauthorized":
        monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    elif fault == "different_declaration":
        m.pack.decisions[0]["seed_character_limit"] = 9999
    elif fault == "missing_base":
        m.pack.decisions.pop()
    elif fault == "duplicate_base":
        m.pack.decisions.append(deepcopy(b))
    elif fault == "base_id":
        b["base_evidence_ids"] = [str(uuid4())]
    elif fault == "base_hash":
        b["base_prompt_sha256"] = "0" * 64
    elif fault == "base_unit":
        b["base_unit_ids"] = ["unit-forged"]
    elif fault == "base_anchor":
        b["base_anchor_ids"] = [str(uuid4())]
    elif fault == "base_units_shape":
        m.pack.decisions[-2]["units"] = [{}]
    elif fault == "seed_tokens":
        m.pack.seed_tokens = 1537
    elif fault == "seed_atoms":
        m.pack.seed_spans = 81
    elif fault == "seed_chars":
        m.pack.seed_chars = 4801
    elif fault == "final_tokens":
        m.pack.serialized_tokens = 3073
    elif fault == "serialized_size":
        m.pack.prompt_json = " " * 9001
        m.pack.serialized_chars = 9001
    with pytest.raises(CoreConflict):
        validate_evidence(f.workspace, f.scope, m)


@pytest.mark.parametrize(
    "changes",
    [dict(parent_expansion=True), dict(seed_limit=12), dict(seed_anchor_limit=8), dict(seed_anchor_limit=10)],
)
def test_extension_requires_exact_explicit_profile_envelope(changes):
    values = fixture()
    order, candidates, children, repo, atoms = values
    args = dict(
        parent_expansion=False,
        seed_atoms=atoms,
        seed_limit=14,
        seed_anchor_limit=12,
        capacity_profile="rule-extension-v1",
    )
    args.update(changes)
    with pytest.raises(ValueError, match="navigation_capacity_requires_"):
        actual_selector(order, candidates, children, repo, Counter(), **args)


def test_batched_nested_base_never_reuses_another_prefix_count():
    values = fixture(count=30, anchors=20)
    order, candidates, children, repo, atoms = deepcopy(values)
    _, direct = select(values)
    _, batched = select_seed_batched(
        order,
        candidates,
        children,
        repo,
        Counter(),
        parent_expansion=False,
        seed_atoms=atoms,
        seed_limit=14,
        seed_anchor_limit=12,
        capacity_profile="rule-extension-v1",
    )
    assert batched.model_dump_json() == direct.model_dump_json()
