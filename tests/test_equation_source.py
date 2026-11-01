"""Authored format and identity controls; these are not real model/TS results."""

import copy
import hashlib

import pytest
from test_office_parsing import archive, docx_parts, relationship, scope

from citeweave import office_parsing as office
from citeweave.document_profiles import document_profile
from citeweave.equation_source import PARSER_REVISION, mathml_expression, validate_equation_source

MATH = b'<math xmlns="http://www.w3.org/1998/Math/MathML"><semantics><mrow><msub><mi>A</mi><mn>2</mn></msub><mo>=</mo><mfrac><mrow><mn>8</mn><mo>+</mo><mn>6</mn></mrow><mn>7</mn></mfrac></mrow><annotation encoding="StarMath 5.0">authored annotation</annotation></semantics></math>'


def test_expression_preserves_scripts_grouping_fraction_and_ignores_annotation():
    assert mathml_expression(MATH) == "(A)_{2} = (8 + 6)/(7)"


@pytest.mark.parametrize(
    "xml",
    [
        b'<!DOCTYPE math [<!ENTITY x "bad">]><math/>',
        b'<math xmlns="https://wrong.example/math"><mn>1</mn></math>',
        b'<math xmlns="http://www.w3.org/1998/Math/MathML"><merror><mtext>bad</mtext></merror></math>',
        b'<math xmlns="http://www.w3.org/1998/Math/MathML"><mfrac><mn>1</mn></mfrac></math>',
        b'<math xmlns="http://www.w3.org/1998/Math/MathML"><mrow>hidden<mn>1</mn></mrow></math>',
        b'<math xmlns="http://www.w3.org/1998/Math/MathML"><annotation encoding="StarMath 5.0">only annotation</annotation></math>',
    ],
)
def test_unsupported_or_malformed_math_cannot_become_literal_source(xml):
    with pytest.raises(ValueError):
        mathml_expression(xml)


def authored_result(tmp_path, monkeypatch, *, external=False, decoded=True, revision=PARSER_REVISION):
    from citeweave import equation_source
    from citeweave.settings import settings

    monkeypatch.setattr(settings(), "equation_converter_manifest", tmp_path / "authored-manifest.json")
    payload = bytes.fromhex("d0cf11e0a1b11ae1") + b"AUTHORED_CFB_PLACEHOLDER_NOT_A_REAL_EQUATION"
    key = hashlib.sha256(payload).hexdigest()

    class AuthoredDecoder:
        provenance = {"origin": "AUTHORED_FORMAT_CONTROL_NOT_REAL_CONVERSION"}

        def __init__(self, _):
            pass

        def decode(self, values):
            assert values == {key: payload}
            if not decoded:
                return {}
            return {
                key: dict(
                    mathml=MATH.decode(),
                    mathml_sha256=hashlib.sha256(MATH).hexdigest(),
                    source_expression=mathml_expression(MATH),
                    conversion=self.provenance,
                    object_sha256=key,
                )
            }

    monkeypatch.setattr(equation_source, "MathTypeDecoder", AuthoredDecoder)
    body = (
        '<w:p><w:r><w:t>Authored rule: </w:t><w:object><o:OLEObject xmlns:r="'
        + office.R
        + '" ProgID="Equation.3" r:id="r1" ObjectID="authored-object"/></w:object><w:t> ends.</w:t></w:r></w:p>'
    )
    parts = docx_parts(body)
    parts["word/_rels/document.xml.rels"] = relationship(
        "https://never-fetch.invalid/object" if external else "embeddings/authored.bin",
        "oleObject",
        **({"TargetMode": "External"} if external else {}),
    )
    parts["word/embeddings/authored.bin"] = payload
    path = tmp_path / "authored.docx"
    path.write_bytes(archive(parts))
    return office.parse_office(path, scope(), "DOCX", revision=revision)


def test_native_math_binding_is_source_object_plus_exact_converted_expression(tmp_path, monkeypatch):
    result = authored_result(tmp_path, monkeypatch)
    assert result.complete_supported_representation
    assert len(result.math) == 1
    entry = result.math[0]
    assert validate_equation_source(entry) == "(A)_{2} = (8 + 6)/(7)"
    assert entry["embedded_part"] == "word/embeddings/authored.bin"
    assert entry["object_id"] == "authored-object"
    assert entry["locator"] == "/document/body/p[1]/r[1]/object[1]"
    text = "".join(b.text for b in result.blocks)
    assert text[entry["expression_start"] : entry["expression_end"]] == entry["source_expression"]
    assert result.hints[result.blocks[0].block_id]["native_locator"]["math_count"] == 1
    for field, value in [("source_expression", "wrong"), ("object_sha256", "0" * 64), ("tree", {})]:
        invalid = copy.deepcopy(entry)
        invalid[field] = value
        with pytest.raises(ValueError):
            validate_equation_source(invalid)


@pytest.mark.parametrize("external,decoded", [(True, False), (False, False)])
def test_failed_or_external_conversion_retains_explicit_excluded_unit(
    tmp_path, monkeypatch, external, decoded
):
    result = authored_result(tmp_path, monkeypatch, external=external, decoded=decoded)
    assert not result.math
    assert result.gaps[0].code == "equation_native_not_recovered"
    assert result.hints[result.blocks[0].block_id]["excluded"] == "native_source_representation_incomplete"
    assert result.blocks[0].text == "Authored rule:  ends."


def test_old_profile_does_not_invoke_new_conversion(tmp_path, monkeypatch):
    result = authored_result(tmp_path, monkeypatch, revision=office.REVISION)
    assert not result.math
    assert result.gaps[0].code == "unsupported_embedded_or_visual_content"
    assert document_profile("docx-structure-v2")["parser_revision"] != PARSER_REVISION
    assert document_profile("docx-structure-v3")["parser_revision"] == PARSER_REVISION
