"""Native source parts are logical containers, never synthetic PDF pages."""

import pytest
from test_evidence_selection import Counter, fixture

from citeweave.evidence_selection import page, select_evidence
from citeweave.office_parsing import REVISION


def native_fixture():
    ordered, candidates, children, repo, atoms = fixture(sources=1)
    for identity, atom in atoms.items():
        atom.evidence.update(
            boxes=[],
            normalizer_revision=REVISION,
            block_id="word/document.xml:/document/body/p[" + identity + "]",
        )
        if identity != "a0-2":
            atom.text = "short"
            atom.evidence["end_offset"] = len(atom.text)
    neighbors = repo.neighbors
    repo.neighbors = lambda seeds, radius=1: neighbors(seeds)
    return ordered, candidates, children, repo, atoms


def test_native_parent_expansion_uses_sealed_logical_membership():
    ordered, candidates, children, repo, atoms = native_fixture()
    assert page(atoms["a0-2"]) is None
    _, pack = select_evidence(ordered, candidates, children, repo, Counter())
    assert {span.evidence_id for span in pack.spans} == {"a0-0", "a0-1", "a0-2", "a0-3"}
    assert not any(span.cross_page for span in pack.spans)
    decisions = [d for d in pack.decisions if d.get("reason") == "native_logical_parent_expansion"]
    assert decisions and all(d["physical_pages"] == "NOT_APPLICABLE" for d in decisions)


def test_native_part_or_parent_boundary_cannot_be_added_as_same_page():
    ordered, candidates, children, repo, atoms = native_fixture()
    atoms["a0-0"].evidence["block_id"] = "word/header1.xml:/hdr/p[1]"
    children[ordered[0]]["parent"].content_ids.remove("a0-1")
    _, pack = select_evidence(ordered, candidates, children, repo, Counter())
    assert {span.evidence_id for span in pack.spans} == {"a0-2", "a0-3"}
    rejected = {
        d["evidence_id"] for d in pack.decisions if d.get("reason") == "native_parent_membership_limit"
    }
    assert rejected == {"a0-0", "a0-1"}


def test_native_sources_skip_physical_fallback_completion():
    ordered, candidates, children, repo, _ = native_fixture()
    _, pack = select_evidence(
        ordered,
        candidates,
        children,
        repo,
        Counter(),
        fallback_line_continuation=True,
        fallback_paragraph_completion=True,
        paragraph_budget_order=True,
    )
    assert any(d.get("reason") == "native_physical_fallback_not_applicable" for d in pack.decisions)
    assert not any(
        d.get("reason") in {"bounded_physical_paragraph_completion", "bounded_fallback_line_continuation"}
        for d in pack.decisions
    )


def test_empty_geometry_without_native_revision_is_not_silently_treated_as_native():
    _, _, _, _, atoms = fixture(sources=1)
    atoms["a0-2"].evidence["boxes"] = []
    with pytest.raises(IndexError):
        page(atoms["a0-2"])
