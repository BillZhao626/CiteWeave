import json
from types import SimpleNamespace as NS

import pytest

from citeweave.fallback_markdown_opening import (
    append_markdown_opening,
    markdown_opening_receipt,
    verify_markdown_opening,
)
from citeweave.query_evidence import EvidencePack, PackSpan


def example():
    texts = {
        "title": (2, 52, "### Output formats"),
        "summary": (2, 53, "This command exports plain text and Markdown."),
        "subsection": (3, 3, "#### Markdown"),
        "option": (3, 4, "Use `--format-markdown <file>` to render a table:"),
        "later": (3, 16, "### Separate topic"),
    }
    atoms = {
        key: NS(
            version_id="v",
            text=text,
            evidence=dict(block_id=f"page-{page}-line-{line}-part-0", start_offset=0, end_offset=len(text)),
        )
        for key, (page, line, text) in texts.items()
    }

    def child(id, content, spans):
        return dict(
            parent=NS(
                id=id, kind="page", confidence="FALLBACK_PAGE", parent_node_id="root", content_ids=content
            ),
            row=NS(version_id="v", artifact_id="a"),
            span_ids=spans,
            binding=NS(document_id="d", version_id="v"),
        )

    children = {
        "left": child("p2", ["title", "summary"], ["title", "summary"]),
        "right": child("p3", ["subsection", "option", "later"], ["later"]),
    }
    base = ["title", "summary", "later"]
    spans = [
        PackSpan(
            label=f"E{i}",
            evidence_id=e,
            document_id="d",
            version_id="v",
            seed_child_id="left" if i < 3 else "right",
            parent_id="p2" if i < 3 else "p3",
            origin="seed",
            cross_page=False,
            budget_before=0,
            budget_after=80,
        )
        for i, e in enumerate(base, 1)
    ]
    prompt = json.dumps(
        dict(
            sources=[dict(source="S1")],
            source_gaps=[],
            evidence=[dict(label=s.label, source="S1", text=atoms[s.evidence_id].text) for s in spans],
        ),
        separators=(",", ":"),
    )
    pack = EvidencePack(
        evidence_mode="single",
        spans=spans,
        seed_child_ids=["left", "right"],
        source_coverage=dict(requested=[], eligible=["d"], selected=["d"], missing=[], coverage_unmet=False),
        seed_chars=sum(len(atoms[e].text) for e in base),
        seed_spans=3,
        seed_tokens=64,
        added_chars=0,
        serialized_chars=len(prompt),
        serialized_tokens=120,
        prompt_json=prompt,
        decisions=[],
    )
    return pack, [atoms[e] for e in base], children, atoms


def test_opening_keeps_original_seed_and_citation_prefix_and_has_replayable_source_proof():
    pack, chunks, children, atoms = example()
    expanded, result = append_markdown_opening(
        pack, chunks, children, atoms, NS(count=lambda _: [{"bge": 180}])
    )
    assert expanded.spans[: len(pack.spans)] == pack.spans
    assert result == [*chunks, atoms["subsection"], atoms["option"]]
    assert expanded.seed_child_ids == pack.seed_child_ids
    receipt = markdown_opening_receipt(expanded)
    repo = NS(atoms=lambda ids: {e: atoms[e] for e in ids})
    verify_markdown_opening(repo, expanded, children, receipt)
    atoms["option"].text = "Use `--other` to render a table:"
    with pytest.raises(ValueError, match="markdown_opening_source_identity"):
        verify_markdown_opening(repo, expanded, children, receipt)


@pytest.mark.parametrize(
    "bad", ["title_level", "different_version", "different_parent", "page_gap", "budget"]
)
def test_opening_cannot_cross_unproven_boundaries_or_change_budget(bad):
    pack, chunks, children, atoms = example()
    if bad == "title_level":
        atoms["subsection"].text = "### Markdown"
    if bad == "different_version":
        children["right"]["row"].version_id = "other"
    if bad == "different_parent":
        children["right"]["parent"].parent_node_id = "other"
    if bad == "page_gap":
        atoms["subsection"].evidence["block_id"] = "page-4-line-3-part-0"
        atoms["option"].evidence["block_id"] = "page-4-line-4-part-0"
    tokenizer = NS(count=lambda _: [{"bge": 2049 if bad == "budget" else 160}])
    assert append_markdown_opening(pack, chunks, children, atoms, tokenizer) == (pack, chunks)
