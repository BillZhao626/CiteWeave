"""Opt-in real frozen PDFs; no automatic downloads and no model/Provider."""

from pathlib import Path

import pytest
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.blobs import LocalBlobStore
from citeweave.db import transaction
from citeweave.document_profiles import canonical_block_bytes
from citeweave.domain import ChunkRow, DocumentRow, IndexRow, KnowledgeBaseRow, VersionRow
from citeweave.evaluation.foundation.public_sample import KB, WORKSPACE, prepare_public_sample
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, load_pg_binding, verify_pg_binding
from citeweave.evaluation.foundation.validity_controls import run_controls
from citeweave.settings import ROOT

CORPUS = ROOT / ".runtime/evaluation/corpus"


def test_real_public_ranges_and_negative_controls():
    dataset, gold, resolver, groups, aspects = prepare_public_sample(CORPUS)
    result = run_controls(dataset, gold, resolver, groups, aspects)
    assert len(dataset.tasks) == 8 and len(resolver.bindings) == 3
    assert sum(len(g.alternatives[0]) for rows in groups.values() for g in rows) == 22
    assert len(result["controls"]) == 10
    assert sum(c["status"] == "RULE_TESTED_REAL_SOURCE" for c in result["controls"]) == 3
    assert all(g.status == "PROVISIONAL" for g in gold)


def test_real_source_pg_binding_ready_authorization_and_index_drift(tmp_path: Path):
    from uuid import UUID

    from conversation_evidence_fixtures import require_isolated_database

    _, _, resolver, groups, _ = prepare_public_sample(CORPUS)
    expected = resolver.by_source["nist800145"]
    store = LocalBlobStore(tmp_path / "blobs")
    store.put((CORPUS / "nist800145.pdf").read_bytes())
    canonical = store.put(b"".join(canonical_block_bytes(expected.blocks)))
    assert canonical == expected.canonical_sha256
    doc, version = UUID(expected.document_id), UUID(expected.document_version_id)
    with transaction() as db:
        require_isolated_database(db.connection())
        db.add(
            KnowledgeBaseRow(
                id=KB, workspace_id=WORKSPACE, name="real-source-e1a", key="e1a", fingerprint="a" * 64
            )
        )
        db.flush()
        db.add(DocumentRow(id=doc, kb_id=KB, title="NIST SP 800-145", active_version_id=version))
        db.flush()
        db.add(
            VersionRow(
                id=version,
                document_id=doc,
                kb_id=KB,
                sequence=1,
                filename="nist800145.pdf",
                license="NIST-technical-series",
                source_sha256=expected.source.sha256,
                blob_key=expected.source.sha256,
                canonical_key=canonical,
                status="READY",
                index_collection="e1a-test-no-external-index",
                profile={"parser_revision": expected.parser_revision},
                key="e1a",
                fingerprint="a" * 64,
            )
        )
        db.flush()
        db.add(
            IndexRow(
                name="e1a-test-no-external-index",
                workspace_id=WORKSPACE,
                version_id=version,
                state="PUBLISHED",
            )
        )
        for span in expected.spans:
            block = next(b for b in expected.blocks if b.block_id == span.block_id)
            db.add(
                ChunkRow(
                    id=span.id,
                    version_id=version,
                    text=span.quote,
                    block=block.model_dump(mode="json"),
                    evidence=span.model_dump(mode="json"),
                )
            )

    def read(workspace=WORKSPACE, expected_canonical=canonical):
        with transaction() as db:
            return load_pg_binding(
                db,
                store,
                expected.source,
                workspace_id=workspace,
                kb_id=KB,
                version_id=version,
                expected_index="e1a-test-no-external-index",
                expected_canonical=expected_canonical,
                expected_parser=expected.parser_revision,
            )

    actual = read()
    assert actual.authority == "POSTGRESQL_READBACK" and actual.ready_status == "READY"
    live = EvidenceResolver((actual,), workspace_id=WORKSPACE, kb_id=KB)
    original = groups["e1a-cw-public-006"][0].alternatives[0][0]
    assert live.resolve(original).document_version_id == str(version)
    with transaction() as db:
        assert verify_pg_binding(db, store, actual) == actual
    with transaction() as db:
        db.get(IndexRow, "e1a-test-no-external-index").fence += 1
    with transaction() as db:
        with pytest.raises(ValueError, match="captured_evidence_binding_drift"):
            verify_pg_binding(db, store, actual)
    with pytest.raises(ValueError, match="unauthorized"):
        read(UUID("00000000-0000-0000-0000-000000000099"))
    with transaction() as db:
        db.get(IndexRow, "e1a-test-no-external-index").state = "SUPERSEDED"
    with pytest.raises(ValueError, match="drift"):
        read()
    with transaction() as db:
        db.get(IndexRow, "e1a-test-no-external-index").state = "PUBLISHED"
    with pytest.raises(ValueError, match="drift"):
        read(expected_canonical="f" * 64)
