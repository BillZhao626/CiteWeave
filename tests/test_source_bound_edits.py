import json

import pytest
from test_a12_research import citation

from citeweave.evaluation.foundation.source_bound_edits import bind_local_edits, local_edit_messages

QUESTION = "Explain which actor receives the payload."
DRAFT = (
    "1. Keep this premise [E1].\n\n2. The server receives the payload [E2].\n\n3. Keep this conclusion [E1]."
)


def sources():
    return (
        citation("The unchanged premise and conclusion.", label="E1"),
        citation("The proxy receives the payload from the server.", label="E2"),
        citation("A different original paragraph.", label="E3"),
    )


def proposal(**overrides):
    edit = dict(
        category="SOURCE_CONTRADICTION",
        paragraph=2,
        request_excerpt="which actor receives",
        draft_excerpt="The server receives the payload [E2]",
        replacement="The proxy receives the payload from the server [E2]",
        evidence=[dict(label="E2", quote="The proxy receives the payload from the server.")],
    )
    return json.dumps(dict(edits=[{**edit, **overrides}]))


def test_local_edit_preserves_protected_draft_and_exact_evidence():
    cite = sources()
    wire = json.loads(local_edit_messages(QUESTION, DRAFT, cite)[1]["content"])
    assert [x["cited_labels"] for x in wire["paragraphs"]] == [["E1"], ["E2"], ["E1"]]
    assert [x["label"] for x in wire["cited_evidence"]] == ["E1", "E2"]
    assert [x["label"] for x in wire["other_visible_evidence"]] == ["E3"]
    r = bind_local_edits(proposal(), question=QUESTION, draft=DRAFT, citations=cite)
    assert r.text == DRAFT.replace(
        "The server receives the payload", "The proxy receives the payload from the server"
    )
    assert r.proof["edit_audit"]["unchanged_bytes"] == "ALL_OUTSIDE_REPORTED_UNAMBIGUOUS_FINDINGS"
    assert r.proof["semantic_support"].startswith("NOT_CERTIFIED")
    assert bind_local_edits('{"edits":[]}', question=QUESTION, draft=DRAFT, citations=cite).text == DRAFT


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"paragraph": 1}, "local_edit_excerpt_unbound"),
        ({"paragraph": 4}, "local_edit_paragraph_unbound"),
        ({"category": "REQUIRED_CONTENT_MISSING"}, "local_edit_omission_must_preserve_excerpt"),
        ({"evidence": [{"label": "E2", "quote": "Edited original"}]}, "generation_review_evidence_unbound"),
        (
            {"replacement": "The proxy receives the payload [E3]"},
            "generation_review_new_reference_without_binding",
        ),
    ],
)
def test_local_edit_rejects_unbound_region_or_quote(changes, error):
    with pytest.raises(ValueError, match=error):
        bind_local_edits(proposal(**changes), question=QUESTION, draft=DRAFT, citations=sources())
