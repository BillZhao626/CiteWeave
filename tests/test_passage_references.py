"""Verify counterexamples using invented code and text only."""

import pytest
from test_passage_links import fixture

from citeweave.passage_references import references


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "gap",
        "different",
        "definition",
        "call",
        "unread",
        "duplicate",
        "cut",
        "dedent",
        "other_version",
        "partial",
        "other_request",
        "code_only",
        "indirect",
        "omitted",
    ],
)
def test_following_explanation(fault):
    rows = [
        ".. code-block:: python",
        "    def consume():",
        "        if permitted():",
        "            client.drain()",
        ".. code-block:: python",
        "    def archive():",
        "        client.drain()",
        "Here is an explanation.",
        "In \x60\x60consume\x60\x60 the :func:\x60client.drain\x60 call",
        "stops processing immediately.",
    ]
    if fault == "different":
        rows[8] = rows[8].replace("consume", "render")
    if fault == "indirect":
        rows[8] = rows[8].replace("client.", "")
    if fault == "duplicate":
        rows[5] = rows[1]
    if fault == "dedent":
        rows[3] = rows[3][8:]
    if fault == "partial":
        rows[9] = rows[9].rstrip(".")
    if fault == "omitted":
        rows[0] = "text"
    r, a = fixture(rows)
    prior = {1, 2, 3}
    if fault == "gap":
        a[5].evidence["block_id"] = "page-2-line-6-part-0"
    if fault == "definition":
        prior.remove(1)
    if fault == "call":
        prior.remove(3)
    if fault == "other_version":
        a[5].version_id = "other"
    if fault == "unread":
        r["p"]["selected"].remove(5)
    if fault == "cut":
        r["p"]["selected"].remove(9)
    if fault == "code_only":
        r["p"]["code_only"] = True
    q = (
        "Which function uses permitted()?"
        if fault == "other_request"
        else "What happens after permitted() passes?"
    )
    if not fault:
        for other in (
            "What happens with --override?",
            "What happens with client.drain()?",
            "Why does lib.permitted() differ?",
            "What happens in archive()?",
        ):
            assert not list(references(r, a, prior, other))
        assert not list(references(r, a, {1, 3}, q))
        assert list(references(r, a, prior, "What happens when consume() runs?"))
    result = list(references(r, a, prior, q))
    assert [v["ids"] for v in result] == ([] if fault else [[8, 9]])
