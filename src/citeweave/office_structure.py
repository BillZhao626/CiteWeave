"""Native document hierarchy and sidecars in the existing immutable structure contract."""

import re
from dataclasses import asdict

from citeweave.document_profiles import (
    canonical_blocks_hash,
    content_hash,
    native_source,
    native_text,
    validate_profile,
)
from citeweave.evidence import EvidenceSpan
from citeweave.office_parsing import OfficeResult, native_block_identity
from citeweave.structure import _atom, identity
from citeweave.tokenization import TOKENIZERS


def parse_office_structure(result: OfficeResult, profile):
    validate_profile(profile)
    if (
        not native_source(profile)
        or result.metadata["source_format"] != profile["source_format"]
        or result.metadata["revision"] != profile["parser_revision"]
    ):
        raise ValueError("native_structure_profile_mismatch")
    blocks = result.blocks
    if not blocks or any(
        b.scope != blocks[0].scope or b.source_sha256 != blocks[0].source_sha256 for b in blocks
    ):
        raise ValueError("native_structure_source_mismatch")
    canonical_sha = canonical_blocks_hash(blocks)
    profile_hash = content_hash(profile)
    aid = identity("artifact", str(blocks[0].scope.revision_id), canonical_sha, profile_hash)
    artifact = dict(
        id=aid,
        version_id=str(blocks[0].scope.revision_id),
        parser_revision=profile["parser_revision"],
        profile=profile,
        profile_hash=profile_hash,
        canonical_sha=canonical_sha,
        tokenizers=TOKENIZERS,
        state="DRAFT",
    )
    chunks, memberships, nodes = [], {}, []
    for block in blocks:
        values = [
            _atom(block, start, min(start + 160, len(block.text))) for start in range(0, len(block.text), 160)
        ]
        chunks.extend(values)
        memberships[block.block_id] = [value["id"] for value in values]
    if not chunks or len(chunks) > profile["limits"]["atoms"]:
        raise ValueError("structural_atom_limit")

    def node(kind, title, parent, order, location, heading=()):
        item = dict(
            id=identity("node", aid, kind, list(heading), None, order),
            artifact_id=aid,
            parent_node_id=parent,
            kind=kind,
            number=None,
            title=title,
            heading_ids=list(heading),
            content_ids=[],
            reading_order=order,
            page_start=0,
            page_end=0,
            confidence="VERIFIED_RULE",
            reasons=["native_source_lines"] if native_text(profile) else ["native_ooxml_authored_structure"],
            details=dict(
                source_format=profile["source_format"],
                native_locator=location,
                physical_page_semantics="NOT_APPLICABLE",
            ),
        )
        nodes.append(item)
        return item

    root = node("document", "", None, 0, {})
    root["details"].update(
        canonical_blocks={b.block_id: content_hash(b.model_dump(mode="json")) for b in blocks},
        exclusions={bid: hint["excluded"] for bid, hint in result.hints.items() if hint.get("excluded")},
        native_metadata=result.metadata,
        native_locators=result.hints,
        native_coverage=[asdict(gap) for gap in result.gaps],
        native_math=list(result.math),
    )
    part_nodes: dict[str, dict] = {}
    heading_stack: dict[str, list[tuple[int, dict]]] = {}
    block_parents: dict[str, str] = {}
    for order, block in enumerate(blocks, 1):
        hint = result.hints[block.block_id]
        locator = hint["native_locator"]
        part = locator["part"]
        if part not in part_nodes:
            part_nodes[part] = node(
                "native_sheet" if profile["source_format"] == "XLSX" else "native_part",
                locator.get("sheet_name") or part,
                root["id"],
                order,
                dict(part=part, part_sha256=locator["part_sha256"]),
            )
            heading_stack[part] = []
        if hint.get("excluded"):
            continue
        current = heading_stack[part][-1][1] if heading_stack[part] else part_nodes[part]
        style = locator.get("paragraph_style") or ""
        heading = re.fullmatch(r"Heading([1-9])", style, re.I)
        if heading and locator["representation_start"] == 0:
            level = int(heading[1])
            while heading_stack[part] and heading_stack[part][-1][0] >= level:
                heading_stack[part].pop()
            parent = heading_stack[part][-1][1] if heading_stack[part] else part_nodes[part]
            current = node(
                "native_section", block.text, parent["id"], order, locator, memberships[block.block_id]
            )
            heading_stack[part].append((level, current))
        current["content_ids"].extend(memberships[block.block_id])
        block_parents[block.block_id] = current["id"]
    return dict(artifact=artifact, nodes=nodes, chunks=chunks, children=[], block_parents=block_parents)


