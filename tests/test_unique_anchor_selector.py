"""Synthetic selector risks, never evidence of actual answer quality."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from citeweave.evidence_selection import select_evidence


class Counter:
    def count(self, texts):
        return [{"bge": len(x) // 4 + 1} for x in texts]


def fixture(count=15, anchors=5, size=30):
    atoms = {}
    children = {}
    candidates = {}
    ids = [f"e{i}" for i in range(count)]
    parent = NS(id="parent", confidence="VERIFIED_RULE", content_ids=ids, heading_ids=[])
    binding = NS(version_id="v1", document_id="d1", filename="synthetic.pdf")
    for n, eid in enumerate(ids):
        atoms[eid] = NS(
            id=eid,
            version_id="v1",
            text=str(n) + "x" * size,
            evidence=dict(
                block_id=eid, start_offset=0, end_offset=size + len(str(n)), boxes=[dict(page_index=0)]
            ),
        )
        uid = f"u{n}"
        anchor = f"actual-child-{n % anchors}"
        children[uid] = dict(
            parent=parent,
            row=NS(id=anchor, parent_node_id=parent.id, ordinal=n),
            span_ids=[eid],
            binding=binding,
            selection_anchor_id=anchor,
        )
        candidates[uid] = NS(document_id="d1", selection_reason="unselected", seed_rank=None)
    snapshot = NS(evidence_mode="single", requested_documents=[], bindings=[binding])
    repo = NS(snapshot=snapshot, atoms=lambda members: {i: atoms[i] for i in members})
    return list(children), candidates, children, repo, atoms


def test_default_stays_six_units_but_explicit_candidate_adds_complete_units_within_same_anchors():
    ordered, candidates, children, repo, atoms = fixture()
    _, old = select_evidence(
        ordered,
        deepcopy(candidates),
        children,
        repo,
        Counter(),
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=6,
    )
    _, new = select_evidence(
        ordered,
        candidates,
        children,
        repo,
        Counter(),
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=6,
    )
    assert len(old.seed_child_ids) == 6 and len(new.seed_child_ids) == 12
    assert len({children[i]["selection_anchor_id"] for i in new.seed_child_ids}) == 5
    assert candidates["u12"].selection_reason == "seed_count_limit"
    assert {s.evidence_id for s in old.spans} < {s.evidence_id for s in new.spans}
    assert new.seed_spans <= 64 and new.seed_chars <= 3200 and new.seed_tokens <= 1024
    assert new.serialized_chars <= 6400 and new.serialized_tokens <= 2048


def test_seventh_actual_anchor_is_still_rejected_even_with_unit_count_headroom():
    ordered, candidates, children, repo, atoms = fixture(count=14, anchors=7)
    _, pack = select_evidence(
        ordered,
        candidates,
        children,
        repo,
        Counter(),
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=6,
    )
    assert len({children[i]["selection_anchor_id"] for i in pack.seed_child_ids}) == 6
    assert candidates["u6"].selection_reason == "unique_anchor_count_limit"
    assert candidates["u13"].selection_reason == "seed_count_limit"
    assert "u6" not in pack.seed_child_ids and "u13" not in pack.seed_child_ids


def test_explicit_eight_anchors_keep_the_eighth_rule_without_expanding_token_budget():
    ordered, candidates, children, repo, atoms = fixture(count=12, anchors=9)
    _, pack = select_evidence(
        ordered,
        candidates,
        children,
        repo,
        Counter(),
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=8,
    )
    assert "u7" in pack.seed_child_ids and "u8" not in pack.seed_child_ids
    assert candidates["u8"].selection_reason == "unique_anchor_count_limit"
    assert len({children[i]["selection_anchor_id"] for i in pack.seed_child_ids}) == 8
    assert pack.seed_chars <= 3200 and pack.seed_tokens <= 1024
    assert pack.serialized_chars <= 6400 and pack.serialized_tokens <= 2048


def test_atom_and_byte_limits_cannot_be_bypassed_by_fewer_real_anchors():
    ordered, candidates, children, repo, atoms = fixture(count=12, anchors=1, size=600)
    _, pack = select_evidence(
        ordered,
        candidates,
        children,
        repo,
        Counter(),
        seed_atoms=atoms,
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=6,
    )
    assert (
        pack.seed_chars <= 3200
        and pack.seed_tokens <= 1024
        and pack.serialized_chars <= 6400
        and pack.serialized_tokens <= 2048
    )
    assert len(pack.seed_child_ids) < 12
    assert any(c.selection_reason == "evidence_budget" for c in candidates.values())


@pytest.mark.parametrize(
    "options",
    [
        dict(seed_limit=12),
        dict(seed_limit=13, seed_anchor_limit=6),
        dict(seed_limit=12, seed_anchor_limit=7),
        dict(seed_limit=12, seed_anchor_limit=True),
        dict(seed_limit=12, seed_anchor_limit=6, parent_expansion=True),
    ],
)
def test_unbounded_or_implicitly_expanded_profile_is_rejected(options):
    ordered, candidates, children, repo, atoms = fixture()
    kwargs = dict(seed_atoms=atoms, parent_expansion=False)
    kwargs.update(options)
    with pytest.raises(ValueError):
        select_evidence(ordered, candidates, children, repo, Counter(), **kwargs)


def test_fabricated_anchor_identity_is_rejected_before_selection():
    ordered, candidates, children, repo, atoms = fixture()
    children["u0"]["selection_anchor_id"] = "invented-child"
    with pytest.raises(ValueError, match="actual_row_anchor_identity"):
        select_evidence(
            ordered,
            candidates,
            children,
            repo,
            Counter(),
            seed_atoms=atoms,
            parent_expansion=False,
            seed_limit=12,
            seed_anchor_limit=6,
        )
