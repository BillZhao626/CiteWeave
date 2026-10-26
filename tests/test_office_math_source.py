"""Original synthetic structural math controls; no model calls or 3GPP body."""

import copy
import hashlib
from dataclasses import asdict
from types import SimpleNamespace
from uuid import UUID
from xml.etree import ElementTree as ET

import pytest
from office_math_fixtures import synthetic_body
from structure_fixtures import FixtureTokenizer
from test_office_parsing import archive, docx_parts

from citeweave.document_profiles import content_hash, document_profile
from citeweave.evidence import Scope
from citeweave.office_parsing import REVISION, M, W, canonical, parse_office, xml_tree
from citeweave.office_structure import native_evidence_payload, parse_office_structure
from citeweave.omml_source import (
    PARSER_REVISION,
    REPRESENTATION,
    decode_math_tree,
    digest,
    encode_math_tree,
    validate_math_source,
)
from citeweave.schemas import NativeEvidenceView
from citeweave.structure import build_children, seal, validate_draft


def parse_original(tmp_path, runs=3, revision=REVISION):
    path = tmp_path / "source.docx"
    path.write_bytes(archive(docx_parts(synthetic_body(runs))))
    return parse_office(
        path,
        Scope(workspace_id=UUID(int=31), kb_id=UUID(int=32), revision_id=UUID(int=33)),
        "DOCX",
        revision=revision,
    )


def modern_draft(tmp_path, runs=3):
    parsed = parse_original(tmp_path, runs, PARSER_REVISION)
    return parsed, build_children(
        parse_office_structure(parsed, document_profile("docx-structure-v2")), FixtureTokenizer()
    )


def test_opt_in_revision_does_not_change_any_v2_canonical_output_or_old_profile(tmp_path):
    parsed = parse_original(tmp_path)
    value = dict(
        blocks=[b.model_dump(mode="json") for b in parsed.blocks],
        hints=parsed.hints,
        metadata=parsed.metadata,
        gaps=[asdict(g) for g in parsed.gaps],
        math=parsed.math,
    )
    assert (
        hashlib.sha256(canonical(value).encode("utf8")).hexdigest()
        == "9ee909418848e08650f50c30396b030119d72fe4b8d394b89d3f49c16c246bbf"
    )
    for name, expected in {
        "docx-structure-v1": "6d67a9f8e7422ca59cdb5fdd07febd77feb6cf738c45bc9b68d6ff6f6c8cdc93",
        "xlsx-structure-v1": "d873de3c34b4d86be70714d68ba2b6bca55c39c7fcf2d6ece2942dd2cea510b6",
        "telecom-protocol-pdf-v2": "97abc9cff3f0eccfc386b9d7cd98beccb045c43874f1232fa9e126efc08227d7",
    }.items():
        assert content_hash(document_profile(name)) == expected
    modern = document_profile("docx-structure-v2")
    legacy = document_profile("docx-structure-v1")
    assert modern["parser_revision"] == PARSER_REVISION != legacy["parser_revision"]
    assert modern["limits"] == legacy["limits"] and modern["office_limits"] == legacy["office_limits"]
    assert modern["source_policy"] == legacy["source_policy"] and modern["provider_outbound"] is False


@pytest.mark.parametrize(
    "body",
    [
        '<m:f><m:fPr><m:type m:val="bar"/></m:fPr><m:num><m:r><m:t>a</m:t></m:r></m:num><m:den><m:r><m:t>b</m:t></m:r></m:den></m:f>',
        "<m:sSubSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sub><m:r><m:t>i</m:t></m:r></m:sub><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSubSup>",
        '<m:nary><m:naryPr><m:chr m:val="∑"/><m:subHide m:val="0"/></m:naryPr><m:e><m:r><m:t>é变量</m:t></m:r></m:e></m:nary>',
        '<x:unknown xmlns:x="urn:original-unknown" x:attribute="exact"><m:r><m:t xml:space="preserve"> &quot;!#@~&amp;();\\ </m:t></m:r> tail </x:unknown>',
    ],
)
def test_formula_structure_nontext_properties_unknown_names_and_malicious_literals_roundtrip(body):
    node = ET.fromstring(f'<m:oMath xmlns:m="{M}" xmlns:w="{W}">{body}</m:oMath>')
    original = xml_tree(node)
    assert decode_math_tree(encode_math_tree(original)) == original