def _native_math_entries_by_unit(details):
    """Check v3 sidecar coverage against every segment's source-unit declaration."""
    declared: dict[tuple[str, str], int] = {}
    for hint in details["native_locators"].values():
        locator = hint["native_locator"]
        part, path, count = locator.get("part"), locator.get("path"), locator.get("math_count")
        if type(part) is not str or not part or type(path) is not str or not path:
            raise ValueError("native_math_source_unit_invalid")
        if type(count) is not int or count < 0:
            raise ValueError("native_math_source_count_invalid")
        key = (part, path)
        if key in declared and declared[key] != count:
            raise ValueError("native_math_source_count_inconsistent")
        declared[key] = count
    entries = details["native_math"]
    if type(entries) is not list:
        raise ValueError("native_math_source_entries_invalid")
    grouped: dict[tuple[str, str], list[dict]] = {key: [] for key in declared}
    seen: set[tuple[str, str]] = set()
    for entry in entries:
        if type(entry) is not dict:
            raise ValueError("native_math_source_entry_invalid")
        part, path, locator = entry.get("part"), entry.get("source_unit_path"), entry.get("locator")
        if type(part) is not str or type(path) is not str or type(locator) is not str:
            raise ValueError("native_math_source_unit_invalid")
        key = (part, path)
        if key not in declared:
            raise ValueError("native_math_source_unit_unknown")
        if not locator.startswith(path + "/"):
            raise ValueError("native_math_source_unit_binding_mismatch")
        identity = (part, locator)
        if identity in seen:
            raise ValueError("native_math_duplicate_source_locator")
        seen.add(identity)
        grouped[key].append(entry)
    if any(len(grouped[key]) != count for key, count in declared.items()):
        raise ValueError("native_math_source_count_mismatch")
    return grouped


