"""E2 authoring identity and scope checks; no providers or Human labels."""

from types import SimpleNamespace

import pytest

from citeweave.evaluation.foundation import e2_benchmark as benchmark
from citeweave.evaluation.foundation.contracts import digest


def test_authored_register_has_finite_closed_loops_and_partial_boundaries():
    rows = benchmark.TASK_PLAN
    assert len({row["id"] for row in rows}) == len(rows) == 60
    assert sum(2 if row["followup"] else 1 for row in rows) == 68
    assert len([row for row in rows if row["followup"]]) == 8
    for row in rows:
        assert row["difficulty"] != "unrated"
        assert len({unit[0] for unit in row["aspects"]}) == len(row["aspects"])
        if row["answerability"] == "PARTIAL":
            assert row["aspects"] and row["unsupported"]
        if row["answerability"] == "UNANSWERABLE":
            assert not row["aspects"] and row["sources"] and row["unsupported"]
        for _, _, keys in row["aspects"]:
            assert keys and set(keys) <= benchmark.CLAUSES.keys()
        if row["followup"]:
            for _, _, keys in row["followup"][1]:
                assert keys and set(keys) <= benchmark.CLAUSES.keys()
    selected = [row for row in rows if row["id"] in benchmark.PILOT_FAMILIES]
    assert len(selected) == 12
    assert sum(2 if row["followup"] else 1 for row in selected) == 16
    assert any(row["answerability"] == "UNANSWERABLE" for row in selected)
    assert any("multi_document" in row["tags"] for row in selected)
    assert any("domain_shift" in row["tags"] for row in selected)


def test_authored_clauses_have_complete_guards_and_explicit_or_alternative():
    assert benchmark.CLAUSES.keys() == benchmark.CLAUSE_HASHES.keys()
    assert {selector[0] for selector in benchmark.CLAUSES.values()} == benchmark.SOURCE_HASHES.keys()
    for key, alternatives in benchmark.CLAUSE_ALTERNATIVES.items():
        assert alternatives and key not in alternatives
        assert all(benchmark.CLAUSES[key][0] == benchmark.CLAUSES[other][0] for other in alternatives)
    assert benchmark.SOURCE_EDITIONS.keys() == benchmark.SOURCE_HASHES.keys()


def test_source_hash_edition_and_parser_drift_fail_closed():
    bindings = [
        SimpleNamespace(
            source=SimpleNamespace(id=sid, sha256=sha, version=benchmark.SOURCE_EDITIONS[sid]),
            parser_revision="glyph-structure-v2",
        )
        for sid, sha in benchmark.SOURCE_HASHES.items()
    ]
    benchmark._validate_bindings(bindings)
    bindings[0].source.sha256 = "0" * 64
    with pytest.raises(ValueError, match="source_manifest_changed"):
        benchmark._validate_bindings(bindings)
    bindings[0].source.sha256 = benchmark.SOURCE_HASHES[bindings[0].source.id]
    bindings[0].source.version = "unregistered edition"
    with pytest.raises(ValueError, match="source_edition_changed"):
        benchmark._validate_bindings(bindings)
    bindings[0].source.version = benchmark.SOURCE_EDITIONS[bindings[0].source.id]
    bindings[0].parser_revision = "legacy"
    with pytest.raises(ValueError, match="parser_changed"):
        benchmark._validate_bindings(bindings)


def test_exact_canonical_guard_rejects_mutated_missing_duplicate_and_wrong_source(monkeypatch):
    blocks = [
        SimpleNamespace(block_id="page-0-line-21-part-0", text="first clause"),
        SimpleNamespace(block_id="page-0-line-22-part-0", text="second clause"),
    ]
    expected = digest([(b.block_id, b.text) for b in blocks])
    monkeypatch.setitem(benchmark.CLAUSE_HASHES, "must", expected)
    binding = SimpleNamespace(source=SimpleNamespace(id="rfc2119"), blocks=blocks)
    assert benchmark._select_clause(binding, "must") == tuple(blocks)
    blocks[0].text = "changed clause"
    with pytest.raises(ValueError, match="canonical_clause_changed"):
        benchmark._select_clause(binding, "must")
    blocks[0].text = "first clause"
    binding.blocks = blocks[:1]
    with pytest.raises(ValueError, match="canonical_clause_changed"):
        benchmark._select_clause(binding, "must")
    binding.blocks = blocks + blocks[:1]
    with pytest.raises(ValueError, match="canonical_clause_changed"):
        benchmark._select_clause(binding, "must")
    binding.source.id = "rfc3339"
    with pytest.raises(ValueError, match="source_mismatch"):
        benchmark._select_clause(binding, "must")


def test_no_new_human_claim_is_authored_in_task_register():
    # Human review and dispatch are separate workflows; neither is an authoring field.
    assert not any("review_receipt" in row or "approved" in row for row in benchmark.TASK_PLAN)
    tags = {tag for row in benchmark.TASK_PLAN for tag in row["tags"]}
    assert {
        "noise",
        "counterfactual",
        "metamorphic",
        "version",
        "multi_hop",
        "unanswerable",
        "partial_answerability",
    } <= tags
