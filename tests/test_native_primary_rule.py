"""Original miniature source controls; never model or technical-quality scores."""

from copy import deepcopy

import pytest
from test_evidence_selection import Counter, fixture

from citeweave.evidence_selection import select_evidence


def native_fixture():
    ordered, candidates, children, repo, atoms = fixture(sources=1)
    texts = ["Original rule", "if confirmed:", "primary condition " * 16, "else:", "use the other outcome"]
    for n, atom in enumerate(atoms.values()):
        atom.text = texts[n]
        atom.evidence.update(
            boxes=[],
            block_id=f"word/document.xml:paragraph:{n}",
            start_offset=0,
            end_offset=len(atom.text),
            normalizer_revision="native-ooxml-source-locators-v1",
        )
    children[ordered[0]]["parent"].kind = "native_section"
    return ordered, candidates, children, repo, atoms


def test_complete_primary_native_if_else_precedes_optional_neighbor_prefixes():
    ordered, candidates, children, repo, _ = native_fixture()
    _, old = select_evidence(ordered, deepcopy(candidates), children, repo, Counter())
    chunks, new = select_evidence(
        ordered, deepcopy(candidates), children, repo, Counter(), native_parent_completion=True
    )
    assert "a0-4" not in {s.evidence_id for s in old.spans}
    assert {s.evidence_id for s in new.spans} == set(children[ordered[0]]["parent"].content_ids)
    assert new.seed_child_ids == old.seed_child_ids and new.seed_chars == old.seed_chars
    assert {s.evidence_id for s in old.spans if s.origin == "seed"} <= {s.evidence_id for s in new.spans}
    assert any(c.text == "use the other outcome" for c in chunks)
    proof = next(d for d in new.decisions if d.get("reason") == "bounded_native_primary_parent_v1")
    assert proof["retained"] and not proof["cap_increased"]
    assert new.serialized_tokens <= 2048 and len(new.spans) <= 96


def test_oversized_native_parent_stays_bounded_without_reading_a_source_prefix():
    ordered, candidates, children, repo, _ = native_fixture()
    children[ordered[0]]["parent"].content_ids += [f"unread-{i}" for i in range(60)]
    _, pack = select_evidence(ordered, candidates, children, repo, Counter(), native_parent_completion=True)
    proof = next(d for d in pack.decisions if d.get("reason") == "bounded_native_primary_parent_v1")
    assert not proof["retained"] and proof["unavailable"] == "agent_context_atom_bound"
    assert not any(s.evidence_id.startswith("unread-") for s in pack.spans)


def test_native_completion_does_not_cross_package_parts():
    ordered, candidates, children, repo, atoms = native_fixture()
    atoms["a0-4"].evidence["block_id"] = "word/other.xml:paragraph:4"
    with pytest.raises(ValueError, match="native_parent_source_part_conflict"):
        select_evidence(ordered, candidates, children, repo, Counter(), native_parent_completion=True)


def test_pdf_selection_is_byte_equivalent_with_native_completion_declared():
    ordered, candidates, children, repo, _ = fixture(sources=1)
    _, old = select_evidence(ordered, deepcopy(candidates), children, repo, Counter())
    _, same = select_evidence(
        ordered, deepcopy(candidates), children, repo, Counter(), native_parent_completion=True
    )
    assert old.model_dump_json() == same.model_dump_json()
