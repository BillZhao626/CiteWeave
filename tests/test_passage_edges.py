"""The source can continue on a ranked page. Neither ranking nor topical overlap alone suffices."""

from types import SimpleNamespace as Obj

import pytest

from citeweave.passage_edges import edges
from citeweave.retained_passages import join


def atom(s, p, row, top, v=1):
    return Obj(
        text=s,
        version_id=v,
        evidence=dict(
            block_id=f"page-{p}-line-{row}-part-0", boxes=[dict(page_index=p, top=top, bottom=top + 0.01)]
        ),
    )


def examples():
    atoms = {
        "a": atom("Workers can join the session", 2, 32, 0.91),
        "b": atom("until the final task has", 3, 2, 0.09),
        "c": atom("completed.", 3, 3, 0.14),
        "d": atom("### Offline packages (BSD)", 3, 4, 0.19),
        "e": atom("Download a signed archive.", 3, 5, 0.23),
    }

    def reg(k, ids):
        return dict(owner=k, ids=list(ids), rank=dict.fromkeys(ids, 1), selected=set(ids))

    regions = {"p": reg("first", "a"), "q": reg("next", "bcde")}
    children = {r["owner"]: dict(parent=Obj(id=k, kind="page")) for k, r in regions.items()}
    return regions, children, atoms, {"a"}


@pytest.mark.parametrize(
    "problem",
    [
        "",
        "other",
        "closed",
        "page",
        "fragment",
        "partition",
        "reversed",
        "gap",
        "unread",
        "topic",
        "header",
        "unrelated",
        "duplicate",
        "prior",
    ],
)
def test_page_continuation(problem):
    r, c, a, p = examples()
    q = "When can workers join?"
    if problem == "other":
        a["b"].version_id = 2
    if problem == "closed":
        a["a"].text += "."
    if problem == "page":
        a["b"] = atom(a["b"].text, 4, 2, 0.09)
    if problem == "fragment":
        a["c"].text = "completed and"
    if problem == "partition":
        c["first"]["parent"].kind = "partition"
    if problem == "reversed":
        a["c"] = atom("completed.", 3, 3, 0.07)
    if problem == "gap":
        a["c"] = atom("completed.", 3, 4, 0.14)
    if problem == "unread":
        r["q"]["selected"].remove("b")
        del a["b"]
    if problem == "topic":
        q = "When is the first task queued?"
    if problem == "header":
        a["b"].text = "# Worker assistance."
    if problem == "unrelated":
        q = "Are workers eligible?"
    if problem == "duplicate":
        r["z"] = r["q"]
    if problem == "prior":
        p.add("b")
    matches = list(edges(r, c, a, p, q))
    if problem:
        assert not matches
    else:
        assert len(matches) == 1
        entry = matches[0]
        assert (entry["unit"], entry["parent"], entry["anchor"]) == ("page_sentence", "q", "next")
        assert join(["k", "a", "d"], entry["ids"]) == list("kabcd")


@pytest.mark.parametrize(
    "problem",
    ["", "heading_only", "body_only", "unranked", "gap", "other", "list", "short", "already", "code"],
)
def test_requested_heading_and_its_prose(problem):
    r, c, a, p = examples()
    q = "How can I download offline packages on BSD?"
    if problem == "heading_only":
        q = "Why offline packages on BSD?"
    if problem == "body_only":
        q = "How do I download a BSD kernel?"
    if problem == "unranked":
        r["q"]["rank"].pop("d")
    if problem == "gap":
        a["e"] = atom(a["e"].text, 3, 6, 0.23)
    if problem == "other":
        a["d"].version_id = 2
    if problem == "list":
        a["e"].text = "* download it."
    if problem == "short":
        a["e"].text = "Download the"
    if problem == "already":
        p.add("d")
    if problem == "code":
        r["q"]["code_only"] = True
    matches = list(edges(r, c, a, p, q))
    assert [v["ids"] for v in matches] == ([] if problem else [["d", "e"]])
