"""Authored aggregate-read boundary witnesses; no model or answer-quality claim."""

from types import SimpleNamespace as NS

import pytest

from citeweave.navigation_unit_retrieval import admit_material_parents, retrieve_units
from citeweave.structural_repository import ATOM_READ_LIMIT


def child(parent, start, count):
    return dict(parent=NS(id=parent, content_ids=[str(n) for n in range(start, start + count)]))


def test_unchanged_and_exact_boundary_preserve_the_original_mapping():
    children = {"a": child("p1", 0, 1200), "b": child("p2", 1200, 800)}
    admitted, rejected = admit_material_parents(children, [dict(rrf_pool=["b", "a"])])
    assert admitted is children and rejected == {}


def test_overflow_keeps_whole_parents_in_existing_route_rank_round_robin():
    children = {
        "a": child("p1", 0, 1200),
        "same-parent": child("p1", 0, 1200),
        "b": child("p2", 1200, 600),
        "c": child("p3", 1800, 400),
        "d": child("p4", 2200, 200),
    }
    routes = [dict(rrf_pool=["a", "c", "d"]), dict(rrf_pool=["b", "same-parent"])]
    admitted, rejected = admit_material_parents(children, routes)
    assert list(admitted) == ["a", "same-parent", "b", "d"]
    assert rejected == {"p3": 400}
    assert len({i for c in admitted.values() for i in c["parent"].content_ids}) == ATOM_READ_LIMIT
    assert all(c is children[i] for i, c in admitted.items())
    assert admit_material_parents(children, routes)[1] == rejected


def test_single_oversized_parent_is_not_clipped_or_read_in_bypass_batches():
    children = {"a": child("large", 0, ATOM_READ_LIMIT + 1)}
    with pytest.raises(ValueError, match="evidence_read_limit"):
        admit_material_parents(children, [dict(rrf_pool=["a"])])
    assert len(children["a"]["parent"].content_ids) == ATOM_READ_LIMIT + 1


def test_duplicate_atom_membership_does_not_consume_the_bound_twice():
    children = {
        "a": child("p1", 0, 1400),
        "b": child("p2", 1000, 1000),
        "c": child("p3", 2000, 1),
    }
    admitted, rejected = admit_material_parents(children, [dict(rrf_pool=["a", "b", "c"])])
    assert list(admitted) == ["a", "b"] and rejected == {"p3": 1}


def test_non_blended_missing_child_is_not_silently_filtered_before_identity_validation():
    retriever = NS(
        repository=NS(atoms=lambda ids: {}), model=None, route_observations=[dict(rrf_pool=["missing"])]
    )
    with pytest.raises(KeyError, match="missing"):
        retrieve_units(retriever, "authored invalid identity witness", {}, 0)
