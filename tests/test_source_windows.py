"""Native locations must be usable without weakening PDF or source identities."""

import copy
import json
from types import SimpleNamespace
from uuid import UUID

import pytest
from test_office_structure import draft

from citeweave.agent_closure import validate_closure
from citeweave.agent_quotes import validate_final
from citeweave.evidence import EvidenceSpan
from citeweave.schemas import Citation
from citeweave.source_locations import native_span_location
from citeweave.source_windows import select_window_atoms


def native_source(tmp_path):
    result, value = draft(
        tmp_path,
        "<w:p><w:r><w:t>Original native rule. Another original condition.</w:t></w:r></w:p>",
    )
    scope = result.blocks[0].scope
    version = SimpleNamespace(
        id=scope.revision_id,
        kb_id=scope.kb_id,
        profile=value["artifact"]["profile"],
        source_sha256=result.metadata["source_sha256"],
    )
    artifact = SimpleNamespace(
        id=UUID(value["artifact"]["id"]),
        version_id=version.id,
        profile=version.profile,
        state="PUBLISHED",
        profile_hash=value["artifact"]["profile_hash"],
    )
    atoms = {
        a["id"]: SimpleNamespace(
            id=UUID(a["id"]), version_id=version.id, text=a["text"], block=a["block"], evidence=a["evidence"]
        )
        for a in value["chunks"]
    }
    db = SimpleNamespace(
        get=lambda *args: artifact,
        scalar=lambda *args: SimpleNamespace(details=value["nodes"][0]["details"]),
    )
    return scope, version, artifact, atoms, db


def test_native_window_validates_published_native_source_instead_of_pdf_page(tmp_path):
    scope, version, artifact, atoms, db = native_source(tmp_path)
    row = next(iter(atoms.values()))
    selected, receipt = select_window_atoms(
        db, scope.workspace_id, version, artifact.id, row, atoms, list(atoms)
    )
    assert selected == list(atoms)
    assert receipt["native_part"] == "word/document.xml"
    assert receipt["page_semantics"] == "NOT_APPLICABLE"
    assert "page_radius" not in receipt
    row.block = {**row.block, "text": "A different source."}
    with pytest.raises(ValueError):
        select_window_atoms(db, scope.workspace_id, version, artifact.id, row, atoms, list(atoms))


def citation_for_native(row):
    span = EvidenceSpan.model_validate(row.evidence)
    return Citation(
        label="E1",
        evidence_id=row.id,
        document_version_id=row.version_id,
        filename="original.docx",
        span=span,
        content_url=f"/v1/document-versions/{row.version_id}/content",
    )


def test_native_verbatim_quote_has_exact_resolvable_source_position_without_fake_page(tmp_path):
    _, _, _, atoms, _ = native_source(tmp_path)
    c = citation_for_native(next(iter(atoms.values())))
    raw = json.dumps(
        dict(
            answer="Original native rule. [E1]",
            quotes=[
                dict(
                    labels=["E1"],
                    text="Original native rule.",
                    complete_sentence=True,
                    page_kind="native_source",
                )
            ],
        )
    )
    answer, proof = validate_final(raw, [c])
    assert answer == "Original native rule. [E1]"
    assert proof[0]["pages"] == []
    location = proof[0]["native_location"]
    assert location["part"] == "word/document.xml"
    assert location["source_unit_start"] == 0 and location["source_unit_end"] == len("Original native rule.")
    assert location["source_sha256"] == c.span.source_sha256
    assert validate_closure(raw, [c], exact_required=True)[1]["quote_proof"] == proof

    value = json.loads(raw)
    value["quotes"][0]["pages"] = [0]
    with pytest.raises(ValueError):
        validate_final(json.dumps(value), [c])
    value["quotes"][0].update(page_kind="page_index")
    with pytest.raises(ValueError, match="cross_page_unproven"):
        validate_final(json.dumps(value), [c])


def test_native_locator_requires_original_revision_and_canonical_segment_bounds(tmp_path):
    _, _, _, atoms, _ = native_source(tmp_path)
    c = citation_for_native(next(iter(atoms.values())))
    for changes in [
        dict(normalizer_revision="literal-codepoints-v1"),
        dict(block_id="word/../secret.xml:/p[1]"),
        dict(block_id="word/document.xml:/p[1]#representation[20:21]"),
    ]:
        with pytest.raises(ValueError, match="unproven"):
            native_span_location(c.span.model_copy(update=changes))
    location = native_span_location(
        c.span.model_copy(update=dict(block_id="word/document.xml:/p[1]#representation[960:1920]"))
    )
    assert location["source_unit_start"] == 960
    assert location["source_unit_end"] == 960 + c.span.end_offset


def test_native_quote_can_join_only_exact_contiguous_atoms_in_the_same_source_unit(tmp_path):
    _, value = draft(tmp_path, "<w:p><w:r><w:t>" + "Original long formula text. " * 12 + "</w:t></w:r></w:p>")
    rows = [
        SimpleNamespace(
            id=UUID(a["id"]), version_id=UUID(value["artifact"]["version_id"]), evidence=a["evidence"]
        )
        for a in value["chunks"][:2]
    ]
    citations = [
        citation_for_native(row).model_copy(update=dict(label="E" + str(i + 1))) for i, row in enumerate(rows)
    ]
    text = "".join(c.span.quote for c in citations)
    raw = json.dumps(
        dict(
            answer=text + " [E1][E2]",
            quotes=[dict(labels=["E1", "E2"], text=text, complete_sentence=False, page_kind="native_source")],
        )
    )
    _, proofs = validate_final(raw, citations)
    assert proofs[0]["native_location"]["source_unit_start"] == 0
    assert proofs[0]["native_location"]["source_unit_end"] == len(text)
    assert proofs[0]["span_ranges"][0]["source_unit_end"] == 160
    changed = json.loads(raw)
    changed["quotes"][0]["labels"].reverse()
    with pytest.raises(ValueError, match="cross_block"):
        validate_final(json.dumps(changed), citations)  # Declaration order must match source offsets.


def test_pdf_window_still_filters_to_one_adjacent_page_and_requires_single_anchor_page():
    evidence = dict(
        id=UUID(int=1),
        scope=dict(workspace_id=UUID(int=2), kb_id=UUID(int=3), revision_id=UUID(int=4)),
        block_id="original-pdf-line",
        source_sha256="0" * 64,
        canonical_text_sha256="1" * 64,
        normalizer_revision="literal-codepoints-v1",
        start_offset=0,
        end_offset=4,
        quote="Text",
        quote_sha256="2" * 64,
        locator_kind="pdf_bbox",
        boxes=[dict(page_index=1, left=0.1, top=0.1, right=0.9, bottom=0.2)],
    )
    row = SimpleNamespace(evidence=evidence)
    atoms = {str(i): SimpleNamespace(evidence=copy.deepcopy(evidence)) for i in range(4)}
    for i, atom in enumerate(atoms.values()):
        atom.evidence["boxes"][0]["page_index"] = i
    selected, receipt = select_window_atoms(
        None, None, SimpleNamespace(profile={}), None, row, atoms, list(atoms)
    )
    assert selected == ["0", "1", "2"] and receipt == dict(page_radius=1)
    row.evidence = {**evidence, "boxes": []}
    with pytest.raises(ValueError):
        select_window_atoms(None, None, SimpleNamespace(profile={}), None, row, atoms, list(atoms))
