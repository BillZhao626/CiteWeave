"""Authored identity/ownership/drift controls; not natural-language quality tests."""

import hashlib
from contextlib import contextmanager
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from pydantic import BaseModel, field_serializer

import citeweave.evaluation.foundation.binding_catalog as module
from citeweave.evaluation.foundation.binding_catalog import (
    OwnedBindingCatalog,
    binding_digest,
    binding_json_chunks,
    task_bindings,
)
from citeweave.evaluation.foundation.contracts import Source, canonical, digest
from citeweave.evaluation.foundation.e2_runtime import execution_identity
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding
from citeweave.evidence import Block, Box, Scope, TableCell, bind_span


def bindings(count=3):
    scope = Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())
    result = []
    for index in range(count):
        text = f'Original 中文🙂 "literal" \\ newline\n{index}.'
        source = Source(
            id=f"authored-{index}",
            family="original",
            version="1",
            sha256="a" * 64,
            license="MIT-original",
            domain="synthetic",
            structure="pdf",
            provenance="authored fixture",
        )
        box = Box(page_index=index, left=-0.0, top=0.1, right=0.5, bottom=0.2)
        block = Block(
            scope=scope,
            source_sha256=source.sha256,
            block_id=f"b-{index}",
            text=text,
            locator_kind="pdf_bbox",
            boxes=(box,),
            char_boxes=(box,) * len(text),
        )
        table = Block(
            scope=scope,
            source_sha256=source.sha256,
            block_id=f"table-{index}",
            text="cell",
            locator_kind="table_cells",
            table_cell=TableCell(
                table_id="t", row_index=0, column_index=0, row_header="行", column_header="列"
            ),
        )
        result.append(
            ProductEvidenceBinding(
                source=source,
                workspace_id=str(scope.workspace_id),
                kb_id=str(scope.kb_id),
                document_id=str(uuid4()),
                document_version_id=str(scope.revision_id),
                canonical_sha256="b" * 64,
                parser_revision="authored",
                index_name=f"i-{index}",
                index_identity_sha256="c" * 64,
                structural_metadata={
                    "list": [{"yes": True, "none": None}, 1, 2.5e-9, -0.0],
                    "unicode": "中文",
                },
                blocks=(block, table),
                spans=(bind_span(block, 1, len(text) - 1, text[1:-1]), bind_span(table, 0, 4, "cell")),
                authority="POSTGRESQL_READBACK",
                ready_status="READY",
            )
        )
    return result


def fake_owned_pg(monkeypatch, originals):
    reads, checks = [], []
    current = {b.source.id: b for b in originals}

    @contextmanager
    def transaction():
        yield NS(connection=lambda: "owned-connection")

    def read(db, blobs, source, **expected):
        reads.append((source.id, expected))
        return current[source.id]

    monkeypatch.setattr(module, "transaction", transaction)
    monkeypatch.setattr(module, "require_owned_database", lambda db: checks.append(db))
    monkeypatch.setattr(module, "load_pg_binding", read)
    return current, reads, checks


@pytest.mark.parametrize("count", [1, 2, 8])
def test_exact_legacy_whole_corpus_and_per_source_bytes_without_model_dump(monkeypatch, count):
    originals = bindings(count)
    expected = [canonical(b) for b in originals]
    full_identity = digest([b.model_dump(mode="json") for b in originals])
    _, reads, checks = fake_owned_pg(monkeypatch, originals)
    # A regression that expands all native model geometry must fail this path.
    monkeypatch.setattr(ProductEvidenceBinding, "model_dump", lambda *a, **kw: pytest.fail("full model_dump"))
    for b, encoded in zip(originals, expected, strict=True):
        assert b"".join(binding_json_chunks(b)) + b"\n" == encoded
        assert binding_digest(b) == hashlib.sha256(encoded).hexdigest()
    catalog = OwnedBindingCatalog.capture(originals, "owned-blobs")
    assert catalog.identity_sha256 == full_identity
    assert len(catalog) == count and len(reads) == count and len(checks) == count
    assert all(not hasattr(r, "blocks") and not hasattr(r, "spans") for r in catalog)
    assert [r.binding_sha256 for r in catalog] == [hashlib.sha256(b).hexdigest() for b in expected]


