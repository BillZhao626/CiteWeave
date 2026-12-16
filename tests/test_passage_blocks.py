"""Synthetic two-list layouts for content and authorization boundaries."""

from copy import deepcopy
from types import SimpleNamespace as Obj

import pytest
from test_passage_links import fixture

from citeweave import passage_blocks as rules
from citeweave.passage_operands import admit_operand_anchor
from citeweave.retained_passages import BLOCKS, FACETS, REVISION


@pytest.mark.parametrize(
    "bad",
    ["", "partial", "source", "overlap", "rank", "switch", "pattern", "subject", "cut", "heading", "budget"],
)
def test_both_lists_with_literal_operand_and_a_known_end(bad):
    lines = [
        "Masks have special syntax. Example ``a``:",
        "* matches ``a``",
        "* rejects ``aa``",
        "Use ``c*r`` to match these:",
        "* ``cr``",
        "* ``car``",
        "This heading follows.",
    ]
    q = "For --only and --literal, which will expand data*?"
    if bad == "switch":
        q = q.replace("--only", "--literal")
    if bad == "pattern":
        q = q.replace("data*", "data")
    if bad == "cut":
        lines.pop()
    if bad == "heading":
        lines.insert(3, "# other")
    if bad == "partial":
        lines[4] = "* not complete"
    parts, a = fixture(lines)
    if bad == "source":
        a[1].version_id = "x"
    cached = {99: Obj(text="Read masks from console." if bad != "subject" else "Write cases here.")}
    prior = {99}
    if bad == "overlap":
        prior.add(4)
        cached[4] = a[4]
    if bad == "budget":
        cached.update(dict.fromkeys(range(100, 356)))
    repo = Obj(atoms=lambda keys: {e: a[e] for e in keys})
    child = dict(
        parent=Obj(id="u", kind="page", confidence="FALLBACK_PAGE", content_ids=parts["p"]["ids"]),
        span_ids=[2 if bad == "rank" else 3],
        row=Obj(retrieval_text=lines[3]),
    )
    out = rules.blocks(repo, {"k": child}, ["k"], cached, prior, q, "v", {})
    if bad == "source":
        with pytest.raises(ValueError):
            list(out)
    else:
        assert [v["ids"] for v in out] == ([list(range(6))] if not bad else [])


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "no_operation",
        "disabled",
        "first",
        "record",
        "extra",
        "head",
        "spans",
        "tail",
        "match",
        "dupe",
        "unknown",
        "version",
        "owner",
        "short",
    ],
)
def test_second_anchor_cannot_authorize_itself(bad):
    seeds = list("abcdefgh")
    base = dict(unit="option_scope", anchor="g", ids=["0", "1"], operation="--copy")
    ext = dict(
        unit=rules.UNIT,
        anchor="h",
        ids=list("234567"),
        records=[list("234"), ["5"], ["6", "7"]],
        matched=["5"],
    )
    proof = dict(reason=REVISION, profile=BLOCKS, original_seeds=seeds[:6], selected=[base, ext])
    rows = [Obj(seed_child_id="g" if n < 2 else "h", evidence_id=str(n)) for n in range(8)]
    cfg = Obj(structural_passage_selection=BLOCKS)
    if bad == "no_operation":
        base["operation"] = ""
    if bad == "disabled":
        cfg.structural_passage_selection = FACETS
    if bad == "first":
        proof["selected"].reverse()
    if bad == "record":
        ext["records"][0].reverse()
    if bad == "extra":
        proof["selected"].append(deepcopy(ext))
    if bad == "head":
        seeds[7] = "a"
    if bad == "spans":
        rows[-1].seed_child_id = "b"
    if bad == "tail":
        rows.reverse()
    if bad == "match":
        ext["matched"] = ["7"]
    if bad == "dupe":
        proof["selected"].insert(0, deepcopy(base))
    if bad == "unknown":
        ext["unit"] = "other"
    if bad == "version":
        proof["profile"] = FACETS
    if bad == "owner":
        base["anchor"] = "x"
    if bad == "short":
        ext["records"] = []
    pack = Obj(seed_child_ids=seeds, decisions=[proof], spans=rows)
    assert admit_operand_anchor(pack, cfg) == (not bad)
    assert rules.serialized_limit(pack, cfg) == (6400 if bad else 7168)
