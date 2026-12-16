"""Synthetic structure controls. No questions, identifiers or text from the evaluation."""

from types import SimpleNamespace as Box

import pytest

from citeweave.passage_boundaries import local, units


def examine(lines, question, anchor):
    ids = list(range(len(lines)))
    atoms = {n: Box(text=t) for n, t in enumerate(lines)}
    return list(local(ids, set(ids), atoms, {anchor}, question))


@pytest.mark.parametrize(
    "lines,question,anchor,kind",
    [
        (
            ["   .. classmethod:: Dial.apply(key)", "      Update one field."],
            "What are the arguments to apply?",
            1,
            "schema_declaration",
        ),
        (
            ["Metrics for progress:", "| hours | stops |", "|:--|---:|"],
            "Which progress columns?",
            0,
            "table_columns",
        ),
        (
            [".. code-block:: console", "    $ demo fetch a.ndjson"],
            "How can I request a.ndjson?",
            0,
            "declared_command",
        ),
        (
            ["Stale values in a catalogue", "are ignored."],
            "When are catalogue rows ignored?",
            1,
            "predicate_subject",
        ),
    ],
)
def test_boundary(lines, question, anchor, kind):
    assert examine(lines, question, anchor) == [(kind, list(range(len(lines))))]
    assert not examine(lines, "What is missing here?", anchor)


def test_reject_incomplete_or_foreign_context():
    assert not examine(
        [".. code-block:: console", "    $ demo fetch a.ndjson", "      --truncated"], "request a.ndjson?", 0
    )
    assert not examine(["Progress metrics:", "| a | b |", "|:--|"], "Which progress metrics?", 0)
    assert not examine(["A catalogue ended.", "are ignored."], "When are catalogue rows ignored?", 1)


@pytest.mark.parametrize(
    "other,gap,prefix,expected",
    [
        (False, 1, "demo get", True),
        (True, 1, "demo get", False),
        (False, 2, "demo get", False),
        (False, 1, "demo list", False),
    ],
)
def test_command_continuity(other, gap, prefix, expected, monkeypatch):
    from citeweave import passage_boundaries as pb

    rows = ["Use [Depot](https://example.org):", "demo get alpha", prefix + " beta", "```"]
    atoms = {
        i: Box(
            text=t,
            version_id=str(other and i >= 2),
            page=1 if i < 2 else 1 + gap,
            evidence={"boxes": [{"top": 12 if i < 2 else 1}]},
        )
        for i, t in enumerate(rows)
    }
    monkeypatch.setattr(pb, "page", lambda x: x.page)
    regions = {i: dict(ids=[i, i + 1], selected={i, i + 1}) for i in (0, 2)}
    assert bool(list(units(regions, atoms, {2, 3}, "How to invoke Depot?"))) == expected


@pytest.mark.parametrize(
    "q,want",
    [
        ("Which --spin option?", ["flag_definition"]),
        ("Which option differs in precision?", ["paired_options"]),
        ("What is the maximum?", []),
    ],
)
def test_flag_pairs_and_no_irrelevant_neighbor(q, want, monkeypatch):
    from citeweave import passage_boundaries as pb

    lines = [
        "* ``--spin``: turn actively.",
        "- ``--count`` Reports count",
        "- ``--measure`` Same as ``--count`` but changes precision",
        "Flags include ``--measure``.",
    ]
    atoms = {i: Box(text=val) for i, val in enumerate(lines)}
    monkeypatch.setattr(pb, "page", lambda _: 0)
    regions = {"self": dict(ids=list(atoms), selected=set(atoms))}
    assert [k for pid, k, group in pb.definitions(regions, atoms, {3}, q)] == want
