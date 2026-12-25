"""Original synthetic OOXML fixtures; no restricted source content or model calls."""

import io
import zipfile
from dataclasses import replace
from uuid import uuid4

import pytest

from citeweave import office_parsing as office
from citeweave.evidence import Scope, bind_span, resolve_span


def scope():
    return Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())


def archive(parts, duplicates=()):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, value in [*parts.items(), *duplicates]:
            info = zipfile.ZipInfo("safe-placeholder")
            # Keep the historical synthetic package bytes independent of host OS.
            info.create_system = 0
            info.filename = name
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, value)
    return stream.getvalue()


def test_synthetic_archive_source_bytes_are_independent_of_zip_host_platform(monkeypatch):
    original = zipfile.ZipInfo.__init__

    def build_for_host(platform):
        def initialize(self, *args, **kwargs):
            original(self, *args, **kwargs)
            self.create_system = platform

        monkeypatch.setattr(zipfile.ZipInfo, "__init__", initialize)
        return archive(docx_parts())

    assert build_for_host(0) == build_for_host(3)


def relationship(target, kind="officeDocument", **extra):
    attrs = " ".join(f'{k}="{v}"' for k, v in extra.items())
    return f'<Relationships xmlns="{office.P}"><Relationship Id="r1" Type="{office.R}/{kind}" Target="{target}" {attrs}/></Relationships>'


def docx_parts(body="<w:p><w:r><w:t>Original synthetic paragraph.</w:t></w:r></w:p>"):
    return {
        "[Content_Types].xml": f'<Types xmlns="{office.CT}"><Override PartName="/word/document.xml" ContentType="{office.DOCX_MAIN}"/></Types>',
        "_rels/.rels": relationship("word/document.xml"),
        "word/document.xml": f'<w:document xmlns:w="{office.W}" xmlns:m="{office.M}" xmlns:o="{office.OFFICE_NS}"><w:body>{body}</w:body></w:document>',
    }


def xlsx_parts(cells='<c r="A1" t="inlineStr"><is><t>Original value.</t></is></c>'):
    return {
        "[Content_Types].xml": f'<Types xmlns="{office.CT}"><Override PartName="/xl/workbook.xml" ContentType="{office.XLSX_MAIN}"/></Types>',
        "_rels/.rels": relationship("xl/workbook.xml"),
        "xl/workbook.xml": f'<workbook xmlns="{office.S}" xmlns:r="{office.R}"><sheets><sheet name="Original Sheet" sheetId="1" state="hidden" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": relationship("worksheets/sheet1.xml", "worksheet"),
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{office.S}"><sheetData><row r="1">{cells}</row></sheetData><mergeCells><mergeCell ref="A1:B1"/></mergeCells></worksheet>',
    }


def parse(tmp_path, parts, kind="DOCX", limits=None):
    path = tmp_path / ("source.docx" if kind == "DOCX" else "source.xlsx")
    path.write_bytes(archive(parts))
    return office.parse_office(path, scope(), kind, limits)


def test_native_paragraph_table_order_and_source_bound_spans(tmp_path):
    result = parse(
        tmp_path,
        docx_parts(
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>1 Original heading</w:t><w:tab/><w:t>literal</w:t><w:br/><w:t>end</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>Cell exact text</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        ),
    )
    assert [b.text for b in result.blocks] == ["1 Original heading\tliteral\nend", "Cell exact text"]
    table = result.hints[result.blocks[1].block_id]["native_locator"]
    assert table["grid_span"] == 2 and table["row_index"] == 0 and table["column_index"] == 0
    assert result.hints[result.blocks[0].block_id]["native_locator"]["paragraph_style"] == "Heading1"
    for block in result.blocks:
        assert block.source_sha256 == result.metadata["source_sha256"] and not block.boxes
        span = bind_span(block, 0, len(block.text), block.text)
        assert resolve_span(span, block, block.scope) == block.text
    assert result.metadata["physical_page_count"] is None
    assert result.complete_supported_representation


