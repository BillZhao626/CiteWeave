"""Prove the owning *body* section without changing canonical Word locations.

Only a verified main paragraph can supply a heading or a proposal. XML can reject
a quote but never supplies a replacement. Hidden headings still end a scope.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING
from xml.etree.ElementTree import Element

from pydantic import BaseModel, ConfigDict, Field

from citeweave.blobs import LocalBlobStore
from citeweave.office_parsing import OfficeLimits, Package, R, W
from citeweave.settings import settings

if TYPE_CHECKING:
    from .sources import Document, Unit

_W = "{" + W + "}"
_STYLES = "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"
_BREAK = -1
_BODY = 0


@dataclass(frozen=True, slots=True)
class SectionOwner:
    heading: Unit
    level: int
    styles_sha256: str


def _level(props: Element | None) -> int | None:
    """None means inherit. Unknown declarations block, rather than extend, a scope."""
    if props is None:
        return None
    if any(props.find(_W + k) is not None for k in ("pPrChange", "sectPr")):
        return _BREAK
    values = props.findall(_W + "outlineLvl")
    if not values:
        return None
    raw = values[0].get(_W + "val", "")
    if len(values) != 1 or len(raw) != 1 or raw not in "0123456789":
        return _BREAK
    return _BODY if raw == "9" else int(raw) + 1


def _styles(root: Element) -> tuple[dict[str, int], int]:
    """Resolve a paragraph style by id. A style name or numeric id is never a level."""
    styles: dict[str, Element | None] = {}
    defaults = []
    for node in root.findall(_W + "style"):
        key = node.get(_W + "styleId")
        if not key:
            continue
        styles[key] = None if key in styles else node
        if node.get(_W + "type") == "paragraph" and node.get(_W + "default") in {"1", "true", "on"}:
            defaults.append(key)
    levels: dict[str, int] = {}
    for key in styles:
        trail: set[str] = set()
        tag = key
        result = _BREAK
        while tag not in trail:
            if tag in levels:
                result = levels[tag]
                break
            trail.add(tag)
            style = styles.get(tag)
            if style is None or style.get(_W + "type") != "paragraph":
                break
            props = style.findall(_W + "pPr")
            if len(props) > 1:
                break
            direct = _level(props[0] if props else None)
            if direct is not None:
                result = direct
                break
            parents = style.findall(_W + "basedOn")
            if not parents:
                result = _BODY
                break
            if len(parents) != 1:
                break
            tag = parents[0].get(_W + "val", "")
        for candidate in trail:
            levels[candidate] = result
    default = levels[defaults[0]] if len(defaults) == 1 else _BREAK if defaults else _BODY
    return levels, default


def _paragraph(node: Element, levels: dict[str, int], default: int) -> int:
    props = node.findall(_W + "pPr")
    if not props:
        return default
    if len(props) != 1:
        return _BREAK
    prop = props[0]
    direct = _level(prop)
    if direct is not None:
        return direct
    style = prop.findall(_W + "pStyle")
    if not style:
        return default
    if len(style) != 1:
        return _BREAK
    return levels.get(style[0].get(_W + "val", ""), _BREAK)


class WordOutline(BaseModel):
    """Main-body levels only. One character per paragraph or scope barrier.

    0 is body, 1..9 are headings, ? is an uncertain paragraph and | a
    non-paragraph boundary. Tables are outside the outline. An absent or
    unsupported paragraph still consumes its original paragraph number.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    styles_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    main_part: str = Field(min_length=1)
    levels: str = Field(pattern=r"^[0-9?|]*$", max_length=OfficeLimits().xml_nodes)