def test_exact_repeated_properties_stay_readable_and_self_contained(tmp_path):
    modern = parse_original(tmp_path, 5, PARSER_REVISION)
    entry = modern.math[0]
    text = validate_math_source(entry)
    assert text.startswith('!"P0"w:rPr(') and text.count('&"P0"') == 5
    assert "m:f(" in text and "m:num(" in text and "m:den(" in text and 'm:type(@{"m:val":"bar"})' in text
    assert "Original Synthetic Font" in text and text.count("Original Synthetic Font") == 1
    assert decode_math_tree(text) == entry["tree"]
    assert entry["source_unit_path"] == modern.hints[modern.blocks[0].block_id]["native_locator"]["path"]
    whole = "".join(block.text for block in modern.blocks)
    assert whole[entry["expression_start"] : entry["expression_end"]] == text


def test_nested_unknown_property_shapes_do_not_create_unbound_overlapping_definitions():
    nested = "<w:rPr><w:rPr><w:b/></w:rPr><w:rPr><w:b/></w:rPr></w:rPr>"
    body = f'<m:oMath xmlns:m="{M}" xmlns:w="{W}"><m:r>{nested}<m:t>a</m:t></m:r><m:r>{nested}<m:t>b</m:t></m:r></m:oMath>'
    original = xml_tree(ET.fromstring(body))
    assert decode_math_tree(encode_math_tree(original)) == original


@pytest.mark.parametrize("change", ["font", "bar", "numerator", "explicit_default"])
def test_property_operator_direction_and_absent_default_are_not_normalized_away(tmp_path, change):
    parsed = parse_original(tmp_path, 3, PARSER_REVISION)
    original = parsed.math[0]["tree"]
    changed = copy.deepcopy(original)
    nodes = []

    def walk(node):
        nodes.append(node)
        for child in node["children"]:
            walk(child["value"])

    walk(changed)
    if change == "font":
        next(n for n in nodes if n["tag"] == "{" + W + "}rFonts")["attributes"]["{" + W + "}ascii"] = (
            "Other Synthetic Font"
        )
    elif change == "bar":
        next(n for n in nodes if n["tag"] == "{" + M + "}type")["attributes"]["{" + M + "}val"] = "noBar"
    elif change == "numerator":
        node = next(n for n in nodes if n["tag"] == "{" + M + "}f")
        node["children"][1], node["children"][2] = node["children"][2], node["children"][1]
    else:
        next(n for n in nodes if n["tag"] == "{" + W + "}b")["attributes"]["{" + W + "}val"] = "1"
    assert encode_math_tree(changed) != encode_math_tree(original)
    assert decode_math_tree(encode_math_tree(changed)) == changed


@pytest.mark.parametrize(
    "value",
    [
        '&"P0"',
        '!"P0"w:rPr();m:oMath(&"P0")',
        '!"P0"w:rPr()!"P0"w:rPr();m:oMath(&"P0"&"P0")',
        '!"P0"w:rPr(&"P0");m:oMath(&"P0"&"P0")',
        '!"P0"m:rPr();m:oMath(&"P0"&"P0")',
        'm:oMath(@{"m:val":"a","m:val":"b"})',
        'm:oMath(@{"m:val":"a","{http://schemas.openxmlformats.org/officeDocument/2006/math}val":"b"})',
        "m:oMath(#[])",
        "m:oMath()trailing",
        "m:oMath(",
    ],
)
def test_incomplete_circular_duplicate_forged_and_malformed_property_source_rejected(value):
    with pytest.raises(ValueError):
        decode_math_tree(value)