def test_omml_preserves_tree_and_never_flattens_away_fraction(tmp_path):
    result = parse(
        tmp_path,
        docx_parts(
            "<w:p><m:oMath><m:f><m:num><m:r><m:t>A</m:t></m:r></m:num><m:den><m:r><m:t>B</m:t></m:r></m:den></m:f></m:oMath></w:p>"
        ),
    )
    math = result.math[0]
    assert math["representation"] == "OMML_SOURCE_TREE_JSON"
    assert math["tree"]["children"][0]["value"]["tag"] == f"{{{office.M}}}f"
    assert "OMML_SOURCE_TREE_JSON" in result.blocks[0].text
    assert office.sha(office.canonical(math["tree"]).encode()) == math["canonical_tree_sha256"]
    assert result.blocks[0].text != "AB"


def test_embedded_object_is_explicit_gap_not_a_guessed_formula(tmp_path):
    result = parse(
        tmp_path,
        docx_parts(
            '<w:p><w:r><w:t>Original context</w:t><w:object><o:OLEObject ProgID="Equation.DSMT4"/></w:object></w:r></w:p>'
        ),
    )
    assert result.blocks[0].text == "Original context"
    assert [g.code for g in result.gaps] == ["unsupported_embedded_or_visual_content"]
    assert not result.complete_supported_representation
    assert result.hints[result.blocks[0].block_id]["excluded"] == "native_source_representation_incomplete"
    assert result.hints[result.blocks[0].block_id]["coverage_gap_indices"] == [0]


def test_tracked_changes_and_font_symbols_do_not_become_final_text(tmp_path):
    result = parse(
        tmp_path,
        docx_parts(
            '<w:p><w:r><w:t>Accepted context</w:t></w:r><w:ins><w:r><w:t>Unapproved change</w:t></w:r></w:ins><w:r><w:sym w:font="Unknown" w:char="F044"/></w:r></w:p>'
        ),
    )
    assert result.blocks[0].text == "Accepted context"
    assert {g.code for g in result.gaps} == {"unresolved_tracked_change", "unsupported_font_symbol_mapping"}


def test_footnote_has_distinct_native_part_identity(tmp_path):
    parts = docx_parts()
    parts["word/_rels/document.xml.rels"] = relationship("footnotes.xml", "footnotes")
    parts["word/footnotes.xml"] = (
        f'<w:footnotes xmlns:w="{office.W}"><w:footnote w:id="1"><w:p><w:r><w:t>Original footnote</w:t></w:r></w:p></w:footnote></w:footnotes>'
    )
    result = parse(tmp_path, parts)
    assert len(result.blocks) == 2
    assert result.hints[result.blocks[1].block_id]["native_locator"]["role"] == "FOOTNOTE"


def test_xlsx_formula_and_cache_are_separate_and_never_calculated(tmp_path):
    result = parse(
        tmp_path, xlsx_parts('<c r="A1"><f>1+1</f><v>7</v></c><c r="B1"><f>SUM(A1:A2)</f></c>'), "XLSX"
    )
    assert [b.text for b in result.blocks] == ["1+1", "7", "SUM(A1:A2)"]
    values = [result.hints[b.block_id]["native_locator"] for b in result.blocks]
    assert values[0]["kind"] == "formula_expression" and values[0]["evaluated"] is False
    assert values[1]["kind"] == "cached_result_not_recomputed"
    assert values[0]["sheet_state"] == "hidden" and values[0]["merged_ranges"] == ["A1:B1"]
    assert any(g.code == "formula_cached_result_missing" for g in result.gaps)
    assert result.hints[result.blocks[-1].block_id]["excluded"] == "native_source_representation_incomplete"
    assert result.hints[result.blocks[0].block_id]["representation_complete"]


