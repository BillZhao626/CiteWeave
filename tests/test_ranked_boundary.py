"""Ranked boundary selection still requires exact immutable physical continuity."""

from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from test_fallback_continuation import lines

from citeweave.ranked_boundary import priority, verify


def fixture():
    leader, successor, atoms = lines()
    for atom in atoms.values():
        atom.evidence["boxes"][0]["left"] = 0.1
    return {"leader": leader, "successor": successor}, atoms


def test_original_member_successor_has_a_reprovable_receipt():
    children, atoms = fixture()
    original = ["leader", "successor"]
    receipt = priority(original, children, atoms)
    assert original == ["leader", "successor"]
    assert receipt["ranking_changed"] is False and receipt["source_text_changed"] is False
    repository = NS(atoms=lambda ids: {i: atoms[i] for i in ids})
    pack = NS(seed_child_ids=["leader", "successor"])
    verify(repository, pack, children, receipt)
    children["successor"]["row"].version_id = uuid4()
    with pytest.raises(ValueError, match="ranked_boundary_original_membership"):
        verify(repository, pack, children, receipt)


@pytest.mark.parametrize("fault", ["closed", "page", "gap", "membership", "artifact", "version", "heading"])
def test_unrelated_or_closed_units_are_not_promoted(fault):
    children, atoms = fixture()
    if fault == "closed":
        atoms["a"].text += "."
    elif fault == "page":
        atoms["b"].evidence["boxes"][0]["page_index"] = 1
    elif fault == "gap":
        atoms["b"].evidence["boxes"][0]["top"] = 0.7
    elif fault == "membership":
        children["leader"]["parent"].content_ids = ["a", "unseen", "b"]
    elif fault == "heading":
        atoms["b"].text = "NEXT SECTION"
    else:
        setattr(children["successor"]["row"], fault + "_id", uuid4())
    assert priority(["leader", "successor"], children, atoms) is None