def read_outline(package: Package, root: Element) -> WordOutline | None:
    main = PurePosixPath(package.main_part)
    rel = str(main.parent / "_rels" / (main.name + ".rels"))
    links = [x for x in package.relationships.get(rel, {}).values() if x.get("Type") == R + "/styles"]
    if len(links) != 1 or links[0].get("TargetMode", "Internal") != "Internal":
        return None
    part = package.resolve(package.main_part, links[0].get("Target"))
    if package.types.get(part) != _STYLES:
        return None
    styles = package.xml(part)
    if styles.tag != _W + "styles":
        return None
    # A nonstandard document-wide default needs a full cascade.
    if styles.find(f"{_W}docDefaults/{_W}pPrDefault/{_W}pPr/{_W}outlineLvl") is not None:
        return None
    levels, default = _styles(styles)
    bodies = root.findall(_W + "body")
    if len(bodies) != 1:
        return None
    chars = bytearray()
    for node in bodies[0]:
        if node.tag == _W + "tbl":
            continue
        if node.tag != _W + "p":
            chars.append(ord("|"))
            continue
        val = _paragraph(node, levels, default)
        chars.append(ord("?") if val == _BREAK else ord("0") + val)
    return WordOutline(
        source_sha256=package.payload_sha256,
        styles_sha256=package.part_hashes[part],
        main_part=package.main_part,
        levels=chars.decode("ascii"),
    )


def _locate(view: WordOutline, doc: Document, wanted: set[str]) -> dict[str, SectionOwner]:
    if view.source_sha256 != doc.source.source_sha256:
        raise ValueError("reading_outline_changed")
    main = view.main_part
    units = {row.block_id: row for row in doc.units if row.eligible and not row.table and not row.boundary}
    current = None
    found: dict[str, SectionOwner] = {}
    n = 0
    for code in view.levels:
        if code == "|":
            current = None
            continue
        n += 1
        key = f"{main}:/document/body/p[{n}]"
        row = units.get(key)
        level = _BREAK if code == "?" else int(code)
        if level != _BODY:
            current = None
            if (
                level > 0
                and row is not None
                and not row.marker
                and 1 <= len(row.text.strip()) <= 160
                and row.level in {0, level}
            ):
                current = SectionOwner(row, level, view.styles_sha256)
        elif row and row.level:
            current = None
        elif key in wanted and current and row and current.heading.pos < row.pos:
            found[key] = current
    return found


def opening_owner(doc: Document, heading: Unit, body: tuple[Unit, ...]) -> SectionOwner | None:
    """Reprove physical adjacency for a small number of plausible openers.

    The ordinary outline deliberately omits tables. Consecutive paragraph
    numbers or retrieval positions alone therefore cannot prove adjacency.
    """
    if not body or heading.pos + 1 != body[0].pos:
        return None
    raw = LocalBlobStore(settings().blob_root).get(doc.source.source_sha256)
    package = Package(raw, OfficeLimits())
    try:
        root = package.xml(package.main_part)
        view = read_outline(package, root)
        if not view or view.source_sha256 != doc.source.source_sha256:
            return None
        if doc.word_outline is not None and doc.word_outline != view:
            raise ValueError("reading_outline_changed")
        owners = _locate(view, doc, {row.block_id for row in body})
        owner = owners.get(body[0].block_id)
        if not owner or owner.heading != heading or any(owners.get(u.block_id) != owner for u in body):
            return None

        # Count only paragraphs when resolving the canonical ID, but walk
        # every body child so that an intervening table or gap ends the run.
        chain = (heading, *body)
        matched = n = 0
        for node in root.findall(_W + "body")[0]:
            if node.tag != _W + "p":
                if matched:
                    return None
                continue
            n += 1
            row = chain[matched]
            if row.block_id != f"{view.main_part}:/document/body/p[{n}]":
                if matched:
                    return None
                continue
            # Refuse stale positions, even a blank Word paragraph hidden
            # by the text projection. Only the original units may be quoted.
            if "".join(t.text or "" for t in node.iter(_W + "t")) != row.text:
                return None
            matched += 1
            if matched == len(chain):
                return owner
        return None
    finally:
        package.archive.close()


def section_owners(doc: Document, wanted: set[str]) -> dict[str, SectionOwner]:
    """The authenticated projection supplies the blob digest and canonical block ids."""
    if not wanted or doc.source.format != "DOCX" or doc.source.kind != "VENDOR_CONTRIBUTION":
        return {}
    raw = LocalBlobStore(settings().blob_root).get(doc.source.source_sha256)
    if doc.word_outline is not None:
        return _locate(doc.word_outline, doc, wanted)
    # Legacy operator layouts and old records reopened with the feature off.
    package = Package(raw, OfficeLimits())
    try:
        view = read_outline(package, package.xml(package.main_part))
        return _locate(view, doc, wanted) if view is not None else {}
    finally:
        package.archive.close()