def test_xlsx_shared_strings_preserve_literal_text_and_lexical_numbers(tmp_path):
    parts = xlsx_parts('<c r="A1" t="s"><v>0</v></c><c r="B1"><v>1.00</v></c>')
    parts["xl/_rels/workbook.xml.rels"] = (
        f'<Relationships xmlns="{office.P}"><Relationship Id="r1" Type="{office.R}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="r2" Type="{office.R}/sharedStrings" Target="sharedStrings.xml"/></Relationships>'
    )
    parts["xl/sharedStrings.xml"] = (
        f'<sst xmlns="{office.S}"><si><r><t>Exact </t></r><r><t>rich string</t></r></si></sst>'
    )
    result = parse(tmp_path, parts, "XLSX")
    assert [b.text for b in result.blocks] == ["Exact rich string", "1.00"]


@pytest.mark.parametrize("address", ["A0", "XFE1", "A1048577", "a1", "../A1"])
def test_invalid_cell_identity_or_bounds_rejected(tmp_path, address):
    with pytest.raises(ValueError, match="office_xlsx_cell_"):
        parse(tmp_path, xlsx_parts(f'<c r="{address}"><v>1</v></c>'), "XLSX")


@pytest.mark.parametrize("kind", ["DOCX", "XLSX"])
def test_main_content_type_can_be_declared_by_xml_default(tmp_path, kind):
    parts = docx_parts() if kind == "DOCX" else xlsx_parts()
    mime = office.DOCX_MAIN if kind == "DOCX" else office.XLSX_MAIN
    parts["[Content_Types].xml"] = (
        f'<Types xmlns="{office.CT}"><Default Extension="XmL" ContentType="{mime}"/></Types>'
    )
    assert len(parse(tmp_path, parts, kind).blocks) == 1


def test_override_controls_opc_type_without_renaming_the_part(tmp_path):
    parts = xlsx_parts()
    parts["[Content_Types].xml"] = (
        f'<Types xmlns="{office.CT}"><Override PartName="/XL/WorkBOOK.xml" ContentType="{office.XLSX_MAIN}"/>'
        f'<Default Extension="xml" ContentType="{office.DOCX_MAIN}"/></Types>'
    )
    assert len(parse(tmp_path, parts, "XLSX").blocks) == 1
    with pytest.raises(ValueError, match="office_docx_main_type_mismatch"):
        parse(tmp_path, parts, "DOCX")


@pytest.mark.parametrize(
    ("extra", "error"),
    [
        ('<Default Extension="XML" ContentType="x"/>', "duplicate_content_type"),
        ('<Override PartName="/Word/DOCUMENT.xml" ContentType="x"/>', "duplicate_content_type"),
        (
            '<Default Extension="bin" ContentType="application/vnd.ms-office.vbaProject"/>',
            "macros_unsupported",
        ),
        (
            '<Default Extension="bin" ContentType="application/vnd.ms-word.document.MACROENABLED.main+xml"/>',
            "macros_unsupported",
        ),
    ],
)
def test_content_type_defaults_cannot_bypass_guards(tmp_path, extra, error):
    parts = docx_parts()
    parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
        "</Types>", f'<Default Extension="xml" ContentType="application/xml"/>{extra}</Types>'
    )
    with pytest.raises(ValueError, match=error):
        parse(tmp_path, parts)


def test_main_format_is_not_guessed_from_extension(tmp_path):
    with pytest.raises(ValueError, match="office_xlsx_main_type_mismatch"):
        parse(tmp_path, docx_parts(), "XLSX")


@pytest.mark.parametrize("name", ["../escape.xml", "/absolute.xml", "word\\bad.xml", "C:/drive.xml"])
def test_zip_paths_rejected_even_without_extracting(tmp_path, name):
    with pytest.raises(ValueError, match="office_unsafe_zip_member"):
        parse(tmp_path, {**docx_parts(), name: b"not source text"})


