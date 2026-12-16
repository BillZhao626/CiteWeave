"""Only complete declarations and unambiguous, same-page examples may be offered."""

from types import SimpleNamespace as Box

import pytest
from test_passage_links import fixture

from citeweave.passage_linked_examples import linked_fences, parameter_examples


def children(lines, cut):
    _, atoms = fixture(lines)
    parent = Box(confidence="FALLBACK_PAGE", kind="page", id="p", content_ids=list(atoms))
    return {
        k: dict(parent=parent, span_ids=ids, row=Box(retrieval_text="\n".join(lines[i] for i in ids)))
        for k, ids in (("a", list(atoms)[:cut]), ("b", list(atoms)[cut:]))
    }, atoms


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "file",
        "old",
        "unranked",
        "not_a_link",
        "wrong_label",
        "not_a_header",
        "not_an_example",
        "gap",
        "unclosed",
        "two",
        "multiple_names",
        "other_scope",
        "rewrite",
        "injected",
        "incomplete_word",
    ],
)
def test_competing_tools_and_platforms(bad):
    lines = [
        "### For Oak",
        "Use [Pine](https://example.org/p) or",
        "[Maple](https://example.org/m):",
        "```",
        "pine fetch board",
        "```",
        "```",
        "maple fetch board",
        "```",
    ]
    query = "Which Oak command uses Maple?"
    if bad == "not_a_header":
        lines[0] = "Oak"
    if bad == "not_a_link":
        lines[2] = "Maple:"
    if bad == "wrong_label":
        lines[2] = "[Maples](https://example.org/m):"
    if bad == "not_an_example":
        lines[3] = "### Other OS"
    if bad == "file":
        lines[7] = "cat maple"
    if bad == "unclosed":
        lines[-1] = "..."
    if bad == "two":
        lines.extend(lines)
    if bad == "multiple_names":
        query = "Compare Pine and Maple on Oak."
    if bad == "other_scope":
        query = "On Oak use Pine? Can I also install Maple on Ash?"
    if bad == "rewrite":
        query = "How do I install it?\nFor Oak use Maple"
    if bad == "injected":
        lines[7] = "maple fetch board && echo ok"
    if bad == "incomplete_word":
        query = "Which command uses Maples on Oak?"
    c, a = children(lines, 3)
    if bad == "gap":
        a[7].evidence["block_id"] = "page-2-line-17-part-0"
    if bad == "unranked":
        del c["a"]
    prior = set(a) if bad == "old" else set()
    out = list(linked_fences(None, c, list(c), a, prior, query, "v", {}))
    if bad == "other_scope":
        assert len(out) == 1 and out[0]["ids"] == list(range(6))
    elif bad:
        assert not out
    else:
        assert out[0]["anchor"] == "b" and out[0]["ids"] == list(range(9))


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "competing",
        "other_call",
        "partial",
        "position",
        "unseen",
        "old",
        "header",
        "reversed",
        "heading",
        "one_word",
        "rewrite",
        "unbound",
        "no_keyword",
        "different_key",
    ],
)
def test_parameter_is_a_complete_record(bad):
    lines = [
        "@proj.library.cache",
        "@proj.other.trace",
        "``max_count`` parameter",
        "~~~~~~~~~~~~",
        "Control the total stored entries using the ``max_count`` parameter:",
        ".. code-block:: python",
        "@proj.library.cache(max_count=48)",
        "def sample(): ...",
    ]
    query = "Which argument limits the total entries?"
    if bad == "competing":
        lines += lines[2:]
    if bad == "other_call":
        lines[6] = "@other.cache(max_count=48)"
    if bad == "partial":
        lines.pop()
    if bad == "position":
        lines[6] = "@proj.library.cache(48)"
    if bad == "header":
        lines[4] = "The ``limit`` parameter sets the total entries:"
    if bad == "heading":
        lines[3] = " "
    if bad == "one_word":
        query = "Which argument limits the entries?"
    if bad == "rewrite":
        query = "What is the limit?\nWhich argument limits the total entries?"
    if bad == "no_keyword":
        query = "How many total entries?"
    if bad == "different_key":
        lines[6] = "@proj.library.cache(limit=48)"
    c, a = children(lines, 2)
    prior = {0, 1}
    if bad == "unbound":
        c["b"]["span_ids"].remove(4)
    if bad == "reversed":
        a[5].evidence["boxes"][0]["top"] = 0.0
    if bad == "unseen":
        prior.remove(0)
    if bad == "old":
        prior.update(a)
    out = list(parameter_examples(None, c, list(c), a, prior, query, "v", {}))
    if bad:
        assert not out
    else:
        assert out[0]["anchor"] == "b" and out[0]["ids"] == list(range(2, 8))
