"""Native source identities and structural invariants over original synthetic Office files."""

import copy
import io
import zipfile
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from structure_fixtures import FixtureTokenizer
from test_office_parsing import docx_parts, parse, xlsx_parts

from citeweave.api import create_app
from citeweave.document_profiles import document_profile, native_office, source_mime, validate_profile
from citeweave.office_parsing import parse_office
from citeweave.office_structure import native_evidence_payload, parse_office_structure
from citeweave.schemas import NativeEvidenceView
from citeweave.structure import build_children, seal, validate_draft


def draft(tmp_path, body=None, kind="DOCX"):
    result = parse(tmp_path, docx_parts(body) if body else xlsx_parts(), kind)
    profile = document_profile("docx-structure-v1" if kind == "DOCX" else "xlsx-structure-v1")
    return result, build_children(parse_office_structure(result, profile), FixtureTokenizer())


def test_profiles_have_explicit_local_only_policy_and_old_pdf_contract_unchanged():
    old = document_profile("telecom-protocol-pdf-v1")
    assert old["parser_revision"] == "glyph-structure-v2" and old["limits"]["pages"] == 600
    assert "source_policy" not in old and "provider_outbound" not in old and "source_format" not in old
    for name in ("docx-structure-v1", "xlsx-structure-v1"):
        profile = document_profile(name)
        assert native_office(profile) and profile["provider_outbound"] is False
        assert profile["source_policy"]["external_model_body"] is False
        assert profile["source_policy"]["public_redistribution"] == "NOT_ESTABLISHED"
        assert profile["limits"]["pages"] == 0 and profile["office_limits"]["text_characters"] == 10000000
        forged = copy.deepcopy(profile)
        forged["provider_outbound"] = True
        with pytest.raises(ValueError, match="ingestion_profile_mismatch"):
            validate_profile(forged)
    assert source_mime(old) == "application/pdf"
    assert source_mime(document_profile("docx-structure-v1")).endswith("wordprocessingml.document")


def test_native_draft_reuses_frozen_membership_and_has_no_fake_pages(tmp_path):
    result, value = draft(
        tmp_path,
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>1 Original rule</w:t></w:r></w:p><w:p><w:r><w:t>The original source requires preserving this exact rule.</w:t></w:r></w:p>',
    )
    validate_draft(value)
    assert all(node["page_start"] == node["page_end"] == 0 for node in value["nodes"])
    assert all(not chunk["evidence"]["boxes"] for chunk in value["chunks"])
    assert value["nodes"][0]["details"]["native_metadata"]["source_format"] == "DOCX"
    assert value["nodes"][0]["details"]["native_locators"] == result.hints
    assert any(node["kind"] == "native_section" for node in value["nodes"])


def test_incomplete_regions_are_inspectable_but_never_indexed(tmp_path):
    result, value = draft(
        tmp_path,
        "<w:p><w:r><w:t>Original supported rule.</w:t></w:r></w:p><w:p><w:r><w:t>Incomplete rule</w:t><w:object/></w:r></w:p>",
    )
    excluded = set(value["nodes"][0]["details"]["exclusions"])
    atoms = {a["id"]: a for a in value["chunks"]}
    assert excluded and result.gaps
    assert all(
        atoms[eid]["block"]["block_id"] not in excluded
        for child in value["children"]
        for eid in child["span_ids"]
    )
    assert any(a["block"]["block_id"] in excluded for a in value["chunks"])
    forged = copy.deepcopy(value)
    forged["nodes"][0]["details"]["exclusions"] = {}
    seal(forged)
    with pytest.raises(ValueError, match="native_structure_exclusion_mismatch"):
        validate_draft(forged)


def test_native_evidence_quote_scope_offsets_and_source_identity(tmp_path):
    result, value = draft(
        tmp_path, '<w:p><w:r><w:t xml:space="preserve">  Exact whitespace.  </w:t></w:r></w:p>'
    )
    atom = value["chunks"][0]
    scope = result.blocks[0].scope
    version = SimpleNamespace(
        id=scope.revision_id,
        kb_id=scope.kb_id,
        profile=value["artifact"]["profile"],
        source_sha256=result.metadata["source_sha256"],
    )
    artifact = SimpleNamespace(
        version_id=version.id,
        state="PUBLISHED",
        profile=version.profile,
        profile_hash=value["artifact"]["profile_hash"],
    )
    chunk = SimpleNamespace(
        id=UUID(atom["id"]), version_id=version.id, block=atom["block"], evidence=atom["evidence"]
    )
    payload = native_evidence_payload(
        version, artifact, value["nodes"][0]["details"], chunk, scope.workspace_id
    )
    response = NativeEvidenceView.model_validate(payload)
    assert response.quote == "  Exact whitespace.  "
    assert response.native_locator.part == "word/document.xml"
    with pytest.raises(ValueError, match="scope_denied"):
        native_evidence_payload(version, artifact, value["nodes"][0]["details"], chunk, uuid4())
    chunk.evidence = {**chunk.evidence, "quote": "forged"}
    with pytest.raises(ValueError):
        native_evidence_payload(version, artifact, value["nodes"][0]["details"], chunk, scope.workspace_id)


