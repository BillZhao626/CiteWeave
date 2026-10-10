"""Original line fixtures exercise physical continuation admission and fail-closed limits."""

from copy import deepcopy
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from citeweave.fallback_continuation import fallback_continuation


def lines():
    version, artifact, parent = uuid4(), uuid4(), uuid4()
    atoms = {
        "a": NS(
            text="The receiver must keep the",
            version_id=version,
            evidence={"boxes": [{"page_index": 0, "top": 0.1, "bottom": 0.12}]},
        ),
        "b": NS(
            text="   original message intact.",
            version_id=version,
            evidence={"boxes": [{"page_index": 0, "top": 0.13, "bottom": 0.15}]},
        ),
    }
    node = NS(id=parent, confidence="FALLBACK_PAGE", content_ids=["a", "b"])
    row = NS(version_id=version, artifact_id=artifact, parent_node_id=parent, ordinal=0)
    child = {"row": row, "parent": node, "span_ids": ["a"]}
    nxt = {"row": deepcopy(row), "parent": node, "span_ids": ["b"]}
    nxt["row"].ordinal = 1
    return child, nxt, atoms


def test_next_unfinished_line_is_projected_whole():
    child, nxt, atoms = lines()
    assert fallback_continuation(child, nxt, atoms) == ["b"]
    assert atoms["b"].text == "   original message intact."


@pytest.mark.parametrize(
    "change",
    [
        "terminal",
        "heading",
        "page",
        "gap",
        "overlap",
        "ordinal",
        "membership",
        "version",
        "artifact",
        "parent",
        "confidence",
    ],
)
def test_ambiguous_or_wrong_scope_continuation_is_rejected(change):
    child, nxt, atoms = lines()
    if change == "terminal":
        atoms["a"].text += "."
    elif change == "heading":
        atoms["b"].text = "NEXT SECTION"
    elif change == "page":
        atoms["b"].evidence["boxes"][0]["page_index"] = 1
    elif change == "gap":
        atoms["b"].evidence["boxes"][0]["top"] = 0.5
    elif change == "overlap":
        atoms["b"].evidence["boxes"][0]["top"] = 0.1
    elif change == "ordinal":
        nxt["row"].ordinal = 2
    elif change == "membership":
        child["parent"].content_ids = ["a", "missing", "b"]
    elif change == "version":
        nxt["row"].version_id = uuid4()
    elif change == "artifact":
        nxt["row"].artifact_id = uuid4()
    elif change == "parent":
        nxt["row"].parent_node_id = uuid4()
    elif change == "confidence":
        child["parent"].confidence = "VERIFIED_RULE"
    assert fallback_continuation(child, nxt, atoms) == []
