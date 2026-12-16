"""Synthetic examples and counterexamples with artificial identities."""

from types import SimpleNamespace as Obj

import pytest
from test_passage_links import fixture

from citeweave.passage_lookups import lookups


@pytest.mark.parametrize("fault", ["", "missing", "gap", "same", "one", "unranked", "unknown", "columns"])
def test_reverse_lookup(fault):
    r, a = fixture(
        [
            "| \x60!\x60 | error encountered |",
            "+---+---+",
            "| \x60Y\x60 | active |",
            "+---+---+",
            "| \x60*\x60 | reset pending |",
        ]
    )
    q = "Which symbols distinguish error and reset?"
    if fault == "missing":
        r["p"]["selected"].remove(2)
    if fault == "gap":
        a[2].evidence["block_id"] = "page-2-line-8-part-0"
    if fault == "same":
        a[0].text = "| \x60*\x60 | error |"
    if fault == "one":
        q = "Which symbols denote reset?"
    if fault == "unranked":
        del r["p"]["rank"][4]
    if fault == "unknown":
        q = "What happened after the reset error?"
    if fault == "columns":
        a[2].text = "| \x60X\x60 | one | more |"
    result = list(lookups({}, r, a, set(), q))
    assert len(result) == int(not fault)
    if result:
        assert result[0]["ids"] == list(range(5))


@pytest.mark.parametrize("fault", ["", "missing", "same", "unrelated", "quote", "cut", "other", "rank"])
def test_paired_commands(fault):
    r, a = fixture(
        ["\x60\x60\x60sh", "run -s 'read first'", "\x60\x60\x60", "\x60\x60\x60", "run -t 'read second'"]
    )
    children = {"p": {"parent": Obj(kind="page")}}
    if fault == "missing":
        r["p"]["selected"].remove(1)
    if fault == "same":
        a[4].text = "run -s 'read second'"
    if fault == "unrelated":
        a[4].text = "run -t 'append other'"
    if fault == "quote":
        a[4].text = "run -s 'notclosed 'read second'"
    if fault == "cut":
        children["p"]["parent"].kind = "partition"
    if fault == "other":
        a[4].text = "other -t 'read second'"
    if fault == "rank":
        del r["p"]["rank"][1]
    result = list(lookups(children, r, a, {0, 1, 2}, "Which read commands?"))
    assert len(result) == int(not fault)
    assert not list(lookups(children, r, a, {0, 1, 2}, "Which read command?"))
    if result:
        assert result[0]["ids"] == [3, 4]


@pytest.mark.parametrize("fault", ["", "gap", "partial", "unasked", "unknown", "dedent", "split"])
def test_separate_records(fault):
    x = [".. code-block:: console", "  $ show alpha.dat", "  log", "  Sent: 8", "  Read: 3", "  done", "End."]
    r, a = fixture(x + x)
    a[8].text = "  $ show --plain"
    q = "In the alpha.dat and --plain examples give the results"
    if fault == "gap":
        for i in [10, 11, 12]:
            a[i].evidence["block_id"] = f"page-2-line-{i + 1}-part-0"
    if fault == "partial":
        r["p"]["selected"].remove(11)
    if fault == "unasked":
        q = "List results for alpha.dat"
    if fault == "unknown":
        a[8].text = "  $ show alpha.dat"
    if fault == "dedent":
        a[11].text = "Marker"
    if fault == "split":
        a[10].evidence["block_id"] = "page-2-line-10-part-1"
    out = list(lookups({}, r, a, {3, 4, 8, 9}, q))
    units = {x["unit"]: x["ids"] for x in out}
    if fault == "gap":
        assert units == {"named_invocation": [1, 2, 3], "ranked_field_list": [10, 11, 12]}
    elif fault == "split":
        assert units == {"named_invocation": [1, 2, 3]}
    elif fault:
        assert not units
    else:
        assert units == {"named_invocation": [1, 2, 3], "console_summary": [9, 10, 11, 12]}


@pytest.mark.parametrize("fault", ["", "unseen", "gap", "duplicate", "no_output", "wrong_call", "not_prior"])
def test_footer_requires_same_named_example(fault):
    r, a = fixture(
        [
            "async def build():",
            "  try:",
            "    work()",
            "  finally:",
            "    flush()",
            "tasks.go(build())",
            "Expected:",
            ".. code-block:: text",
        ]
    )
    if fault == "unseen":
        r["p"]["selected"].remove(0)
    if fault == "gap":
        a[4].evidence["block_id"] = "page-2-line-99-part-0"
    if fault == "duplicate":
        a[1].text = a[0].text
    if fault == "no_output":
        a[7].text = "More"
    if fault == "wrong_call":
        a[5].text = "tasks.go(rebuild())"
    out = list(lookups({}, r, a, {7} if fault == "not_prior" else {3}, "Which call starts build?"))
    assert len(out) == int(not fault)
    if out:
        assert out[0]["ids"] == [3, 4, 5]
