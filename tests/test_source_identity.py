"""Original fixtures: literal report fields differ from registered document IDs."""

from uuid import uuid4

import pytest

from citeweave.candidate_validation import assess_candidate
from citeweave.evidence import Block, Scope, bind_span
from citeweave.schemas import Citation
from citeweave.source_identity import CORRECTION, identity_facts, identity_query, resolve_identity
from citeweave.source_metadata import SourceMetadata

QUESTION = "说明文档正文报告的会议号、版本和草案身份。登记状态approved能否单独证明某技术提案已被采纳？"


def source(
    title="Draft Report of Original Committee #42bis v2.7.1", location="word/document.xml:/document/body/p[4]"
):
    block = Block(
        scope=Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()),
        source_sha256="a" * 64,
        block_id=location,
        text="Title:\t" + title,
        boxes=(),
        normalizer_revision="native-ooxml-source-locators-authored-v1",
    )
    span = bind_span(block, 0, len(block.text), block.text)
    citation = Citation(
        label="E7",
        evidence_id=span.id,
        document_version_id=span.scope.revision_id,
        filename="misleading-name-v99.docx",
        span=span,
        content_url="/authored-source",
    )
    metadata = SourceMetadata(
        kind="MEETING_RECORD",
        version_label="DOC-800",
        publisher="Original fixture",
        source_manifest_sha256="b" * 64,
        registration="SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
        catalogue_status="approved",
    )
    return citation, {str(citation.document_version_id): metadata.model_dump(mode="json")}


@pytest.mark.parametrize("meeting,version", [("Committee #42bis", "v2.7.1"), ("Working Group #3", "v0.4.9")])
def test_literal_offsets_and_typed_fields_derive_from_each_actual_body_title(meeting, version):
    c, metadata = source("Draft Report of " + meeting + " " + version)
    facts, _ = identity_facts((c,), metadata)
    values = {f.field: f.value for f in facts}
    assert values["reported_meeting"] == meeting and values["report_version"] == version
    for fact in facts:
        assert c.span.quote[fact.start_offset : fact.end_offset] == fact.value
        assert fact.evidence_id == c.evidence_id and fact.source_role == "BODY"
    text, proof = resolve_identity(QUESTION, (c,), metadata)
    assert meeting in text and version in text and "DOC-800" in text and "不能单独证明" in text
    assert proof["registered_source_metadata"] == metadata[str(c.document_version_id)]


@pytest.mark.parametrize(
    "location",
    ["word/header1.xml:/hdr/p[1]", "word/footer1.xml:/ftr/p[1]", "word/document.xml:/document/body/p[90]"],
)
def test_header_footer_and_later_body_fields_never_become_report_identity(location):
    c, metadata = source(location=location)
    assert identity_facts((c,), metadata) is None


def test_ambiguous_unknown_cross_version_and_clipped_inputs_do_not_guess():
    c, metadata = source()
    other, _ = source()
    assert (
        identity_facts((c, other), metadata | {str(other.document_version_id): next(iter(metadata.values()))})
        is None
    )
    assert identity_facts((c, c), metadata) is None
    assert identity_facts((c,), {}) is None
    clipped = c.model_copy(update=dict(span=c.span.model_copy(update=dict(canonical_text_sha256="c" * 64))))
    assert identity_facts((clipped,), metadata) is None
    assert identity_facts((other,), metadata) is None


@pytest.mark.parametrize(
    "question",
    [
        "说明正文版本，并计算编码参数。",
        "说明正文版本。然后推导公式。",
        "比较正文与页眉的会议号和版本。",
        "说明正文版本。登记状态approved能否直接证明采纳，并计算速率？",
        "解释编码机制与适用条件。",
        "列出正文所有会议号和版本。",
    ],
)
def test_mixed_technical_and_comparison_requests_stay_outside_the_literal_route(question):
    assert identity_query(question) is None


def test_new_explicit_correction_preserves_native_hash_and_legacy_assessment_exactly():
    c, metadata = source()
    draft = "正文会议是错的#99，版本为DOC-800。 [E7]"
    legacy = assess_candidate(QUESTION, draft, (c,))
    assert legacy.text == draft and not legacy.corrections
    fixed = assess_candidate(QUESTION, draft, (c,), registered_sources=metadata)
    assert fixed.eligible and fixed.semantic_support == "NOT_CERTIFIED"
    assert fixed.original_sha256 == legacy.original_sha256 and "#99" not in fixed.text
    assert fixed.corrections[0]["kind"] == CORRECTION and fixed.corrections[0]["applied"]
    assert assess_candidate(QUESTION, draft, (c,), registered_sources=metadata) == fixed
    assert assess_candidate(QUESTION, draft, (c,)) == legacy  # No historical backfill.