def test_duplicate_zip_parts_rejected(tmp_path):
    p = tmp_path / "duplicate.docx"
    with pytest.warns(UserWarning, match="Duplicate name"):
        p.write_bytes(archive(docx_parts(), [("word/document.xml", b"<different/>")]))
    with pytest.raises(ValueError, match="office_duplicate_zip_member"):
        office.parse_office(p, scope(), "DOCX")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-32"])
def test_dtd_entity_forbidden_in_any_supported_encoding(tmp_path, encoding):
    parts = docx_parts()
    parts["word/document.xml"] = '<!DOCTYPE a [<!ENTITY injected "bad">]><a/>'.encode(encoding)
    with pytest.raises(ValueError, match="office_dtd_or_entity_forbidden"):
        parse(tmp_path, parts)


def test_macro_and_external_main_rejected_without_execution(tmp_path):
    parts = docx_parts()
    parts["word/vbaProject.bin"] = b"original non-executable test bytes"
    with pytest.raises(ValueError, match="office_macros_unsupported"):
        parse(tmp_path, parts)
    parts = docx_parts()
    parts["_rels/.rels"] = relationship("https://invalid.example/document.xml", TargetMode="External")
    with pytest.raises(ValueError, match="office_main_relationship_invalid"):
        parse(tmp_path, parts)


def test_size_complexity_and_block_limits_are_enforced(tmp_path):
    with pytest.raises(ValueError, match="office_archive_byte_limit_or_magic|office_source_file_unavailable"):
        parse(tmp_path, docx_parts(), limits=replace(office.OfficeLimits(), archive_bytes=20))
    with pytest.raises(ValueError, match="office_xml_complexity_limit"):
        parse(tmp_path, docx_parts(), limits=replace(office.OfficeLimits(), xml_nodes=2))
    with pytest.raises(ValueError, match="office_text_or_block_limit"):
        parse(tmp_path, docx_parts(), limits=replace(office.OfficeLimits(), text_characters=2))


def test_sparse_shared_formula_does_not_copy_master_formula(tmp_path):
    result = parse(
        tmp_path,
        xlsx_parts(
            '<c r="A1"><f t="shared" si="0">A2+1</f><v>5</v></c><c r="B1"><f t="shared" si="0"/><v>9</v></c>'
        ),
        "XLSX",
    )
    assert [b.text for b in result.blocks] == ["A2+1", "5", "9"]
    assert any(g.code == "shared_or_empty_formula_not_reconstructed" for g in result.gaps)


def test_native_character_budget_is_inclusive_without_changing_pdf_limits(tmp_path):
    assert office.OfficeLimits().text_characters == 10_000_000
    text = "Original字🙂e\u0301"
    limits = replace(office.OfficeLimits(), text_characters=len(text))
    parts = docx_parts("<w:p><w:r><w:t>" + text + "</w:t></w:r></w:p>")
    assert parse(tmp_path, parts, limits=limits).metadata["text_characters"] == len(text)
    with pytest.raises(ValueError, match="office_text_or_block_limit"):
        parse(tmp_path, parts, limits=replace(limits, text_characters=len(text) - 1))


@pytest.mark.parametrize("length,segments", [(959, 1), (960, 1), (961, 2)])
def test_canonical_segment_boundary_preserves_unicode_codepoints(tmp_path, length, segments):
    text = ("字🙂e\u0301" * 241)[:length]
    result = parse(tmp_path, docx_parts("<w:p><w:r><w:t>" + text + "</w:t></w:r></w:p>"))
    assert len(result.blocks) == segments
    assert "".join(block.text for block in result.blocks) == text
    for block in result.blocks:
        locator = result.hints[block.block_id]["native_locator"]
        assert locator["representation_sha256"] == office.sha(text.encode("utf-8"))
        assert locator["source_unit_codepoint_length"] == length
        assert block.text == text[locator["representation_start"] : locator["representation_end"]]