def test_task_load_revalidates_exact_complete_body_without_catalog_cache(monkeypatch):
    originals = bindings()
    current, reads, checks = fake_owned_pg(monkeypatch, originals)
    catalog = OwnedBindingCatalog.capture(originals, "owned-blobs")
    reads.clear()
    selected = catalog.select([originals[2].source.id, originals[0].source.id])
    assert selected == (originals[0], originals[2])
    assert [x[0] for x in reads] == [originals[0].source.id, originals[2].source.id]
    assert task_bindings(catalog, [originals[1].source.id]) == (originals[1],)
    # Even a different parser metadata value invalidates the captured full hash.
    current[originals[0].source.id] = originals[0].model_copy(update={"parser_revision": "drift"})
    with pytest.raises(ValueError, match="full_body_drift"):
        catalog.select([originals[0].source.id])
    assert len(checks) == 6


@pytest.mark.parametrize("change", ["index", "authority", "ready"])
def test_current_pg_publication_identity_is_not_a_metadata_claim(monkeypatch, change):
    originals = bindings(1)
    current, _, _ = fake_owned_pg(monkeypatch, originals)
    update = {
        "index": {"index_identity_sha256": "d" * 64},
        "authority": {"authority": "CALLER_SNAPSHOT"},
        "ready": {"ready_status": "UNVERIFIED"},
    }[change]
    current[originals[0].source.id] = originals[0].model_copy(update=update)
    with pytest.raises(ValueError, match="current_identity_mismatch"):
        OwnedBindingCatalog.capture(originals, "owned-blobs")


def test_unowned_database_blocks_before_any_source_read(monkeypatch):
    originals = bindings(1)
    _, reads, _ = fake_owned_pg(monkeypatch, originals)

    def denied(db):
        raise RuntimeError("evaluation_database_ownership_required")

    monkeypatch.setattr(module, "require_owned_database", denied)
    with pytest.raises(RuntimeError, match="ownership"):
        OwnedBindingCatalog.capture(originals, "owned-blobs")
    assert reads == []


def test_reference_cannot_be_passed_as_actual_evidence_and_scope_never_broadens(monkeypatch):
    originals = bindings(2)
    fake_owned_pg(monkeypatch, originals)
    catalog = OwnedBindingCatalog.capture(originals, "owned-blobs")
    for ids in [[], ["unavailable"], [originals[0].source.id] * 2]:
        with pytest.raises(ValueError):
            catalog.select(ids)
    with pytest.raises(ValueError, match="complete_product_binding"):
        binding_digest(catalog[0])
    assert task_bindings(originals, [originals[0].source.id]) == (originals[0],)
    budget = NS(grant=NS(manifest_sha256="d" * 64, owned_database="owned"))
    config = NS(sha256="e" * 64)
    assert execution_identity("c", budget, "f" * 64, config, catalog) == execution_identity(
        "c", budget, "f" * 64, config, originals
    )


def test_unsupported_serialization_fails_instead_of_changing_identity_silently():
    original = bindings(1)[0]

    class Serialized(BaseModel):
        field: str

        @field_serializer("field")
        def alter(self, value):
            return value + " changed"

    for value in [Serialized(field="x"), {1: "non-string-key"}, {"opaque": object()}]:
        changed = original.model_copy(update={"structural_metadata": value})
        with pytest.raises(ValueError):
            binding_digest(changed)


def test_capture_has_finite_source_and_unique_scope_bounds(monkeypatch):
    originals = bindings()
    fake_owned_pg(monkeypatch, originals)
    for values in [[], originals * 3, originals[:1] * 2]:
        with pytest.raises(ValueError):
            OwnedBindingCatalog.capture(values, "owned-blobs")


def test_a_valid_current_but_different_corpus_cannot_silently_replace_frozen_identity(monkeypatch):
    originals = bindings(2)
    fake_owned_pg(monkeypatch, originals)
    expected = digest([b.model_dump(mode="json") for b in originals])
    captured = OwnedBindingCatalog.capture(originals, "owned-blobs")
    captured.require_identity(expected)
    changed_order = OwnedBindingCatalog.capture(list(reversed(originals)), "owned-blobs")
    assert {r.binding_sha256 for r in changed_order} == {r.binding_sha256 for r in captured}
    with pytest.raises(ValueError, match="corpus_identity_mismatch"):
        changed_order.require_identity(expected)
    for invalid in [None, "", "a" * 64, "invalid", True]:
        with pytest.raises(ValueError, match="corpus_identity_mismatch"):
            captured.require_identity(invalid)
