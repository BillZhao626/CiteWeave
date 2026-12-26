"""Bounded native OOXML adapter for the existing structural ingestion workflow.

Only XML-defined text and structure are serialized. Nothing executes Office code,
resolves an external relationship, calculates a formula, or invents PDF geometry.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import stat
import string
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from citeweave.evidence import Block, Scope

_ASCII_FOLD = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
OFFICE_NS = "urn:schemas-microsoft-com:office:office"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
DOCX_MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
XLSX_MAIN = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
REVISION = "native-ooxml-source-locators-v2-segmented"


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class OfficeLimits:
    archive_bytes: int = 32 * 1024 * 1024
    package_parts: int = 12000
    part_bytes: int = 64 * 1024 * 1024
    inflated_bytes: int = 256 * 1024 * 1024
    compression_ratio: int = 1000
    xml_nodes: int = 2_000_000
    xml_depth: int = 128
    blocks: int = 100000
    # Separate native representation bound, measured against the already acquired
    # official Word source (7,973,440 characters). This changes no PDF/RAG budget.
    text_characters: int = 10_000_000
    cells: int = 200000
    canonical_block_chars: int = 960


@dataclass(frozen=True)
class OfficeGap:
    code: str
    part: str
    locator: str
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class OfficeResult:
    blocks: tuple[Block, ...]
    hints: dict[str, dict]
    metadata: dict
    gaps: tuple[OfficeGap, ...]
    math: tuple[dict, ...]

    @property
    def complete_supported_representation(self):
        return not self.gaps


class Package:
    def __init__(self, payload: bytes, limits: OfficeLimits):
        if not 0 < len(payload) <= limits.archive_bytes or not payload.startswith(b"PK\x03\x04"):
            raise ValueError("office_archive_byte_limit_or_magic")
        self.limits = limits
        self.payload_sha256 = sha(payload)
        try:
            self.archive = zipfile.ZipFile(io.BytesIO(payload))
        except zipfile.BadZipFile:
            raise ValueError("office_invalid_zip") from None
        infos = self.archive.infolist()
        if len(infos) > limits.package_parts:
            raise ValueError("office_package_part_limit")
        self.parts: dict[str, zipfile.ZipInfo] = {}
        total = 0
        for info in infos:
            name = info.filename
            parts = PurePosixPath(name).parts
            if (
                not name
                or info.orig_filename != name
                or name.startswith("/")
                or "\\" in name
                or ":" in name
                or "\x00" in name
                or ".." in parts
                or "." in parts
                or "//" in name
                or stat.S_ISLNK(info.external_attr >> 16)
                or info.flag_bits & 1
                or info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
            ):
                raise ValueError("office_unsafe_zip_member")
            if info.is_dir():
                continue
            if name in self.parts:
                raise ValueError("office_duplicate_zip_member")
            total += info.file_size
            if (
                info.file_size > limits.part_bytes
                or total > limits.inflated_bytes
                or info.file_size > max(info.compress_size, 1) * limits.compression_ratio
            ):
                raise ValueError("office_inflation_limit")
            self.parts[name] = info
        if "[Content_Types].xml" not in self.parts or "_rels/.rels" not in self.parts:
            raise ValueError("office_package_identity_missing")
        self.part_hashes = {}
        # Opaque retained parts remain uninterpreted, but their ZIP integrity is checked.
        try:
            for name, info in self.parts.items():
                count, hasher = 0, hashlib.sha256()
                with self.archive.open(name) as source:
                    while payload_part := source.read(1024 * 1024):
                        count += len(payload_part)
                        if count > info.file_size or count > limits.part_bytes:
                            raise ValueError("office_inflation_limit")
                        hasher.update(payload_part)
                if count != info.file_size:
                    raise ValueError("office_part_size_mismatch")
                self.part_hashes[name] = hasher.hexdigest()
        except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, zlib.error):
            raise ValueError("office_part_crc_or_read_failed") from None
        self.relationships = {}
        types = self.xml("[Content_Types].xml")
        if types.tag != f"{{{CT}}}Types":
            raise ValueError("office_content_types_namespace")
        defaults: dict[str, str] = {}
        overrides: dict[str, str] = {}
        for node in types:
            if node.tag == f"{{{CT}}}Override":
                name = node.attrib.get("PartName", "").lstrip("/")
                type_map = overrides
            elif node.tag == f"{{{CT}}}Default":
                name = node.attrib.get("Extension", "")
                type_map = defaults
            else:
                continue
            key = name.translate(_ASCII_FOLD)
            if not key or key in type_map:
                raise ValueError("office_duplicate_content_type")
            mime = node.attrib.get("ContentType", "")
            if "macroenabled" in mime.lower() or "vbaproject" in mime.lower():
                raise ValueError("office_macros_unsupported")
            type_map[key] = mime
        # Keep the exact physical part name. Only OPC content-type matching
        # folds ASCII case; a part-specific declaration always takes priority.
        self.types: dict[str, str] = {}
        for part in self.parts:
            key = part.translate(_ASCII_FOLD)
            extension = PurePosixPath(key).suffix[1:]
            if key in overrides:
                self.types[part] = overrides[key]
            elif extension in defaults:
                self.types[part] = defaults[extension]
        for name in self.parts:
            if name.lower().endswith("vbaproject.bin"):
                raise ValueError("office_macros_unsupported")
            if name.endswith(".rels"):
                root = self.xml(name)
                if root.tag != f"{{{P}}}Relationships":
                    raise ValueError("office_relationship_namespace")
                mapping = {}
                for rel in root:
                    if rel.tag != f"{{{P}}}Relationship":
                        raise ValueError("office_relationship_shape")
                    identity = rel.attrib.get("Id")
                    if not identity or identity in mapping:
                        raise ValueError("office_relationship_identity")
                    if "vbaProject" in rel.attrib.get("Type", ""):
                        raise ValueError("office_macros_unsupported")
                    mapping[identity] = dict(rel.attrib)
                self.relationships[name] = mapping
        root_relationships = self.relationships["_rels/.rels"]
        mains = [
            rel for rel in root_relationships.values() if rel.get("Type", "").endswith("/officeDocument")
        ]
        if len(mains) != 1 or mains[0].get("TargetMode") == "External":
            raise ValueError("office_main_relationship_invalid")
        self.main_part = self.resolve("", mains[0].get("Target"))
        if self.main_part not in self.parts:
            raise ValueError("office_part_missing")

    def read(self, name):
        if name not in self.parts:
            raise ValueError("office_part_missing")
        try:
            value = self.archive.read(name)
        except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, zlib.error):
            raise ValueError("office_part_crc_or_read_failed") from None
        if len(value) != self.parts[name].file_size:
            raise ValueError("office_part_size_mismatch")
        self.part_hashes[name] = sha(value)
        return value

    def xml(self, name):
        value = self.read(name)
        # Removing nulls catches UTF-16/32 declaration bytes before parsing.
        declaration_probe = value.replace(b"\x00", b"").upper()
        if b"<!DOCTYPE" in declaration_probe or b"<!ENTITY" in declaration_probe:
            raise ValueError("office_dtd_or_entity_forbidden")
        try:
            root = ET.fromstring(value)
        except (ET.ParseError, ValueError):
            raise ValueError("office_invalid_xml") from None
        count = 0
        pending = [(root, 1)]
        while pending:
            node, depth = pending.pop()
            count += 1
            if depth > self.limits.xml_depth or count > self.limits.xml_nodes:
                raise ValueError("office_xml_complexity_limit")
            pending.extend((child, depth + 1) for child in node)
        return root

    @staticmethod
    def resolve(source_part, target):
        if not target or "\\" in target or ":" in target or "#" in target or "?" in target:
            raise ValueError("office_internal_relationship_target_invalid")
        base = [] if target.startswith("/") else list(PurePosixPath(source_part).parent.parts)
        if base == ["."]:
            base = []
        for item in target.lstrip("/").split("/"):
            if not item or item == ".":
                continue
            if item == "..":
                if not base:
                    raise ValueError("office_relationship_escape")
                base.pop()
            else:
                base.append(item)
        return "/".join(base)

    def rels(self, part):
        path = PurePosixPath(part)
        return self.relationships.get(str(path.parent / "_rels" / (path.name + ".rels")), {})


class Builder:
    def __init__(self, package, scope, kind, revision=REVISION):
        self.package, self.scope, self.kind = package, scope, kind
        self.revision = revision
        self.blocks, self.hints, self.gaps, self.math = [], {}, [], []
        self.characters = 0

    def gap(self, code, part, locator, details=None):
        self.gaps.append(OfficeGap(code, part, locator, details or {}))

    def add(self, text, part, locator, **location):
        if not text:
            return
        self.characters += len(text)
        block_limit = self.package.limits.canonical_block_chars
        if type(block_limit) is not int or not 1 <= block_limit <= 960:
            raise ValueError("office_canonical_block_limit_invalid")
        count = (len(text) + block_limit - 1) // block_limit
        if (
            len(self.blocks) + count > self.package.limits.blocks
            or self.characters > self.package.limits.text_characters
        ):
            raise ValueError("office_text_or_block_limit")
        representation_sha = sha(text.encode("utf8"))
        for start in range(0, len(text), block_limit):
            end = min(start + block_limit, len(text))
            native = dict(
                part=part,
                path=locator,
                part_sha256=self.package.part_hashes[part],
                representation_start=start,
                representation_end=end,
                representation_sha256=representation_sha,
                segmented=count > 1,
                source_unit_codepoint_length=len(text),
                source_unit_segment_count=count,
                quote_offset_basis="canonical_segment_codepoints",
                **location,
            )
            identity = native_block_identity(native)
            if identity in self.hints:
                raise ValueError("office_duplicate_logical_locator")
            self.blocks.append(
                Block(
                    scope=self.scope,
                    source_sha256=self.package.payload_sha256,
                    block_id=identity,
                    text=text[start:end],
                    normalizer_revision=self.revision,
                )
            )
            self.hints[identity] = dict(
                source_format=self.kind,
                native_locator=native,
                physical_page=None,
                geometry="NOT_APPLICABLE_NATIVE_TEXT"
                if self.kind in ("TEXT", "MARKDOWN")
                else "NOT_APPLICABLE_NATIVE_OOXML",
            )

    def result(self):
        if not self.blocks:
            raise ValueError("office_no_supported_text")
        descendant_gaps: dict[tuple[str, str], set[int]] = {}
        exact_gaps: dict[tuple[str, str], set[int]] = {}
        for index, gap in enumerate(self.gaps):
            if not gap.locator.startswith("/"):
                continue
            exact_gaps.setdefault((gap.part, gap.locator), set()).add(index)
            components = gap.locator.split("/")
            for end in range(2, len(components) + 1):
                path = "/".join(components[:end])
                descendant_gaps.setdefault((gap.part, path), set()).add(index)
        for block in self.blocks:
            location = self.hints[block.block_id]["native_locator"]
            unresolved = set(descendant_gaps.get((location["part"], location["path"]), ()))
            components = location["path"].split("/")
            for end in range(2, len(components) + 1):
                unresolved.update(exact_gaps.get((location["part"], "/".join(components[:end])), ()))
            indices = sorted(unresolved)
            self.hints[block.block_id]["coverage_gap_indices"] = indices
            self.hints[block.block_id]["representation_complete"] = not unresolved
            self.hints[block.block_id]["representation_scope"] = (
                "SOURCE_UNIT_FRAGMENT" if location["segmented"] else "COMPLETE_SOURCE_UNIT"
            )
            if unresolved:
                # Canonical source text remains available for inspection, while the existing
                # structure parser's exclusion contract can keep incomplete units out of retrieval.
                self.hints[block.block_id]["excluded"] = "native_source_representation_incomplete"
        return OfficeResult(
            tuple(self.blocks),
            self.hints,
            dict(
                revision=self.revision,
                source_format=self.kind,
                source_sha256=self.package.payload_sha256,
                main_part=self.package.main_part,
                parsed_part_hashes=dict(self.package.part_hashes),
                blocks=len(self.blocks),
                text_characters=self.characters,
                opaque_gap_count=len(self.gaps),
                physical_page_count=None,
                formula_calculation="NOT_PERFORMED",
                external_relationships="NEVER_FETCHED",
                product_ready="NOT_ESTABLISHED_BY_PARSER",
            ),
            tuple(self.gaps),
            tuple(self.math),
        )


def xml_tree(node):
    """Lossless parsed tree representation, not an inferred rendered formula."""
    return dict(
        tag=node.tag,
        attributes=dict(node.attrib),
        text=node.text,
        children=[dict(value=xml_tree(child), tail=child.tail) for child in node],
    )


def native_block_identity(locator):
    identity = locator["part"] + ":" + locator["path"]
    if locator.get("segmented"):
        identity += f"#representation[{locator['representation_start']}:{locator['representation_end']}]"
    return identity


def compact_math_tree(node):
    """An explicitly versioned bijective syntax avoids repeating namespace URIs.

    It retains node order, attributes, text, and tails; it is not MathML, LaTeX,
    plain mathematical notation, or an assertion about formula meaning.
    """

    def name(value):
        for namespace, prefix in ((M, "m"), (W, "w")):
            if value.startswith("{" + namespace + "}"):
                return prefix + ":" + value.rsplit("}", 1)[-1]
        return value

    value = {"n": name(node.tag)}
    if node.attrib:
        value["a"] = {name(k): v for k, v in node.attrib.items()}
    if node.text is not None:
        value["t"] = node.text
    children = []
    for child in node:
        item = {"v": compact_math_tree(child)}
        if child.tail is not None:
            item["tail"] = child.tail
        children.append(item)
    if children:
        value["c"] = children
    return value


def parse_docx(package, scope, revision=REVISION):
    if package.types.get(package.main_part) != DOCX_MAIN:
        raise ValueError("office_docx_main_type_mismatch")
    builder = Builder(package, scope, "DOCX", revision)
    from citeweave.equation_source import PARSER_REVISION as EQUATION_REVISION

    converted_equations = {}
    equation_conversion = None
    if revision == EQUATION_REVISION:
        from citeweave.equation_source import MAX_OBJECT_BYTES, MathTypeDecoder
        from citeweave.settings import settings

        if settings().equation_converter_manifest is None:
            raise ValueError("equation_converter_configuration_required")
        decoder = MathTypeDecoder(settings().equation_converter_manifest)
        objects = {}
        # Only immutable, internal Equation.3 objects from the document body.
        # Other parts remain explicit coverage gaps until independently read.
        for element in package.xml(package.main_part).iter(f"{{{OFFICE_NS}}}OLEObject"):
            if element.attrib.get("ProgID") not in {"Equation.3", "Equation.DSMT4"}:
                continue
            rel = package.rels(package.main_part).get(element.attrib.get(f"{{{R}}}id"))
            if (
                rel is None
                or rel.get("TargetMode") == "External"
                or not rel.get("Type", "").endswith("/oleObject")
            ):
                continue
            target = package.resolve(package.main_part, rel["Target"])
            if target not in package.parts or package.parts[target].file_size > MAX_OBJECT_BYTES:
                continue
            payload = package.read(target)
            if not payload.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
                continue
            objects[sha(payload)] = payload
        if objects:
            converted_equations = decoder.decode(objects)
        equation_conversion = dict(decoder.provenance, objects=len(objects), decoded=len(converted_equations))

    def paragraph(node, part, locator, role, location):
        fragments = []
        math_index = 0
        fragment_characters = 0

        def append_fragment(value):
            nonlocal fragment_characters
            fragments.append(value)
            fragment_characters += len(value)

        def visit(child, path):
            nonlocal math_index
            if child.tag == f"{{{M}}}oMath":
                math_index += 1
                tree = xml_tree(child)
                compact_tree = compact_math_tree(child)
                from citeweave.omml_source import PARSER_REVISION, REPRESENTATION, encode_math_tree

                modern = builder.revision in {PARSER_REVISION, EQUATION_REVISION}
                representation = encode_math_tree(tree) if modern else canonical(compact_tree)
                label = REPRESENTATION if modern else "OMML_SOURCE_TREE_JSON"
                prefix = "\n" + label + " "
                entry = dict(
                    part=part,
                    locator=path,
                    representation=label,
                    canonical_tree_sha256=sha(canonical(tree).encode("utf8")),
                    serialized_representation_sha256=sha(representation.encode("utf8")),
                    tree=tree,
                    compact_tree=compact_tree,
                    namespaces={"m": M, "w": W},
                )
                if modern:
                    start = fragment_characters + len(prefix)
                    entry.update(
                        source_expression=representation,
                        source_unit_path=locator,
                        expression_start=start,
                        expression_end=start + len(representation),
                    )
                builder.math.append(entry)
                append_fragment(prefix + representation + "\n")
                return
            if child.tag == f"{{{W}}}object" and revision == EQUATION_REVISION:
                from citeweave.equation_source import REPRESENTATION as EQUATION_REPRESENTATION

                embedded = list(child.iter(f"{{{OFFICE_NS}}}OLEObject"))
                rel = (
                    package.rels(part).get(embedded[0].attrib.get(f"{{{R}}}id"))
                    if len(embedded) == 1
                    else None
                )
                if (
                    embedded
                    and embedded[0].attrib.get("ProgID") in {"Equation.3", "Equation.DSMT4"}
                    and rel is not None
                    and rel.get("TargetMode") != "External"
                    and rel.get("Type", "").endswith("/oleObject")
                ):
                    target = package.resolve(part, rel["Target"])
                    key = package.part_hashes.get(target)
                    converted = converted_equations.get(key)
                    if converted is not None:
                        math_index += 1
                        representation = converted["source_expression"]
                        prefix = "\n" + EQUATION_REPRESENTATION + " "
                        tree = xml_tree(child)
                        start = fragment_characters + len(prefix)
                        builder.math.append(
                            dict(
                                part=part,
                                locator=path,
                                representation=EQUATION_REPRESENTATION,
                                canonical_tree_sha256=sha(canonical(tree).encode("utf8")),
                                serialized_representation_sha256=sha(representation.encode("utf8")),
                                tree=tree,
                                source_expression=representation,
                                source_unit_path=locator,
                                expression_start=start,
                                expression_end=start + len(representation),
                                object_sha256=key,
                                embedded_part=target,
                                relationship_id=embedded[0].attrib[f"{{{R}}}id"],
                                object_id=embedded[0].attrib.get("ObjectID"),
                                converted_source=converted,
                            )
                        )
                        append_fragment(prefix + representation + "\n")
                        return
                builder.gap("equation_native_not_recovered", part, path, dict(node_tag=child.tag))
                return
            if child.tag in {
                f"{{{W}}}object",
                f"{{{W}}}drawing",
                f"{{{W}}}pict",
                f"{{{MC}}}AlternateContent",
            }:
                builder.gap(
                    "unsupported_embedded_or_visual_content",
                    part,
                    path,
                    dict(
                        node_tag=child.tag, source_tree_sha256=sha(canonical(xml_tree(child)).encode("utf8"))
                    ),
                )
                return
            if child.tag in {f"{{{W}}}ins", f"{{{W}}}del", f"{{{W}}}moveFrom", f"{{{W}}}moveTo"}:
                builder.gap("unresolved_tracked_change", part, path, dict(node_tag=child.tag))
                return
            if child.tag == f"{{{W}}}sym":
                builder.gap("unsupported_font_symbol_mapping", part, path, dict(child.attrib))
                return
            if child.tag == f"{{{W}}}t":
                append_fragment(child.text or "")
            elif child.tag == f"{{{W}}}tab":
                append_fragment("\t")
            elif child.tag in {f"{{{W}}}br", f"{{{W}}}cr"}:
                append_fragment("\n")
            elif child.tag in {f"{{{W}}}instrText", f"{{{W}}}fldSimple"}:
                builder.gap("word_field_not_evaluated", part, path)
                if child.tag == f"{{{W}}}instrText":
                    return
            counts: dict[str, int] = {}
            for nested in child:
                counts[nested.tag] = counts.get(nested.tag, 0) + 1
                visit(nested, path + "/" + nested.tag.rsplit("}", 1)[-1] + f"[{counts[nested.tag]}]")

        visit(node, locator)
        properties = node.find(f"{{{W}}}pPr")
        style = properties.find(f"{{{W}}}pStyle") if properties is not None else None
        builder.add(
            "".join(fragments),
            part,
            locator,
            role=role,
            kind="paragraph",
            paragraph_style=style.attrib.get(f"{{{W}}}val") if style is not None else None,
            math_count=math_index,
            **location,
        )

    def container(node, part, locator, role, location=None):
        counts: dict[str, int] = {}
        for child in node:
            counts[child.tag] = counts.get(child.tag, 0) + 1
            path = locator + "/" + child.tag.rsplit("}", 1)[-1] + f"[{counts[child.tag]}]"
            if child.tag == f"{{{W}}}p":
                paragraph(child, part, path, role, location or {})
            elif child.tag == f"{{{W}}}tbl":
                for row_index, row in enumerate(child.findall(f"{{{W}}}tr")):
                    column = 0
                    for cell_index, cell in enumerate(row.findall(f"{{{W}}}tc")):
                        props = cell.find(f"{{{W}}}tcPr")
                        span = props.find(f"{{{W}}}gridSpan") if props is not None else None
                        merge = props.find(f"{{{W}}}vMerge") if props is not None else None
                        width = int(span.attrib.get(f"{{{W}}}val", "1")) if span is not None else 1
                        if width < 1 or width > 16384:
                            raise ValueError("office_table_span_limit")
                        cell_path = path + f"/tr[{row_index + 1}]/tc[{cell_index + 1}]"
                        container(
                            cell,
                            part,
                            cell_path,
                            role,
                            dict(
                                table_path=path,
                                row_index=row_index,
                                column_index=column,
                                grid_span=width,
                                vertical_merge=merge.attrib.get(f"{{{W}}}val", "continue")
                                if merge is not None
                                else None,
                            ),
                        )
                        column += width
            elif child.tag == f"{{{W}}}altChunk":
                builder.gap("unsupported_altchunk", part, path, dict(child.attrib))
            elif child.tag in {f"{{{W}}}sdt", f"{{{W}}}sdtContent", f"{{{W}}}customXml"}:
                container(child, part, path, role, location)
            elif any(
                n.tag in {f"{{{W}}}t", f"{{{M}}}oMath", f"{{{W}}}object", f"{{{W}}}drawing"}
                for n in child.iter()
            ):
                builder.gap("unindexed_container_content", part, path, dict(node_tag=child.tag))

    main = package.xml(package.main_part)
    body = main.find(f"{{{W}}}body")
    if main.tag != f"{{{W}}}document" or body is None:
        raise ValueError("office_docx_document_shape")
    container(body, package.main_part, "/document/body", "BODY")
    supported_roles = {
        "/footnotes": "FOOTNOTE",
        "/endnotes": "ENDNOTE",
        "/header": "HEADER",
        "/footer": "FOOTER",
        "/comments": "COMMENT",
    }
    for rel in package.rels(package.main_part).values():
        suffix = next((key for key in supported_roles if rel.get("Type", "").endswith(key)), None)
        if suffix is None:
            continue
        if rel.get("TargetMode") == "External":
            builder.gap("external_source_part_not_fetched", package.main_part, "relationship:" + rel["Id"])
            continue
        part = package.resolve(package.main_part, rel["Target"])
        root = package.xml(part)
        if suffix in {"/footnotes", "/endnotes", "/comments"}:
            for index, note in enumerate(root):
                container(
                    note,
                    part,
                    f"/{root.tag.rsplit('}', 1)[-1]}/{note.tag.rsplit('}', 1)[-1]}[{index + 1}]",
                    supported_roles[suffix],
                )
        else:
            container(root, part, "/" + root.tag.rsplit("}", 1)[-1], supported_roles[suffix])
    result = builder.result()
    if equation_conversion is not None:
        result.metadata["equation_conversion"] = equation_conversion
    return result


def parse_xlsx(package, scope):
    if package.types.get(package.main_part) != XLSX_MAIN:
        raise ValueError("office_xlsx_main_type_mismatch")
    builder = Builder(package, scope, "XLSX")
    workbook = package.xml(package.main_part)
    if workbook.tag != f"{{{S}}}workbook":
        raise ValueError("office_xlsx_workbook_shape")
    rels = package.rels(package.main_part)
    shared = []
    for rel in rels.values():
        if rel.get("Type", "").endswith("/sharedStrings"):
            if rel.get("TargetMode") == "External":
                raise ValueError("office_external_shared_strings")
            strings_part = package.resolve(package.main_part, rel["Target"])
            string_root = package.xml(strings_part)
            if string_root.tag != f"{{{S}}}sst" or any(n.tag != f"{{{S}}}si" for n in string_root):
                raise ValueError("office_xlsx_shared_strings_shape")
            shared = ["".join(n.text or "" for n in item.iter(f"{{{S}}}t")) for item in string_root]
    seen_cells, cell_count = set(), 0
    sheets = workbook.find(f"{{{S}}}sheets")
    if sheets is None:
        raise ValueError("office_xlsx_sheets_missing")
    for sheet in sheets:
        rid = sheet.attrib.get(f"{{{R}}}id")
        rel = rels.get(rid)
        if (
            rel is None
            or not rel.get("Type", "").endswith("/worksheet")
            or rel.get("TargetMode") == "External"
        ):
            raise ValueError("office_xlsx_sheet_relationship_invalid")
        part = package.resolve(package.main_part, rel["Target"])
        root = package.xml(part)
        if root.tag != f"{{{S}}}worksheet":
            raise ValueError("office_xlsx_worksheet_shape")
        merged = [n.attrib.get("ref") for n in root.findall(f"{{{S}}}mergeCells/{{{S}}}mergeCell")]
        for cell in root.findall(f"{{{S}}}sheetData/{{{S}}}row/{{{S}}}c"):
            address = cell.attrib.get("r", "")
            if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", address) or (part, address) in seen_cells:
                raise ValueError("office_xlsx_cell_identity_invalid")
            coordinate = re.fullmatch(r"([A-Z]+)([0-9]+)", address)
            if coordinate is None:
                raise ValueError("office_xlsx_cell_identity_invalid")
            letters, row = coordinate.groups()
            column = 0
            for letter in letters:
                column = column * 26 + ord(letter) - ord("A") + 1
            if column > 16384 or int(row) > 1048576:
                raise ValueError("office_xlsx_cell_bounds")
            seen_cells.add((part, address))
            cell_count += 1
            if cell_count > package.limits.cells:
                raise ValueError("office_xlsx_cell_limit")
            kind = cell.attrib.get("t", "n")
            if kind not in {"n", "s", "inlineStr", "b", "e", "str", "d"}:
                raise ValueError("office_xlsx_cell_type_unsupported")
            location = dict(
                sheet_name=sheet.attrib.get("name"),
                sheet_id=sheet.attrib.get("sheetId"),
                sheet_state=sheet.attrib.get("state", "visible"),
                cell=address,
                cell_type=kind,
                style_index=cell.attrib.get("s"),
                merged_ranges=merged,
            )
            formula = cell.find(f"{{{S}}}f")
            value = cell.find(f"{{{S}}}v")
            prefix = "/worksheet/cell[" + address + "]"
            if formula is not None:
                if formula.text:
                    builder.add(
                        formula.text,
                        part,
                        prefix + "/formula",
                        kind="formula_expression",
                        formula_attributes=dict(formula.attrib),
                        evaluated=False,
                        **location,
                    )
                else:
                    builder.gap(
                        "shared_or_empty_formula_not_reconstructed", part, prefix, dict(formula.attrib)
                    )
                if value is None or value.text is None:
                    builder.gap("formula_cached_result_missing", part, prefix)
            if kind == "inlineStr":
                inline = cell.find(f"{{{S}}}is")
                text = "".join(n.text or "" for n in inline.iter(f"{{{S}}}t")) if inline is not None else ""
            elif kind == "s":
                try:
                    idx = int(value.text)
                    if idx < 0:
                        raise IndexError
                    text = shared[idx]
                except (TypeError, ValueError, IndexError, AttributeError):
                    raise ValueError("office_xlsx_shared_string_invalid") from None
            else:
                text = value.text if value is not None and value.text is not None else ""
            builder.add(
                text,
                part,
                prefix + ("/cached_value" if formula is not None else "/value"),
                kind="cached_result_not_recomputed" if formula is not None else "literal_cell_value",
                **location,
            )
        for rel in package.rels(part).values():
            if not rel.get("Type", "").endswith("/hyperlink"):
                builder.gap(
                    "unindexed_sheet_related_part",
                    part,
                    "relationship:" + rel["Id"],
                    dict(relationship_type=rel.get("Type"), external=rel.get("TargetMode") == "External"),
                )
    return builder.result()


def parse_office(
    path: Path, scope: Scope, kind: str, limits: OfficeLimits | None = None, *, revision: str = REVISION
) -> OfficeResult:
    from citeweave.equation_source import PARSER_REVISION as EQUATION_REVISION
    from citeweave.omml_source import PARSER_REVISION

    if (
        revision not in {REVISION, PARSER_REVISION, EQUATION_REVISION}
        or kind != "DOCX"
        and revision != REVISION
    ):
        raise ValueError("office_parser_revision_unsupported")
    limits = limits or OfficeLimits()
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limits.archive_bytes:
        raise ValueError("office_source_file_unavailable")
    package = Package(path.read_bytes(), limits)
    try:
        if kind == "DOCX":
            return parse_docx(package, scope, revision)
        if kind == "XLSX":
            return parse_xlsx(package, scope)
        raise ValueError("office_source_format_unsupported")
    finally:
        package.archive.close()
