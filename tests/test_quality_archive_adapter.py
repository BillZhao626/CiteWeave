"""Original synthetic controls; no archived private material, Provider, or database."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from citeweave.evaluation.foundation.contracts import ArtifactRef, Gold, Task, digest
from citeweave.evaluation.foundation.quality_archive_adapter import (
    ArchiveReader,
    actual_materials,
    actual_output,
    byte_hash,
    core_projection,
    evidence_rows,
    registered_model_identity,
    verify_counts,
)
from citeweave.evidence import Block, Scope, bind_span


def fixture_task_gold():
    task = Task(
        id="synthetic-quality-task",
        family_id="synthetic-quality-family",
        split="Regression",
        question="What does the original licensed fixture state?",
        source_ids=("synthetic-source",),
        source_groups=("synthetic-lineage",),
        correlation_keys=("synthetic-correlation",),
    )
    gold = Gold(
        id="synthetic-quality-gold",
        version="1",
        task_id=task.id,
        status="PROVISIONAL",
        required_aspects=("rule", "exception"),
    )
    return task.model_dump(mode="json"), gold.model_dump(mode="json")


def test_same_provider_alias_does_not_hide_a_changed_retrieval_model():
    first = {"served_model_alias": "synthetic-alias", "models": {"original-local-model": {"revision": "1"}}}
    changed = {**first, "models": {"original-local-model": {"revision": "2"}}}
    assert registered_model_identity(first) != registered_model_identity(changed)
    with pytest.raises(ValueError, match="quality_model_identity_missing"):
        registered_model_identity({"served_model_alias": "synthetic-alias"})


def test_changed_import_implementation_gets_distinct_score_and_metric_versions(monkeypatch):
    import citeweave.evaluation.foundation.quality_archive_adapter as adapter

    task, gold = fixture_task_gold()
    raw = fixture_raw()
    record = ArtifactRef(id="synthetic-frozen-receipt", version="1", sha256=digest(raw))
    versions = []
    for payload in (b"original-synthetic-implementation", b"changed-synthetic-implementation"):
        monkeypatch.setattr(adapter, "Path", lambda _: SimpleNamespace(read_bytes=lambda: payload))
        _, score, definitions = core_projection(
            task,
            gold,
            raw,
            raw["actual_answer"],
            batch_id="synthetic-batch",
            task_id=task["id"],
            record_ref=record,
        )
        versions.append((score.version, definitions[0].version))
        assert score.execution == record
    assert versions[0][0] != versions[1][0]
    assert versions[0][1] != versions[1][1]


def fixture_raw():
    text = "Original synthetic answer, not a model observation."
    return {
        "status": "COMPLETED",
        "actual_answer": text,
        "input": {"model_input": {"question": "Original synthetic question?"}},
        "turns": [],
    }


def fixture_citation():
    block = Block(
        scope=Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()),
        source_sha256=byte_hash(b"Original licensed synthetic source."),
        block_id="original-block",
        text="Original synthetic source contains this quotation.",
    )
    span = bind_span(block, 0, len(block.text), block.text)
    return {
        "label": "E1",
        "evidence_id": str(span.id),
        "document_version_id": str(span.scope.revision_id),
        "filename": "original-synthetic.txt",
        "span": span.model_dump(mode="json"),
    }


def test_missing_final_does_not_reuse_previous_answer_or_assessment_placeholder():
    raw = {
        **fixture_raw(),
        "status": "BLOCKED",
        "actual_answer": None,
        "turns": [{"readback": {"accepted": {"result": {"answer": "Earlier usable answer."}}}}],
    }
    assessed = {"has_final_answer": False, "actual_answer": "[NO FINAL ANSWER]"}
    assert actual_output(raw, assessed) is None
    with pytest.raises(ValueError, match="quality_"):
        actual_output({**raw, "actual_answer": "Earlier usable answer."}, assessed)


@pytest.mark.parametrize("actual", (None, "Changed final answer.", {"text": "Changed final answer."}))
def test_final_answer_must_match_actual_receipt_exactly(actual):
    with pytest.raises(ValueError, match="quality_"):
        actual_output(
            {**fixture_raw(), "actual_answer": actual}, {"actual_answer": fixture_raw()["actual_answer"]}
        )


def test_archive_reader_preserves_original_bytes_and_detects_later_changes(tmp_path):
    path = tmp_path / "receipt.json"
    original = b'{"original":true}\n'
    path.write_bytes(original)
    reader = ArchiveReader(tmp_path)
    value = reader.read("receipt.json")
    assert reader.ref("receipt.json", value).sha256 == byte_hash(original)
    reader.verify_unchanged()
    path.write_bytes(b'{ "original": true }\n')
    with pytest.raises(ValueError, match="quality_archive_"):
        reader.verify_unchanged()


def test_rereading_changed_file_cannot_replace_first_observed_identity(tmp_path):
    path = tmp_path / "receipt.json"
    path.write_text('{"original":true}', encoding="utf8")
    reader = ArchiveReader(tmp_path)
    reader.read("receipt.json")
    before = dict(reader.hashes)
    path.write_text('{"original":false}', encoding="utf8")
    with pytest.raises(ValueError, match="quality_archive_"):
        reader.read("receipt.json")
    assert reader.hashes == before


def test_archive_reader_refuses_escape_and_rechecks_links_during_final_verification(tmp_path, monkeypatch):
    archive = tmp_path / "archive"
    archive.mkdir()
    (tmp_path / "outside.json").write_text('{"outside":true}', encoding="utf8")
    reader = ArchiveReader(archive)
    with pytest.raises(ValueError, match="unsafe_path"):
        reader.read("../outside.json")
    path = archive / "receipt.json"
    path.write_text('{"original":true}', encoding="utf8")
    reader.read("receipt.json")
    original_is_symlink = Path.is_symlink
    # Simulate the OS reporting a substituted link without requiring Windows symlink privileges.
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == path or original_is_symlink(p))
    with pytest.raises(ValueError, match="quality_archive_"):
        reader.verify_unchanged()


@pytest.mark.parametrize(
    "status,has_output,legal",
    (("COMPLETED", True, 1), ("ACCEPTED", True, 1), ("BLOCKED", False, 0), ("UNKNOWN", False, 0)),
)
def test_core_legal_terminal_is_separate_from_formal_semantic_success(status, has_output, legal):
    task, gold = fixture_task_gold()
    raw = {**fixture_raw(), "status": status}
    output = raw["actual_answer"] if has_output else None
    if not has_output:
        raw["actual_answer"] = None
    record_ref = ArtifactRef(id="synthetic-original-receipt", version="1", sha256=digest(raw))
    observation, score, definitions = core_projection(
        task,
        gold,
        raw,
        output,
        batch_id="synthetic-cohort",
        task_id=task["id"],
        record_ref=record_ref,
    )
    values = {s.metric_id: s for s in score.scores}
    assert values["quality_terminal_legal"].value == legal
    assert "runtime_accepted" not in values
    for definition in definitions:
        if definition.evidence_level == "SEMANTIC":
            metric = values[definition.id]
            assert metric.status == "MISSING"
            assert metric.value is None and metric.numerator is None
    assert values["necessary_aspect_completeness"].denominator == 2
    assert values["claim_evidence_support"].denominator is None
    assert observation.materials["archive_provenance"] == record_ref
    assert observation.gold_status == "PROVISIONAL"
    assert score.execution == record_ref


def test_verify_counts_rejects_missing_aspects_and_tampered_verdicts():
    cases = [{"verdict": "PARTIAL", "aspects": {"rule": {"status": "PASS"}, "exception": "FAIL"}}]
    expected = {
        "task_counts": {"PARTIAL": 1},
        "aspect_counts": {"PASS": 1, "FAIL": 1},
        "aspect_denominator": 2,
    }
    verify_counts(cases, expected)
    with pytest.raises(ValueError, match="denominator_mismatch"):
        verify_counts([{**cases[0], "aspects": {"rule": "PASS"}}], expected)
    with pytest.raises(ValueError, match="denominator_mismatch"):
        verify_counts([{**cases[0], "verdict": "PASS"}], expected)
    with pytest.raises(ValueError, match="denominator_mismatch"):
        verify_counts(cases, {**expected, "aspect_denominator": 3})


def test_evidence_preserves_original_quote_span_and_version_identity():
    citation = fixture_citation()
    raw = {"actual_answer": {"answer": {"citations": [citation]}}}
    row = evidence_rows(raw)[0]
    span = citation["span"]
    assert row["sha256"] == span["quote_sha256"]
    assert row["evidence_id"] == span["id"]
    assert row["document_version_id"] == span["scope"]["revision_id"]
    assert (row["start"], row["end"], row["quote"]) == (
        span["start_offset"],
        span["end_offset"],
        span["quote"],
    )


@pytest.mark.parametrize("mutation", ("quote", "evidence_id", "version", "offset"))
def test_evidence_rejects_original_hash_or_span_identity_mismatch(mutation):
    citation = fixture_citation()
    if mutation == "quote":
        citation["span"]["quote"] = "Changed quote keeps the stale original hash."
    elif mutation == "evidence_id":
        citation["evidence_id"] = str(uuid4())
    elif mutation == "version":
        citation["document_version_id"] = str(uuid4())
    else:
        citation["span"]["end_offset"] += 1
    with pytest.raises(ValueError, match="quality_"):
        evidence_rows({"actual_answer": {"answer": {"citations": [citation]}}})


def test_actual_materials_excludes_raw_model_response_but_preserves_actual_input(tmp_path):
    body = {"messages": [{"role": "user", "content": "Exact original synthetic input."}]}
    raw = fixture_raw()
    raw["view"] = {
        "request": {"goal": "Original synthetic Agent goal."},
        "trace": [
            {"kind": "model_request", "body": body},
            {
                "kind": "model_response",
                "provider_phase_id": "synthetic-phase",
                "response_sha256": byte_hash(b"unserved"),
                "body": {"private-provider-body": "do-not-project-synthetic-sentinel"},
            },
        ],
    }
    before = copy.deepcopy(raw)
    inputs, contexts, traces = actual_materials(raw, ArchiveReader(tmp_path), "original/receipt.json")
    assert "Exact original synthetic input." in inputs
    assert any(row["value"] == body for row in json.loads(inputs))
    assert "do-not-project-synthetic-sentinel" not in json.dumps(traces)
    assert json.loads(contexts) == []
    assert raw == before