def native_evidence_payload(version, artifact, root_details, chunk, workspace):
    """Validate an authorized immutable chunk before exposing its native source location."""
    from citeweave.evidence import Block, Scope, resolve_span

    validate_profile(version.profile)
    if (
        not native_source(version.profile)
        or artifact.state != "PUBLISHED"
        or artifact.version_id != version.id
        or artifact.profile != version.profile
        or artifact.profile_hash != content_hash(version.profile)
    ):
        raise ValueError("native_evidence_not_published")
    block, span = Block.model_validate(chunk.block), EvidenceSpan.model_validate(chunk.evidence)
    if (
        chunk.version_id != version.id
        or str(span.scope.revision_id) != str(version.id)
        or str(span.id) != str(chunk.id)
        or block.source_sha256 != version.source_sha256
        or root_details["canonical_blocks"].get(block.block_id) != content_hash(chunk.block)
    ):
        raise ValueError("native_evidence_identity_mismatch")
    quote = resolve_span(
        span, block, Scope(workspace_id=workspace, kb_id=version.kb_id, revision_id=version.id)
    )
    hint = root_details["native_locators"][block.block_id]
    locator = hint["native_locator"]
    metadata = root_details["native_metadata"]
    if (
        metadata["source_sha256"] != version.source_sha256
        or metadata["source_format"] != version.profile["source_format"]
        or block.block_id != native_block_identity(locator)
        or metadata["parsed_part_hashes"].get(locator["part"]) != locator["part_sha256"]
    ):
        raise ValueError("native_evidence_locator_mismatch")
    native_details = {k: v for k, v in locator.items() if k not in {"part", "path", "part_sha256"}}
    native_details["quote_source_unit_start"] = locator["representation_start"] + span.start_offset
    native_details["quote_source_unit_end"] = locator["representation_start"] + span.end_offset
    native_details["quote_covers_full_source_unit"] = (
        native_details["quote_source_unit_start"] == 0
        and native_details["quote_source_unit_end"] == locator["source_unit_codepoint_length"]
    )
    native_details["representation_completeness_scope"] = (
        "LITERAL_UTF8_LINE"
        if native_text(version.profile)
        else "SUPPORTED_CANONICAL_FRAGMENT_ONLY_NOT_FORMULA_SEMANTIC_COMPLETENESS"
    )
    from citeweave.equation_source import PARSER_REVISION as EQUATION_REVISION
    from citeweave.omml_source import PARSER_REVISION, REPRESENTATION, validate_math_source

    math_sources = []
    if version.profile["parser_revision"] in {PARSER_REVISION, EQUATION_REVISION}:
        entries = _native_math_entries_by_unit(root_details)[(locator["part"], locator["path"])]
        quote_start, quote_end = (
            native_details["quote_source_unit_start"],
            native_details["quote_source_unit_end"],
        )
        for entry in entries:
            start, end = entry["expression_start"], entry["expression_end"]
            if start >= quote_end or end <= quote_start:
                continue
            expression = validate_math_source(entry)
            common_start, common_end = max(start, quote_start), min(end, quote_end)
            if (
                end - start != len(expression)
                or not entry["locator"].startswith(locator["path"] + "/")
                or expression[common_start - start : common_end - start]
                != quote[common_start - quote_start : common_end - quote_start]
            ):
                raise ValueError("native_math_quote_binding_mismatch")
            math_sources.append(
                dict(
                    representation=entry["representation"],
                    native_path=entry["locator"],
                    source_unit_path=entry["source_unit_path"],
                    expression_start=start,
                    expression_end=end,
                    source_expression=expression,
                    expression_sha256=entry["serialized_representation_sha256"],
                    source_tree=entry["tree"],
                    tree_sha256=entry["canonical_tree_sha256"],
                    quote_covers_complete_expression=quote_start <= start and quote_end >= end,
                    semantic_completeness="NOT_ESTABLISHED_BY_SOURCE_REPRESENTATION",
                    **(
                        dict(
                            conversion=dict(
                                **entry["converted_source"],
                                embedded_part=entry["embedded_part"],
                                relationship_id=entry["relationship_id"],
                                object_id=entry["object_id"],
                            )
                        )
                        if "converted_source" in entry
                        else {}
                    ),
                )
            )
    gaps = root_details["native_coverage"]
    return dict(
        source_format=version.profile["source_format"],
        document_version_id=version.id,
        evidence_id=chunk.id,
        source_sha256=version.source_sha256,
        source_policy=version.profile["source_policy"],
        quote=quote,
        start_offset=span.start_offset,
        end_offset=span.end_offset,
        native_locator=dict(
            part=locator["part"],
            path=locator["path"],
            part_sha256=locator["part_sha256"],
            details=native_details,
        ),
        representation=(
            "MIXED_NATIVE_MATH_SOURCE_V1"
            if version.profile["parser_revision"] == EQUATION_REVISION
            else REPRESENTATION
            if version.profile["parser_revision"] == PARSER_REVISION
            else "OMML_SOURCE_TREE_JSON"
        )
        if hint["native_locator"].get("math_count")
        else "LITERAL_NATIVE_SOURCE_TEXT",
        math_sources=math_sources,
        representation_complete=hint["representation_complete"],
        coverage_gaps=[gaps[index] for index in hint["coverage_gap_indices"]],
        source_gap_count=len(gaps),
    )


