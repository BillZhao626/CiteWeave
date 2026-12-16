"""Local fixtures only. Prove boundaries and the seventh anchor, not answer quality."""

from copy import deepcopy
from types import SimpleNamespace as Obj

import pytest
from test_passage_links import fixture
from test_passage_related import pages

from citeweave import passage_operands as op
from citeweave.retained_passages import OPERANDS, REVISION


@pytest.mark.parametrize("bad", ["", "name", "dup", "cut", "rank", "stale", "gap", "split", "prior", "more"])
def test_all_values_unique_in_one_list(bad):
    rows = [
        "* ``--filter keep``: use records",
        "  without changes.",
        "* ``--filter drop``: hide all records.",
        "Next option.",
    ]
    q = "Compare --filter keep with --filter drop."
    if bad == "name":
        q = q.replace("keep", "other")
    if bad == "more":
        q += " And --filter none."
    if bad == "dup":
        rows *= 2
    if bad == "cut":
        rows.pop()
    if bad == "split":
        rows[1] = "Footnote."
    r, a = fixture(rows)
    if bad == "rank":
        r["p"]["rank"].pop(2)
    if bad == "stale":
        a[1].version_id = "x"
    if bad == "gap":
        a[2].evidence["block_id"] = "page-2-line-6-part-0"
    values = list(op.choices(r, a, {1} if bad == "prior" else set(), q))
    assert len(values) == int(not bad)
    if values:
        assert values[0]["records"] == [[0, 1], [2]]


@pytest.mark.parametrize(
    "bad", ["", "unsupported", "platform", "option", "cut", "rank", "seen", "end", "version"]
)
def test_constraints_travel_with_the_requested_platform_and_switch(bad):
    r, a = fixture(
        ["Load --persist early.", ".. warning:: --persist is not supported", "  on Alpha.", "More notes."]
    )
    q = "Does --persist work on Alpha?"
    if bad == "unsupported":
        a[1].text = a[1].text.replace("not ", "")
    if bad == "platform":
        q = q.replace("Alpha", "Beta")
    if bad == "option":
        a[0].text = "Load --persist2."
    if bad == "cut":
        r["p"]["selected"].remove(3)
    if bad == "rank":
        r["p"]["rank"].pop(1)
    if bad == "end":
        a[2].text = a[2].text[:-1]
    if bad == "version":
        a[2].version_id = "x"
    assert bool(list(op.platform_notes(r, a, {0, 1} if bad == "seen" else {0}, q))) == (not bad)


@pytest.mark.parametrize("bad", ["", "prior", "version", "other", "cut", "dup", "dash"])
def test_definition_must_be_unique_and_relevant(bad):
    rows = ["The ``--copy`` option reads", "a batch. This option works with ``-next``."]
    r, a = fixture(rows * 2 if bad == "dup" else rows)
    if bad == "version":
        a[1].version_id = "other"
    if bad == "cut":
        r["p"]["selected"].remove(1)
    q = "What option takes -next?"
    if bad == "dash":
        q = q.replace("-next", "-next-new")
    if bad == "other":
        q = "How about --move and --rename?"
    prior = {1} if bad != "prior" else set()
    assert len(list(op.scope_of_option(r, a, prior, q))) == int(not bad)
    if not bad:
        assert list(op.scope_of_option(r, a, set(), "Compare --copy and --move."))


@pytest.mark.parametrize(
    "bad", ["", "other", "arg", "jump", "stale", "partial", "seen", "query", "name", "call", "close"]
)
def test_caller_needs_full_call_relation(bad):
    r, a, c = pages(
        ["    async def receive(msg):", "        print('read')"],
        [
            "        await emit(msg)",
            "        print('ok')",
            "    def result():",
            "        receive('hello')",
            "    result()",
        ],
    )
    q = "Use receive(2) in result"
    if bad == "other":
        a[5].text = "        other(2)"
    if bad == "arg":
        a[2].text = "        await emit(x)"
    if bad == "jump":
        a[5].evidence["block_id"] = "page-3-line-8-part-0"
    if bad == "stale":
        a[5].version_id = "old"
    if bad == "partial":
        r["q"]["selected"].remove(6)
    if bad == "query":
        q = q.replace("receive(2)", "receive")
    if bad == "name":
        q = q.replace("result", "results")
    if bad == "call":
        a[6].text = "    other()"
    if bad == "close":
        a[6].text = "    result("
    out = list(op.caller(r, c, a, {4} if bad == "seen" else set(), q))
    assert len(out) == int(not bad)
    if out:
        assert out[0]["ids"] == list(range(6))
        assert out[0]["continuation"]["ids"] == [2, 3, 4, 5]


def test_seventh_anchor_is_a_single_bound_operation_and_does_not_grant_other_profiles_an_extension():
    seeds = list("abcdefg")
    rows = [Obj(seed_child_id="g", evidence_id=i) for i in (1, 2)]
    proof = dict(
        reason=REVISION,
        profile=OPERANDS,
        original_seeds=seeds[:6],
        selected=[dict(unit="option_scope", anchor="g", ids=[1, 2], operation="--copy")],
    )
    cfg = Obj(structural_passage_selection=OPERANDS)

    def ok(x):
        return op.admit_operand_anchor(Obj(seed_child_ids=seeds, decisions=[x], spans=rows), cfg)

    assert ok(proof)
    for field, val in [
        ("anchor", "a"),
        ("unit", "other"),
        ("ids", [2, 1]),
        ("operation", ""),
        ("continuation", None),
    ]:
        other = deepcopy(proof)
        other["selected"][0][field] = val
        assert not ok(other)
    proof["selected"] = [
        dict(
            unit="function_context",
            anchor="a",
            ids=[0, 1, 2],
            caller="read",
            callee="emit",
            continuation=dict(anchor="g", ids=[1, 2]),
        )
    ]
    assert ok(proof)
    cfg.structural_passage_selection = "retain-related-v4"
    assert not ok(proof)
