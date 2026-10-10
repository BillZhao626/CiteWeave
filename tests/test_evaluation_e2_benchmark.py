"""E2 authoring identity and scope checks; no providers or Human labels."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from citeweave.evaluation.foundation import e2_benchmark as benchmark
from citeweave.evaluation.foundation.contracts import Source, digest
from citeweave.evaluation.foundation.e2_runtime import validate_task_modes
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding
from citeweave.evidence import Block, Box, Scope, bind_span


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


def test_built_register_and_pilot_are_admitted_as_actual_closed_loop_tasks(monkeypatch):
    # Synthetic source ranges isolate cross-module Task admission. Canonical byte
    # guards are exercised separately above; these are not real PG readbacks.
    workspace, kb = uuid4(), uuid4()
    bindings = []
    for source_id, source_sha in benchmark.SOURCE_HASHES.items():
        document_version = uuid4()
        block = Block(
            scope=Scope(workspace_id=workspace, kb_id=kb, revision_id=document_version),
            source_sha256=source_sha,
            block_id="synthetic-" + source_id,
            text="Synthetic admission fixture only.",
            boxes=(Box(page_index=0, left=0.1, top=0.1, right=0.9, bottom=0.2),),
        )
        bindings.append(
            ProductEvidenceBinding(
                source=Source(
                    id=source_id,
                    family=source_id,
                    version=benchmark.SOURCE_EDITIONS[source_id],
                    sha256=source_sha,
                    license="Original synthetic fixture",
                    domain="synthetic",
                    structure="synthetic",
                    provenance="Synthetic admission fixture; no actual PG readback",
                ),
                workspace_id=str(workspace),
                kb_id=str(kb),
                document_id=str(uuid4()),
                document_version_id=str(document_version),
                canonical_sha256="c" * 64,
                parser_revision="glyph-structure-v2",
                index_name="synthetic-index-" + source_id,
                index_identity_sha256="d" * 64,
                blocks=(block,),
                spans=(bind_span(block, 0, len(block.text), block.text),),
                authority="POSTGRESQL_READBACK",
                ready_status="READY",
            )
        )
    monkeypatch.setattr(benchmark, "_select_clause", lambda binding, key: binding.blocks)
    dataset, gold, _, _, _, metadata = benchmark.build_benchmark(bindings)
    tasks = {task.id: task for task in dataset.tasks}
    full = tuple(tasks)
    pilot = tuple(identity for identity in tasks if metadata[identity]["pilot"])
    assert dataset.version == "2"
    assert len(full) == 68 and len(pilot) == 16
    validate_task_modes(tasks, metadata, full)
    validate_task_modes(tasks, metadata, pilot)
    followups = [task for task in tasks.values() if metadata[task.id]["previous_task_id"]]
    assert len(followups) == 8
    for task in followups:
        previous = tasks[metadata[task.id]["previous_task_id"]]
        assert task.history_turns == previous.history_turns + 1 == 1
        assert task.family_id == previous.family_id
        assert full.index(previous.id) < full.index(task.id)
        assert metadata[task.id]["task_authoring_version"] == "2"
        assert metadata[previous.id]["task_authoring_version"] == "1"
    assert all(entry.status == "PROVISIONAL" for entry in gold)
    # The exact zero-paid v1 defect must remain rejected by the unchanged guard.
    wrong = dict(tasks)
    wrong[followups[0].id] = followups[0].model_copy(update={"history_turns": 2})
    with pytest.raises(ValueError, match="closed_loop_lineage_conflict"):
        validate_task_modes(wrong, metadata, full)
    with pytest.raises(ValueError, match="closed_loop_lineage_conflict"):
        validate_task_modes(tasks, metadata, tuple(reversed(pilot)))