def validate_native_draft(draft):
    """Native-only additions; PDF interpretation and evidence identities are untouched."""
    root = next(n for n in draft["nodes"] if n["parent_node_id"] is None)
    details = root["details"]
    metadata = details["native_metadata"]
    locators = details["native_locators"]
    if (
        metadata["source_format"] != draft["artifact"]["profile"]["source_format"]
        or set(locators) != set(details["canonical_blocks"])
        or metadata["physical_page_count"] is not None
        or any(n["page_start"] != 0 or n["page_end"] != 0 for n in draft["nodes"])
    ):
        raise ValueError("native_structure_metadata_mismatch")
    if details["exclusions"] != {
        bid: hint["excluded"] for bid, hint in locators.items() if hint.get("excluded")
    }:
        raise ValueError("native_structure_exclusion_mismatch")
    blocks = {}
    for atom in draft["chunks"]:
        block = atom["block"]
        blocks[block["block_id"]] = block
        hint = locators[block["block_id"]]
        location = hint["native_locator"]
        if (
            block["boxes"]
            or block["char_boxes"]
            or block["locator_kind"] != "paragraph"
            or block["source_sha256"] != metadata["source_sha256"]
            or block["block_id"] != native_block_identity(location)
            or location["representation_end"] - location["representation_start"] != len(block["text"])
            or metadata["parsed_part_hashes"].get(location["part"]) != location["part_sha256"]
            or any(
                type(i) is not int or not 0 <= i < len(details["native_coverage"])
                for i in hint["coverage_gap_indices"]
            )
            or bool(hint.get("excluded")) == bool(hint["representation_complete"])
        ):
            raise ValueError("native_structure_locator_mismatch")
    units: dict[tuple[str, str], list[tuple[dict, str]]] = {}
    for block_id, block in blocks.items():
        location = locators[block_id]["native_locator"]
        units.setdefault((location["part"], location["path"]), []).append((location, block["text"]))
    from citeweave.evidence import digest

    source_units = {}
    for unit_key, unit in units.items():
        ordered = sorted(unit, key=lambda item: item[0]["representation_start"])
        start = 0
        text_parts = []
        for location, text in ordered:
            if (
                location["representation_start"] != start
                or len(text) > 960
                or location["source_unit_segment_count"] != len(ordered)
            ):
                raise ValueError("native_source_segment_membership_mismatch")
            start += len(text)
            text_parts.append(text)
        value = "".join(text_parts)
        source_units[unit_key] = value
        reconstructed_sha = digest(value)
        if any(
            location["representation_sha256"] != reconstructed_sha
            or location["source_unit_codepoint_length"] != len(value)
            for location, _ in ordered
        ):
            raise ValueError("native_source_segment_reconstruction_mismatch")
    from citeweave.equation_source import PARSER_REVISION as EQUATION_REVISION
    from citeweave.omml_source import PARSER_REVISION, validate_math_source

    if draft["artifact"]["profile"]["parser_revision"] in {PARSER_REVISION, EQUATION_REVISION}:
        _native_math_entries_by_unit(details)
        entries = details["native_math"]
        for entry in entries:
            expression = validate_math_source(entry)
            source_unit = source_units.get((entry["part"], entry["source_unit_path"]))
            start, end = entry["expression_start"], entry["expression_end"]
            if (
                source_unit is None
                or type(start) is not int
                or type(end) is not int
                or not 0 <= start < end <= len(source_unit)
                or end - start != len(expression)
                or source_unit[start:end] != expression
                or not entry["locator"].startswith(entry["source_unit_path"] + "/")
            ):
                raise ValueError("native_math_source_unit_binding_mismatch")
    excluded = set(details["exclusions"])
    atoms = {a["id"]: a for a in draft["chunks"]}
    if any(
        atoms[key]["block"]["block_id"] in excluded
        for child in draft["children"]
        for key in child["span_ids"]
    ):
        raise ValueError("native_incomplete_region_indexed")
