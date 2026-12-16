"""Synthetic tests for the physical boundaries of compiler and API records."""

from copy import deepcopy
from types import SimpleNamespace as Box

import pytest
from test_passage_links import fixture

from citeweave.passage_records import definitions, diagnostics, records

FRAME = [
    "_______ verify_frame[w] _______",
    "arg = 'w'",
    "def verify_frame(arg):",
    "> assert arg.isspace()",
    "E AssertionError: assert False",
    "E     +  where False = fn()",
    "trace.py:19: AssertionError",
    "=== short test summary info ===",
    "FAILED trace.py::verify_frame[w] - AssertionError: assert False",
    "1 failed in 0.31s",
]


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "heading",
        "case",
        "filename",
        "error",
        "cut",
        "version",
        "new_page",
        "rank",
        "gap",
        "missing_prior",
        "unmarked",
        "old",
        "new test",
    ],
)
def test_diagnostic_record(bad):
    lines = deepcopy(FRAME)
    if bad == "heading":
        lines[0] = "______ analyze[w] ______"
    if bad == "case":
        lines[8] = lines[8].replace("[w]", "[m]")
    if bad == "filename":
        lines[6] = "other.py:19: AssertionError"
    if bad == "error":
        lines[4] = "E RuntimeError: no arg"
    if bad == "cut":
        lines.pop()
    if bad == "unmarked":
        lines[3] = "assert arg.isspace()"
    if bad == "new test":
        lines.insert(5, "def next_test():")
    regions, atoms = fixture(lines)
    region = regions["p"]
    if bad == "new_page":
        atoms[6].evidence["boxes"][0]["page_index"] += 1
    if bad == "gap":
        atoms[6].evidence["block_id"] = "page-2-line-11-part-0"
    if bad == "rank":
        del region["rank"][3]
    if bad == "version":
        atoms[3].version_id = "old"
    prior = {0, 1, 2}
    if bad == "missing_prior":
        prior.remove(2)
    if bad == "old":
        prior.add(3)
    assert list(records(region, atoms, prior)) == ([] if bad else [list(range(10))])


def test_competing_cases_or_unrelated_request():
    regions, atoms = fixture(FRAME)
    parent = Box(confidence="FALLBACK_PAGE", kind="page", content_ids=list(range(10)), id="p")
    child = dict(parent=parent, span_ids=list(range(3, 10)), row=Box(retrieval_text="> assert arg.isspace()"))
    children = {"a": child}
    prior = {0, 1, 2}

    def offers(query):
        return list(diagnostics(None, children, list(children), atoms, prior, query, "v", {}))

    assert not offers("How is the value assigned?")
    assert offers("Explain this traceback.")[0]["ids"] == list(range(10))
    another, more = fixture(FRAME, start=10, parent="q")
    atoms.update(more)
    prior.update({10, 11, 12})
    second = Box(confidence="FALLBACK_PAGE", kind="page", content_ids=another["q"]["ids"], id="q")
    children["b"] = dict(child, parent=second, span_ids=list(range(13, 20)))
    assert not offers("Explain this traceback.")


def test_already_selected_api_then_version_in_a_distinct_partition():
    regions, atoms = fixture([".. class:: Relay()", "   Interprets input.", "   .. versionadded:: 1.1"])
    r = regions["p"]
    r["ids"] = [0]
    r["selected"] = {0}
    regions["q"] = dict(ids=[1, 2], owner="q", selected={1, 2}, rank={1: 2})
    query = "Which version added Relay?"
    assert list(definitions(regions, atoms, {0}, query))[0]["ids"] == [0, 1, 2]
    assert not list(definitions(regions, atoms, set(), query))
    assert not list(definitions(regions, atoms, {0}, "What does Relay do?"))
    atoms[1].text = "   .. method:: read()"
    assert not list(definitions(regions, atoms, {0}, query))


@pytest.mark.parametrize(
    "problem",
    [
        "",
        "different",
        "duplicate",
        "same",
        "scope",
        "page",
        "edge",
        "version",
        "description",
        "secondary",
        "absent",
        "old",
        "one",
    ],
)
def test_opposite_fields_require_both_complete_source_definitions(problem):
    from citeweave.passage_records import qualifier_pair

    x = "    TEMP  Folder for generated artifacts (except Alpine)"
    y = "    OUT   Folder for generated artifacts (only Alpine)"
    query = "Where are the generated artifacts on Alpine?"
    if problem == "different":
        y = y.replace("Alpine", "Linux")
    if problem == "scope":
        query = query.replace("Alpine", "Linux")
    if problem == "description":
        y = y.replace("Folder", "Prefix")
    if problem == "same":
        y = y.replace("only", "except")
    if problem == "secondary":
        query = "What was the setting?\n" + query
    children = {}
    atoms = {}
    for n, line in enumerate([x, y] + ([y] if problem == "duplicate" else [])):
        items, fresh = fixture([line], n=3 + n + (2 if problem == "page" and n else 0), start=n)
        atoms.update(fresh)
        parent = Box(id=str(n), kind="page", confidence="FALLBACK_PAGE", content_ids=items["p"]["ids"])
        children[n] = dict(parent=parent, span_ids=[n], row=Box(retrieval_text=line))
    if problem == "edge":
        children[0]["parent"].content_ids = [0, 9]
        atoms[9] = atoms[0]
    if problem == "absent":
        del children[1]
    prior = {0, 1} if problem == "old" else {0} if problem == "one" else set()
    if problem == "version":
        atoms[1].version_id = "x"
        with pytest.raises(ValueError, match="unbound_ranked_region"):
            list(qualifier_pair(None, children, list(reversed(children)), atoms, prior, query, "v", {}))
        return
    offers = list(qualifier_pair(None, children, list(reversed(children)), atoms, prior, query, "v", {}))
    if problem in ("", "one"):
        assert len(offers) == 1 and offers[0]["ids"] == [0, 1]
        assert offers[0]["continuation"] == dict(parent="1", anchor=1, ids=[1])
    else:
        assert not offers
