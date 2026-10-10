"""Real range mapping must fail closed and preserve AND/OR support."""

from uuid import uuid4

import pytest

from citeweave.evaluation.foundation.contracts import Source
from citeweave.evaluation.foundation.real_evidence import (
    EvidenceResolver,
    ProductEvidenceBinding,
    RangeBinding,
)
from citeweave.evidence import Block, Box, Scope, bind_span, digest


def material(*, text="Original union-range fixture."):
    scope = Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())
    block = Block(
        scope=scope,
        source_sha256="a" * 64,
        block_id="unique-block",
        text=text,
        boxes=(Box(page_index=0, left=0.1, top=0.1, right=0.9, bottom=0.2),),
    )
    source = Source(
        id="original",
        family="original",
        version="1",
        sha256="a" * 64,
        license="MIT-original",
        domain="synthetic",
        structure="prose",
        provenance="original fixture",
    )
    binding = ProductEvidenceBinding(
        source=source,
        workspace_id=str(scope.workspace_id),
        kb_id=str(scope.kb_id),
        document_id=str(uuid4()),
        document_version_id=str(scope.revision_id),
        canonical_sha256="b" * 64,
        parser_revision="parser",
        index_name="original-test-index",
        index_identity_sha256="d" * 64,
        blocks=(block,),
        spans=(bind_span(block, 0, len(text), text),),
    )
    original = RangeBinding(
        source_id=source.id,
        source_version="1",
        source_sha256=source.sha256,
        canonical_sha256=binding.canonical_sha256,
        parser_revision="parser",
        block_id=block.block_id,
        start_offset=0,
        end_offset=len(text),
        quote_sha256=digest(text),
        page_number=1,
    )
    return binding, original


def resolver(binding, **kwargs):
    return EvidenceResolver(
        (binding,), workspace_id=binding.workspace_id, kb_id=binding.kb_id, require_ready=False, **kwargs
    )


def test_product_resolution_requires_durable_ready_by_default():
    b, original = material()
    with pytest.raises(ValueError, match="durable_ready"):
        EvidenceResolver((b,), workspace_id=b.workspace_id, kb_id=b.kb_id).resolve(original)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_version", "2"),
        ("source_sha256", "f" * 64),
        ("canonical_sha256", "e" * 64),
        ("parser_revision", "other"),
    ],
)
def test_wrong_immutable_range_binding_rejected(field, value):
    b, original = material()
    with pytest.raises(ValueError, match="version_mismatch"):
        resolver(b).resolve(original.model_copy(update={field: value}))


def test_joint_and_overlapping_spans_preserve_original_range():
    b, original = material()
    block = b.blocks[0]
    spans = tuple(bind_span(block, a, z, block.text[a:z]) for a, z in ((0, 10), (8, len(block.text))))
    mapped = resolver(b.model_copy(update={"spans": spans})).resolve(original)
    assert mapped.original == original and len(mapped.witnesses) == 2
    assert [s.start for s in mapped.witnesses] == [0, 8]


def test_gap_and_missing_span_fail_closed():
    b, original = material()
    for spans in ((), (bind_span(b.blocks[0], 0, 3, b.blocks[0].text[:3]),)):
        with pytest.raises(ValueError, match="coverage_missing"):
            resolver(b.model_copy(update={"spans": spans})).resolve(original)


def test_same_source_multiple_versions_and_duplicate_blocks_are_ambiguous():
    b, _ = material()
    with pytest.raises(ValueError, match="ambiguous_source_version"):
        EvidenceResolver((b, b), workspace_id=b.workspace_id, kb_id=b.kb_id)
    with pytest.raises(ValueError, match="ambiguous_block"):
        resolver(b.model_copy(update={"blocks": b.blocks + b.blocks}))


def test_quote_repeated_in_another_block_does_not_change_identity():
    b, original = material(text="Repeated text")
    other = b.blocks[0].model_copy(update={"block_id": "another-block"})
    b = b.model_copy(
        update={
            "blocks": b.blocks + (other,),
            "spans": b.spans + (bind_span(other, 0, len(other.text), other.text),),
        }
    )
    result = resolver(b).resolve(original)
    assert result.witnesses[0].span_id == str(b.spans[0].id)
    assert len(result.witnesses) == 1


def test_unauthorized_scope_and_wrong_quote_or_page_rejected():
    b, original = material()
    with pytest.raises(ValueError, match="unauthorized"):
        EvidenceResolver((b,), workspace_id=str(uuid4()), kb_id=b.kb_id)
    for updates in (
        {"quote_sha256": "c" * 64},
        {"page_number": 2},
        {"end_offset": 999},
        {"block_id": "absent"},
    ):
        with pytest.raises(ValueError, match="not_resolvable"):
            resolver(b).resolve(original.model_copy(update=updates))


def test_unavailable_binding_is_never_resolved_by_text_search():
    with pytest.raises(ValueError, match="source_binding_unavailable"):
        EvidenceResolver((), workspace_id="workspace", kb_id="kb").resolve(
            RangeBinding(
                source_id="missing",
                source_version="1",
                source_sha256="a" * 64,
                canonical_sha256="b" * 64,
                parser_revision="parser",
                block_id="block",
                start_offset=0,
                end_offset=4,
                quote_sha256="c" * 64,
                page_number=1,
            )
        )
