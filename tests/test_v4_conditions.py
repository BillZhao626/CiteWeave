"""Versioned supplements must preserve unrelated clauses and immutable identity."""

from types import SimpleNamespace

import pytest

from citeweave import retained_passages as rp


@pytest.mark.parametrize(
    "text,expected",
    [
        ("If allocation finishes during setup, workers become visible.", True),
        ("If activation finishes during setup, workers become visible.", False),
        ("If allocation fails, workers become visible.", False),
        ("Allocation is a separate concern during setup.", False),
        ("If allocation fails before", False),
    ],
)
def test_temporal_request_is_linked_to_a_specific_event(text, expected):
    args = rp.temporal_predicates("Which queue returns jobs and when is allocation performed?")
    assert rp.answers_when(args, text) is expected
    assert not rp.answers_when(rp.temporal_predicates("Which queue returns jobs?"), text)


def fixture():
    def atom(v, page, top, text):
        return SimpleNamespace(
            text=text, version_id=v, evidence={"boxes": [{"page_index": page, "top": top}]}
        )

    regions = {k: dict(ids=[k], selected={k}, owner=k) for k in ("a", "b")}
    atoms = {
        "a": atom(1, 3, 0.92, "Supply this folder to"),
        "b": atom(1, 4, 0.12, "``--dest`` in the same command."),
    }
    return regions, atoms


def test_split_line_requires_literal_continuation():
    regions, atoms = fixture()
    (unit,) = rp.page_literal(regions, atoms, {"a"}, "How can I set --dest here?")
    assert unit["ids"] == ["a", "b"]
    assert rp.join(["prior", "a", "later"], unit["ids"]) == ["prior", "a", "b", "later"]
    assert not list(rp.page_literal(regions, atoms, {"a"}, "Where is --destination?"))
    assert not list(rp.page_literal(regions, atoms, {"b"}, "Use --dest here"))
    assert not list(rp.page_literal(regions, atoms, {"a", "b"}, "Use --dest here"))


@pytest.mark.parametrize(
    "fault", ["version", "gap", "reversed", "closed", "open_end", "omitted", "ambiguous"]
)
def test_split_line_negatives(fault):
    regions, atoms = fixture()
    prior = {"a"}
    if fault == "version":
        atoms["b"].version_id = 2
    elif fault == "gap":
        atoms["b"].evidence["boxes"][0]["page_index"] = 5
    elif fault == "reversed":
        atoms["a"].evidence["boxes"][0]["top"] = 0.02
    elif fault == "closed":
        atoms["a"].text += "."
    elif fault == "open_end":
        atoms["b"].text = atoms["b"].text[:-1]
    elif fault == "omitted":
        regions["b"]["selected"] = set()
    elif fault == "ambiguous":
        regions["c"] = dict(ids=["c"], selected={"c"}, owner="c")
        atoms["c"] = atoms["a"]
        prior.add("c")
    assert not list(rp.page_literal(regions, atoms, prior, "Set --dest here"))