def test_native_parent_partition_does_not_index_empty_pdf_geometry(tmp_path):
    text = "Original synthetic repeated text " * 1000
    _, value = draft(tmp_path, "<w:p><w:r><w:t>" + text + "</w:t></w:r></w:p>")
    assert any(node["kind"] == "partition" for node in value["nodes"])
    validate_draft(value)


def test_long_native_source_units_reconstruct_exactly_without_complete_formula_claim(tmp_path):
    text = "Original literal source codepoints " * 100
    result, value = draft(tmp_path, "<w:p><w:r><w:t>" + text + "</w:t></w:r></w:p>")
    assert "".join(block.text for block in result.blocks) == text
    assert all(len(block.text) <= 960 for block in result.blocks)
    hints = [result.hints[b.block_id]["native_locator"] for b in result.blocks]
    assert len({h["path"] for h in hints}) == 1
    assert all(h["segmented"] and h["source_unit_segment_count"] == len(result.blocks) for h in hints)
    from citeweave.evidence import digest

    assert all(h["representation_sha256"] == digest(text) for h in hints)
    assert all(h["representation_sha256"] != result.metadata["source_sha256"] for h in hints)
    assert [h["representation_start"] for h in hints] == list(range(0, len(text), 960))
    atom = value["chunks"][0]
    scope = result.blocks[0].scope
    version = SimpleNamespace(
        id=scope.revision_id,
        kb_id=scope.kb_id,
        profile=value["artifact"]["profile"],
        source_sha256=result.metadata["source_sha256"],
    )
    artifact = SimpleNamespace(
        version_id=version.id,
        state="PUBLISHED",
        profile=version.profile,
        profile_hash=value["artifact"]["profile_hash"],
    )
    chunk = SimpleNamespace(
        id=UUID(atom["id"]), version_id=version.id, block=atom["block"], evidence=atom["evidence"]
    )
    payload = native_evidence_payload(
        version, artifact, value["nodes"][0]["details"], chunk, scope.workspace_id
    )
    assert payload["native_locator"]["details"]["quote_covers_full_source_unit"] is False
    assert (
        "NOT_FORMULA_SEMANTIC_COMPLETENESS"
        in payload["native_locator"]["details"]["representation_completeness_scope"]
    )


def test_segmented_omml_keeps_entire_original_tree_and_explicit_fragment_scope(tmp_path):
    from citeweave import office_parsing

    result, value = draft(tmp_path, "<w:p><m:oMath><m:r><m:t>" + "A" * 2500 + "</m:t></m:r></m:oMath></w:p>")
    expected = "\nOMML_SOURCE_TREE_JSON " + office_parsing.canonical(result.math[0]["compact_tree"]) + "\n"
    assert len(result.blocks) > 1 and len(result.math) == 1
    assert "".join(b.text for b in result.blocks) == expected
    assert all(h["representation_scope"] == "SOURCE_UNIT_FRAGMENT" for h in result.hints.values())
    bad = copy.deepcopy(value)
    bid = result.blocks[1].block_id
    bad["nodes"][0]["details"]["native_locators"][bid]["native_locator"]["representation_start"] += 1
    seal(bad)
    with pytest.raises(ValueError, match="native_structure_locator_mismatch|native_source_segment_"):
        validate_draft(bad)


def test_crc_of_an_opaque_retained_member_is_verified(tmp_path):
    output = io.BytesIO()
    marker = b"UNIQUE_ORIGINAL_OPAQUE_ASSET_ABC"
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in {**docx_parts(), "word/embeddings/object1.bin": marker}.items():
            archive.writestr(name, data)
    corrupted = output.getvalue().replace(marker, marker[:-1] + b"D", 1)
    path = tmp_path / "corrupt.docx"
    path.write_bytes(corrupted)
    from citeweave.evidence import Scope

    with pytest.raises(ValueError, match="office_part_crc_or_read_failed"):
        parse_office(path, Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()), "DOCX")


def test_http_mime_and_native_evidence_use_original_auth_without_database_access():
    token = "original-native-test-token-not-secret"
    client = TestClient(create_app(token))
    path = f"/v1/document-versions/{uuid4()}/native-evidence/{uuid4()}"
    assert client.get(path).status_code == 401
    url = f"/v1/knowledge-bases/{uuid4()}/documents?filename=original.docx&license=local-review-only&ingestion_profile=docx-structure-v1"
    response = client.post(
        url,
        content=b"not a source package",
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/pdf",
            "Idempotency-Key": "synthetic-native-mime",
        },
    )
    assert response.status_code == 415
