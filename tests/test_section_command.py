"""Admitted headings and adjoining page examples. No provider needed."""

from types import SimpleNamespace as N

import pytest

from citeweave.passage_section_command import page_examples


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "missing",
        "reverse",
        "page",
        "part",
        "scope",
        "rank",
        "parent",
        "operand",
        "other",
        "multi",
        "wrap",
        "more",
        "other-query",
        "first",
    ],
)
def test_consecutive_example(bad):
    prior = {"heading", "bar"}
    lines = [
        "Printing tasks in batches",
        "=" * 25,
        "Printing tasks in batches requires a \x60show\x60 operation:",
        ".. code-block:: shell",
        "    $ tool show --all",
        "Another topic.",
    ]
    ids = ["heading", "bar", "lead", "directive", "cmd", "dedent"]
    if bad == "operand":
        lines[4] = "    $ tool list --all"
    if bad == "other":
        lines[0] = "A different operation"
    if bad == "wrap":
        lines[4] += " \\"
    if bad == "more":
        lines[5] = "    $ tool stop"
    if bad == "missing":
        prior.remove("bar")
    if bad == "first":
        prior.add("lead")
    atoms = {}
    for n, (key, line) in enumerate(zip(ids, lines)):
        p = 0 if n < 2 else (3 if bad == "page" else 1)
        i = n + 8 if n < 2 else n - 2
        if n == 4 and bad == "part":
            i += 1
        top = i * 20
        if n == 3 and bad == "reverse":
            top = 0
        atoms[key] = N(
            version_id="v2" if n == 4 and bad == "scope" else "v",
            text=line,
            evidence=dict(
                block_id=f"page-{p}-line-{i}-part-0", boxes=[dict(page_index=p, top=top, bottom=top + 6)]
            ),
        )
    reg = {k: dict(ids=s, owner=k, selected=set(s)) for k, s in (("left", ids[:2]), ("right", ids[2:]))}
    children = {k: dict(parent=N(kind="page", id=k), span_ids=r["ids"]) for k, r in reg.items()}
    if bad == "rank":
        children["right"]["span_ids"] = ids[2:4]
    if bad == "parent":
        children["left"]["parent"].kind = "partition"
    if bad == "multi":
        reg["other"] = {**reg["right"], "owner": "other"}
        children["other"] = dict(parent=N(kind="page", id="other"), span_ids=ids[2:])
    question = (
        "How can tool process tasks?"
        if bad != "other-query"
        else "Which tool can compile commands? How do I process tasks?"
    )
    proposals = list(page_examples(children, list(children), reg, atoms, prior, question))
    if bad:
        assert proposals == []
    else:
        assert [p["ids"] for p in proposals] == [ids[:-1]]
        assert proposals[0]["continuation"]["ids"] == ids[2:-1]