def test_sidecar_cannot_be_tampered_even_if_one_hash_is_recomputed(tmp_path):
    entry = parse_original(tmp_path, 3, PARSER_REVISION).math[0]
    changed = copy.deepcopy(entry)
    changed["source_expression"] = changed["source_expression"].replace("variable0", "altered0")
    changed["serialized_representation_sha256"] = digest(changed["source_expression"])
    with pytest.raises(ValueError, match="sidecar_identity_mismatch"):
        validate_math_source(changed)
    changed = copy.deepcopy(entry)
    changed["tree"]["text"] = "different original source"
    changed["canonical_tree_sha256"] = digest(canonical(changed["tree"]))
    with pytest.raises(ValueError, match="sidecar_identity_mismatch"):
        validate_math_source(changed)


def test_formula_fragment_native_readback_retains_whole_original_structure_but_not_full_citation(tmp_path):
    parsed, draft = modern_draft(tmp_path, 90)
    entry = parsed.math[0]
    assert len(entry["source_expression"]) > 960 and len(parsed.blocks) > 1
    assert all(h["representation_scope"] == "SOURCE_UNIT_FRAGMENT" for h in parsed.hints.values())
    atom = next(a for a in draft["chunks"] if "m:num" in a["text"])
    scope = parsed.blocks[0].scope
    version = SimpleNamespace(
        id=scope.revision_id,
        kb_id=scope.kb_id,
        profile=draft["artifact"]["profile"],
        source_sha256=parsed.metadata["source_sha256"],
    )
    artifact = SimpleNamespace(
        version_id=version.id,
        state="PUBLISHED",
        profile=version.profile,
        profile_hash=draft["artifact"]["profile_hash"],
    )
    chunk = SimpleNamespace(
        id=UUID(atom["id"]), version_id=version.id, block=atom["block"], evidence=atom["evidence"]
    )
    output = NativeEvidenceView.model_validate(
        native_evidence_payload(version, artifact, draft["nodes"][0]["details"], chunk, scope.workspace_id)
    )
    assert output.quote == atom["text"] and output.representation == REPRESENTATION
    assert len(output.math_sources) == 1
    source = output.math_sources[0]
    assert source.source_expression == entry["source_expression"] and source.source_tree == entry["tree"]
    assert source.quote_covers_complete_expression is False
    assert source.semantic_completeness == "NOT_ESTABLISHED_BY_SOURCE_REPRESENTATION"
    assert output.native_locator.details["quote_covers_full_source_unit"] is False
    changed = copy.deepcopy(draft)
    changed["nodes"][0]["details"]["native_math"][0]["expression_start"] += 1
    seal(changed)
    with pytest.raises(ValueError, match="source_unit_binding_mismatch"):
        validate_draft(changed)


def test_profile_cannot_relabel_legacy_canonical_math_as_modern(tmp_path):
    with pytest.raises(ValueError, match="native_structure_profile_mismatch"):
        parse_office_structure(parse_original(tmp_path), document_profile("docx-structure-v2"))
    path = tmp_path / "source.docx"
    with pytest.raises(ValueError, match="office_parser_revision_unsupported"):
        parse_office(
            path,
            Scope(workspace_id=UUID(int=31), kb_id=UUID(int=32), revision_id=UUID(int=33)),
            "XLSX",
            revision=PARSER_REVISION,
        )


def test_expression_depth_and_source_size_limits_are_finite(monkeypatch):
    with pytest.raises(ValueError, match="tree_limit"):
        decode_math_tree("m:e(" * 129 + ")" * 129)
    monkeypatch.setattr("citeweave.omml_source.MAX_CHARACTERS", 16)
    with pytest.raises(ValueError, match="character_limit"):
        decode_math_tree('m:t(#"too long literal")')


def two_formula_draft(tmp_path, revision=PARSER_REVISION):
    body = (
        synthetic_body(90).replace(
            "</m:oMath>",
            "</m:oMath><m:oMath><m:r><m:t>Independent second formula</m:t></m:r></m:oMath>",
        )
        + "<w:p><w:r><w:t>Original plain source unit without math.</w:t></w:r></w:p>"
    )
    path = tmp_path / "two-formula-source.docx"
    path.write_bytes(archive(docx_parts(body)))
    scope = Scope(workspace_id=UUID(int=31), kb_id=UUID(int=32), revision_id=UUID(int=33))
    parsed = parse_office(path, scope, "DOCX", revision=revision)
    profile = document_profile("docx-structure-v2" if revision == PARSER_REVISION else "docx-structure-v1")
    draft = build_children(parse_office_structure(parsed, profile), FixtureTokenizer())
    assert len(draft["nodes"][0]["details"]["native_math"]) == 2
    return draft


