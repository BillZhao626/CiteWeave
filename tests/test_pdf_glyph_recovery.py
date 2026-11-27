"""Fail-closed recovery controls using original fixtures; no benchmark loading."""

from types import SimpleNamespace

import pytest
from pdfminer.psparser import LIT
from structure_fixtures import SCOPE, original_pdf

from citeweave.document_profiles import document_profile
from citeweave.parsing import glyph_mapping_supported, parse_structural_pdf
from citeweave.pdf_glyph_recovery import SOURCES, recover_editor_font


def test_new_profile_changes_identity_without_changing_old_text_geometry(tmp_path):
    path = tmp_path / "original.pdf"
    path.write_bytes(original_pdf())
    old = document_profile("telecom-protocol-pdf-v1")
    new = document_profile("telecom-protocol-pdf-v2")
    assert old["parser_revision"] == "glyph-structure-v2"
    assert new["parser_revision"] != old["parser_revision"]
    a, ah, ap = parse_structural_pdf(path, SCOPE, old)
    b, bh, bp = parse_structural_pdf(path, SCOPE, new)
    c, ch, cp = parse_structural_pdf(path, SCOPE, new)
    assert (b, bh, bp) == (c, ch, cp)
    assert (ah, ap) == (bh, bp)
    assert [(x.text, x.char_boxes, x.block_id) for x in a] == [(x.text, x.char_boxes, x.block_id) for x in b]
    assert a[0].normalizer_revision != b[0].normalizer_revision


def test_unknown_source_does_not_enter_recovery_and_replacement_stays_unsupported():
    recover_editor_font(None, "0" * 64)
    assert not glyph_mapping_supported("\x00")
    assert not glyph_mapping_supported("\ufffd")
    assert not glyph_mapping_supported("(cid:4)")
    assert not glyph_mapping_supported("MUSTNOT")


def test_known_source_wrong_page_count_rejected():
    with pytest.raises(ValueError, match="page_identity"):
        recover_editor_font(SimpleNamespace(pages=[]), next(iter(SOURCES)))


def test_matching_name_and_page_cannot_authorize_an_unknown_font():
    source, (pages, _, _) = next(iter(SOURCES.items()))
    spec = {
        "BaseFont": LIT("NotoSerif-Bold2"),
        "Encoding": LIT("Other"),
        "DescendantFonts": [{"FontDescriptor": {}, "CIDToGIDMap": LIT("Identity")}],
    }
    page = SimpleNamespace(page_obj=SimpleNamespace(resources={"Font": {"F1": spec}}))
    pdf = SimpleNamespace(pages=[page] * pages)
    with pytest.raises(ValueError, match="font_identity"):
        recover_editor_font(pdf, source)
