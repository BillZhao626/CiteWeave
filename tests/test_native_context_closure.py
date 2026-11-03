"""Original physical source controls; no technical Gold or semantic PASS."""

from copy import deepcopy
from types import SimpleNamespace

from test_evidence_selection import Counter
from test_native_primary_rule import native_fixture

from citeweave.evidence_selection import select_evidence
from citeweave.source_windows import first_closed_control_prefix, first_source_units


def atoms_for(texts):
    return {str(i): SimpleNamespace(text=t, evidence={"block_id": str(i)}) for i, t in enumerate(texts)}


def test_closed_control_keeps_intro_and_nested_if_for_without_inventing_conditions():
    atoms = atoms_for(
        [
            "Original heading",
            "Original definition",
            "if a < b",
            "for k = 0 to N",
            "exact equation",
            "end for",
            "else",
            "other exact equation",
            "end if",
            "later independent source",
        ]
    )
    assert first_closed_control_prefix(list(atoms), atoms) == list(atoms)[:9]
    for texts in [["if condition", "body"], ["if condition", "end for"], ["for k = 0", "end if"]]:
        bad = atoms_for(texts)
        assert first_closed_control_prefix(list(bad), bad) == []


def test_native_large_own_node_retains_complete_first_control_before_optional_tail():
    ordered, candidates, children, repo, atoms = native_fixture()
    texts = ["Original rule", "if condition", "original condition and consequence " * 12, "else", "end if"]
    for atom, text in zip(atoms.values(), texts):
        atom.text = text
        atom.evidence["end_offset"] = len(text)
    extra = deepcopy(atoms["a0-4"])
    extra.id = "a0-5"
    extra.text = "unrelated later content " * 170
    extra.evidence.update(block_id="word/document.xml:paragraph:5", end_offset=len(extra.text))
    atoms["a0-5"] = extra
    parent = children[ordered[0]]["parent"]
    parent.content_ids.append("a0-5")
    _, pack = select_evidence(ordered, candidates, children, repo, Counter(), native_parent_completion=True)
    proof = next(d for d in pack.decisions if d.get("reason") == "bounded_native_primary_parent_v1")
    assert proof["retained"] and proof["physical_membership"] == "FIRST_CLOSED_CONTROL_UNIT_WITH_SOURCE_INTRO"
    assert set(proof["original_member_ids"]) == set(parent.content_ids[:-1])
    assert "a0-5" not in {s.evidence_id for s in pack.spans}
    assert pack.serialized_tokens <= 2048 and pack.serialized_chars <= 6400


def test_frontmatter_read_groups_only_complete_opening_units_and_bounds_original_bytes():
    atoms = atoms_for(
        ["original first unit", "original second unit", "part A", "part B", "original fourth unit"]
    )
    atoms["3"].evidence["block_id"] = "2"
    assert first_source_units(list(atoms), atoms) == ["0", "1", "2", "3"]
    too_long = atoms_for(["x" * 601])
    assert first_source_units(list(too_long), too_long) == []
    split = atoms_for(["x"] * 20)
    for i in range(1, 20):
        split[str(i)].evidence["block_id"] = "long-continuation"
    assert first_source_units(list(split), split) == ["0"]


def test_native_identity_option_keeps_pdf_context_byte_exact_without_extra_source_reads():
    from test_evidence_selection import fixture

    ordered, candidates, children, repo, _ = fixture(sources=1)
    _, old = select_evidence(ordered, deepcopy(candidates), children, repo, Counter())
    _, same = select_evidence(
        ordered,
        deepcopy(candidates),
        children,
        repo,
        Counter(),
        native_parent_completion=True,
        native_source_identity=True,
    )
    assert old.model_dump_json() == same.model_dump_json()