def first_native_payload(draft):
    atom = draft["chunks"][0]
    scope = Scope.model_validate(atom["evidence"]["scope"])
    profile = draft["artifact"]["profile"]
    version = SimpleNamespace(
        id=scope.revision_id, kb_id=scope.kb_id, profile=profile, source_sha256=atom["block"]["source_sha256"]
    )
    artifact = SimpleNamespace(
        version_id=version.id,
        state="PUBLISHED",
        profile=profile,
        profile_hash=draft["artifact"]["profile_hash"],
    )
    chunk = SimpleNamespace(
        id=UUID(atom["id"]), version_id=version.id, block=atom["block"], evidence=atom["evidence"]
    )
    return native_evidence_payload(version, artifact, draft["nodes"][0]["details"], chunk, scope.workspace_id)


def assert_invalid_math_coverage(draft, reason):
    seal(draft)
    with pytest.raises(ValueError, match=reason):
        validate_draft(draft)
    with pytest.raises(ValueError, match=reason):
        first_native_payload(draft)


@pytest.mark.parametrize("remove_all", (False, True))
def test_v3_cannot_publish_or_read_missing_one_or_all_formula_sidecars(tmp_path, remove_all):
    draft = two_formula_draft(tmp_path)
    details = draft["nodes"][0]["details"]
    assert first_native_payload(draft)["math_sources"]
    details["native_math"] = [] if remove_all else details["native_math"][:1]
    assert_invalid_math_coverage(draft, "native_math_source_count_mismatch")


@pytest.mark.parametrize("count", (-1, True, 1.0, "2", None))
def test_v3_rejects_invalid_math_count_declarations_at_publish_and_read(tmp_path, count):
    draft = two_formula_draft(tmp_path)
    for hint in draft["nodes"][0]["details"]["native_locators"].values():
        hint["native_locator"]["math_count"] = count
    assert_invalid_math_coverage(draft, "native_math_source_count_invalid")


def test_v3_rejects_missing_and_inconsistent_segment_math_counts(tmp_path):
    draft = two_formula_draft(tmp_path)
    details = draft["nodes"][0]["details"]
    locations = [hint["native_locator"] for hint in details["native_locators"].values()]
    assert len([location for location in locations if location["path"] == locations[0]["path"]]) > 1
    inconsistent = copy.deepcopy(draft)
    first = next(iter(inconsistent["nodes"][0]["details"]["native_locators"].values()))["native_locator"]
    first["math_count"] += 1
    assert_invalid_math_coverage(inconsistent, "native_math_source_count_inconsistent")
    del locations[0]["math_count"]
    assert_invalid_math_coverage(draft, "native_math_source_count_invalid")


@pytest.mark.parametrize("change", ("unknown_unit", "duplicate_locator", "nonmath_count"))
def test_v3_rejects_unknown_units_duplicate_sidecars_and_false_nonmath_counts(tmp_path, change):
    draft = two_formula_draft(tmp_path)
    details = draft["nodes"][0]["details"]
    if change == "unknown_unit":
        details["native_math"][0]["source_unit_path"] = "/unknown-source-unit"
        reason = "native_math_source_unit_unknown"
    elif change == "duplicate_locator":
        details["native_math"].append(copy.deepcopy(details["native_math"][0]))
        reason = "native_math_duplicate_source_locator"
    else:
        plain = next(
            hint["native_locator"]
            for hint in details["native_locators"].values()
            if hint["native_locator"]["math_count"] == 0
        )
        plain["math_count"] = 1
        reason = "native_math_source_count_mismatch"
    assert_invalid_math_coverage(draft, reason)


def test_v3_coverage_check_does_not_rewrite_legacy_v1_validation_or_readback(tmp_path):
    draft = two_formula_draft(tmp_path, REVISION)
    draft["nodes"][0]["details"]["native_math"] = []
    seal(draft)
    validate_draft(draft)
    assert first_native_payload(draft)["math_sources"] == []
