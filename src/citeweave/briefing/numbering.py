"""Read only list membership from a version-verified Word main part.

The published canonical text, quoting boundaries and native block ids are
never rebuilt or modified. A main-body paragraph locator is the only join.
"""

from __future__ import annotations

import logging
import re
from pathlib import PurePosixPath
from xml.etree.ElementTree import Element

from citeweave.office_parsing import OfficeLimits, Package, R, W

from .contract import ListMarker
from .word_scope import WordOutline, read_outline

_LOG = logging.getLogger(__name__)

Number = tuple[int, int]


def number_map(data: bytes, hashes: dict[str, str]) -> dict[str, Number]:
    return paragraph_numbers(word_body(data, hashes))


_W = "{" + W + "}"
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,9})")
_LIST_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"


def _only(parent: Element, child: str) -> Element | None:
    nodes = parent.findall(_W + child)
    return nodes[0] if len(nodes) == 1 else None


def _value(node: Element, child: str) -> str:
    part = _only(node, child)
    return part.get(_W + "val", "") if part is not None else ""


def _definitions(root: Element, child: str, key: str) -> dict[str, Element]:
    valid = {}
    duplicates = set()
    for node in root.findall(_W + child):
        num = node.get(_W + key, "")
        if not _DECIMAL.fullmatch(num):
            continue
        if num in valid:
            duplicates.add(num)
        valid[num] = node
    return {k: v for k, v in valid.items() if k not in duplicates}


def named_templates(package: Package, hashes: dict[str, str]) -> dict[Number, ListMarker]:
    """Read only unambiguous, direct decimal list templates.

    A list id is local to its owner part. No style expansion, implicit list
    levels, overrides, sequence arithmetic, or invented proposal numbers.
    """
    main = PurePosixPath(package.main_part)
    rel = str(main.parent / "_rels" / (main.name + ".rels"))
    candidates = [x for x in package.relationships.get(rel, {}).values() if x.get("Type") == R + "/numbering"]
    if len(candidates) != 1 or candidates[0].get("TargetMode", "Internal") != "Internal":
        return {}
    name = package.resolve(package.main_part, candidates[0].get("Target"))
    if package.types.get(name) != _LIST_TYPE:
        return {}
    if any(not hashes.get(k) or package.part_hashes.get(k) != hashes[k] for k in (rel, name)):
        raise ValueError("reading_numbering_changed")
    root = package.xml(name)
    if root.tag != _W + "numbering":
        return {}
    definitions = _definitions(root, "abstractNum", "abstractNumId")
    templates: dict[str, str] = {}
    for key, definition in definitions.items():
        if any(definition.find(_W + k) is not None for k in ("numStyleLink", "styleLink")):
            continue
        level = _definitions(definition, "lvl", "ilvl").get("0")
        if level is None or _value(level, "numFmt") != "decimal":
            continue
        template = _value(level, "lvlText").strip()
        if not re.fullmatch(r"[^%\r\n]{2,35}%1\s*[:：.、]?", template):
            continue
        node = _only(level, "lvlText")
        if node is None or node.get(_W + "null", "false") not in ("false", "0", "off"):
            continue
        templates[key] = template
    mapped = {}
    for num, instance in _definitions(root, "num", "numId").items():
        if num == "0" or instance.find(_W + "lvlOverride") is not None:
            continue
        ident = _value(instance, "abstractNumId")
        if ident in templates:
            mapped[int(num), 0] = ListMarker(
                number_id=int(num), definition=int(ident), template=templates[ident], sha256=hashes[name]
            )
    return mapped


def declared_markers(body: Element, templates: dict[Number, ListMarker]) -> dict[str, ListMarker]:
    """Ambiguous or edited paragraph properties do not supply an author role."""
    if not templates:
        return {}
    result = {}
    for i, node in enumerate(body.findall(_W + "p"), 1):
        props = _only(node, "pPr")
        if props is None or props.find(_W + "pPrChange") is not None:
            continue
        member = _only(props, "numPr")
        if member is None or any(k.tag not in (_W + "ilvl", _W + "numId") for k in member):
            continue
        raw = _value(member, "numId")
        if _value(member, "ilvl") != "0" or not _DECIMAL.fullmatch(raw):
            continue
        if marker := templates.get((int(raw), 0)):
            result[f"/document/body/p[{i}]"] = marker
    return result


def word_body(
    data: bytes,
    hashes: dict[str, str],
    *,
    markers: dict[str, ListMarker] | None = None,
    outlines: list[WordOutline] | None = None,
) -> Element:
    package = Package(data, OfficeLimits())
    try:
        name = package.main_part
        root = package.xml(name)
        templates = named_templates(package, hashes) if markers is not None else {}
        if outlines is not None:
            try:
                view = read_outline(package, root)
            except ValueError:
                # Broken optional styles must not make unrelated direct
                # body reads fail. A later scope request rechecks the original.
                _LOG.warning("reading_outline_not_prepared")
            else:
                if view is not None:
                    outlines.append(view)
    finally:
        package.archive.close()
    if package.part_hashes[name] != hashes.get(name):
        raise ValueError("reading_numbering_changed")
    body = root.find(f"{{{W}}}body")
    if body is None:
        raise ValueError("reading_numbering_missing")
    if markers is not None:
        markers.update(declared_markers(body, templates))
    return body


def paragraph_numbers(body: Element) -> dict[str, Number]:
    result = {}
    path = f"{{{W}}}pPr/{{{W}}}numPr"
    for idx, node in enumerate(body.findall(f"{{{W}}}p"), 1):
        prop = node.find(path)
        if prop is None:
            continue
        member = prop.find(f"{{{W}}}numId")
        depth = prop.find(f"{{{W}}}ilvl")
        if member is None:
            continue
        key = member.attrib.get(f"{{{W}}}val", "")
        level = depth.attrib.get(f"{{{W}}}val", "") if depth is not None else "0"
        if re.fullmatch("[1-9][0-9]{0,9}", key) and re.fullmatch("[0-8]", level):
            result[f"/document/body/p[{idx}]"] = (int(key), int(level))
    return result
