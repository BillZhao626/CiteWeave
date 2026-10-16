"""Explicit, source-bound recovery of six visually verified small-cap glyphs.

These fixed RFC PDFs encode EDITOR as U+FFFD in an embedded Identity-H
TrueType subset. The original PDF, embedded font and ToUnicode bytes are
jointly allowlisted. This is not OCR, Unicode normalization or a general
replacement-character fallback. Unrecognized sources/fonts remain rejected
by the structural parser. See ADR0056 for the verification and limitations.
"""

from pdfminer.pdftypes import resolve1
from pdfminer.psparser import literal_name

from citeweave.evidence import digest

REVISION = "rfc-editor-smallcaps-v1"
FONT_A = "b25679811577e1f5df4a700bd94a1f346276d6eca329c04d16701bbdfe1ac03a"
MAP_A = "fa2e8ec132b72bafd5c64c699056d4f0db1a22f588acb85f73b223eb8bb2b45d"
FONT_B = "edc8dadd3b2d1fde9685306f1b21f0c34f6b4fbcd3a345ae01f83e26253e19f8"
MAP_B = "791896e5853015e04ce6d32fa68be1dab5c77cc626df3baff45298f1f591b816"
SOURCES = {
    "24f411581702fea968f554264a629a80aa5a03a2a959733063391575256edcc7": (151, FONT_A, MAP_A),
    "1cbf86bfbde67ed62f841af84edc8009a0bf9b7e5571babeee0b83d1a1211a15": (52, FONT_B, MAP_B),
    "d01a2adb6a0221ac152d96e2bfe65dc817ef0ee7d2a50c62861414caa3bf8260": (42, FONT_A, MAP_A),
}


def recover_editor_font(pdf, source_sha256):
    expected = SOURCES.get(source_sha256)
    if expected is None:
        return
    pages, font_sha, map_sha = expected
    if len(pdf.pages) != pages:
        raise ValueError("glyph_recovery_page_identity_mismatch")
    matches = []
    for reference in resolve1(pdf.pages[-1].page_obj.resources["Font"]).values():
        spec = resolve1(reference)
        if literal_name(spec.get("BaseFont")) != "NotoSerif-Bold2":
            continue
        descendant = resolve1(resolve1(spec["DescendantFonts"])[0])
        descriptor = resolve1(descendant["FontDescriptor"])
        if (
            literal_name(spec["Encoding"]) != "Identity-H"
            or literal_name(descendant["CIDToGIDMap"]) != "Identity"
            or digest(resolve1(descriptor["FontFile2"]).get_data()) != font_sha
            or digest(resolve1(spec["ToUnicode"]).get_data()) != map_sha
        ):
            raise ValueError("glyph_recovery_font_identity_mismatch")
        font = pdf.rsrcmgr.get_font(reference.objid, spec)
        mapping = font.unicode_map.cid2unichr
        if any(mapping.get(cid) != "\ufffd" for cid in range(4, 10)):
            raise ValueError("glyph_recovery_original_mapping_mismatch")
        matches.append(mapping)
    if len(matches) != 1:
        raise ValueError("glyph_recovery_font_not_unique")
    matches[0].update(dict(zip(range(4, 10), "EDITOR", strict=True)))
