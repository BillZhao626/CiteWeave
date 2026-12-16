"""Synthetic evidence. Check identity and matching, never run the code from the fixtures."""

from types import SimpleNamespace as Obj

import pytest
from test_passage_links import fixture
from test_passage_related import pages

from citeweave import passage_facets as units


@pytest.mark.parametrize("table", [True, False])
@pytest.mark.parametrize(
    "bad", ["", "overlap", "stale", "break", "other", "unranked", "budget", "partial", "single", "jump"]
)
def test_ranked_entry_pair(table, bad):
    lines = (
        ["| ``P`` | process started |", "+---+------+", "| ``Q`` | display blank |"]
        if table
        else [" CLOUD_USER_NAME   User name for cloud", " CLOUD_USER_ROLE   Cloud user role"]
    )
    if bad == "other":
        lines[-1] = lines[-1].replace("display", "sign").replace("CLOUD_", "STORE_")
    if bad == "break":
        lines.insert(1, "next section")
    regions, atoms = fixture(lines)
    ids = regions["p"]["ids"]
    if bad == "stale":
        atoms[ids[-1]].version_id = "other"
    if bad == "jump":
        atoms[ids[-1]].evidence["block_id"] = "page-2-line-8-part-0"
    repo = Obj(atoms=lambda keys: {i: atoms[i] for i in keys if i != 1 or bad != "partial"})
    child = dict(
        parent=Obj(id="p", content_ids=ids, confidence="FALLBACK_PAGE", kind="page"),
        row=Obj(retrieval_text=lines[0]),
        span_ids=ids[:1],
    )
    focus = "legend for process and display" if table else "fields for cloud user name and role"
    if bad == "single":
        focus = focus.replace("display", "image").replace("role", "time")
    it = units.definitions(
        repo,
        {"k": child},
        [] if bad == "unranked" else ["k"],
        dict.fromkeys(range(10, 266)) if bad == "budget" else {},
        {0} if bad == "overlap" else set(),
        focus,
        "v",
        {},
    )
    if bad in ("partial", "stale"):
        with pytest.raises(ValueError):
            list(it)
    else:
        assert [v["ids"] for v in it] == ([ids] if not bad else [])


@pytest.mark.parametrize("bad", ["", "call", "definition", "alias", "other", "seen", "split"])
def test_effect_and_callee_keep_separate_anchors(bad):
    r, a, c = pages(
        ["    async def load(buf):", "        print('load')"],
        ["        await alloc(buf)", "        print('ok')", "    def next_step():"],
    )
    x, y = fixture(
        [
            "When the pipe fills, :exc:`NoSpace` is raised.",
            "It is best to stop recording and start clean-up if :exc:`NoSpace` is caught.",
        ],
        start=6,
        parent="s",
        n=6,
    )
    c["s"] = dict(parent=Obj(kind="page"))
    r.update(x)
    a.update(y)
    q = "Calling load(1), what is awaited at await and what cleanup is advised if caught?"
    if bad == "call":
        q = q.replace("load(1)", "load")
    if bad == "definition":
        a[0].text = a[0].text.replace("load", "other")
    if bad == "alias":
        a[7].text = a[7].text.replace("NoSpace", "Full")
    if bad == "other":
        q = q.replace("cleanup", "logging")
    if bad == "split":
        a[7].evidence["block_id"] = "page-6-line-9-part-0"
    results = list(units.call_and_rule(r, c, a, {7} if bad == "seen" else set(), q))
    assert ([0, 1, 2, 3] in [v["ids"] for v in results]) == (bad not in {"call", "definition"})
    assert any(v["unit"] == "linked_consequence" for v in results) == (bad in {"", "definition"})


@pytest.mark.parametrize("bad", ["", "prefix", "cut", "token", "jump", "missing"])
@pytest.mark.parametrize("template", [False, True])
def test_intro_binds_complete_example(bad, template):
    lines = ["For templated builds, use this list", "option:", "```sh", "build --mode '{backend}'", "```"]
    q = "How are templated builds done with backend?" if template else "When should I use --mode?"
    r, a = fixture(lines)
    if not template:
        a[0].text = "For templated builds, use this --mode"
    if bad == "prefix":
        a[1].text = "option."
    if bad == "cut":
        a[4].text = ""
    if bad == "token":
        a[3].text = "build --modes '{other}'"
    if bad == "jump":
        a[3].version_id = "old"
    if bad == "missing":
        r["p"]["selected"].remove(0)
    got = list(units.fenced(r, a, set() if template else {2, 3, 4}, q))
    assert [x["ids"] for x in got] == ([list(range(5))] if not bad else [])
