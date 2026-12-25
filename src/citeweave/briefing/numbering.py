"""Read only list membership from a version-verified Word main part.

The published canonical text, quoting boundaries and native block ids are
never rebuilt or modified. A main-body paragraph locator is the only join.
"""

from __future__ import annotations

import re
from xml.etree.ElementTree import Element

from citeweave.office_parsing import OfficeLimits, Package, W

Number = tuple[int, int]


def number_map(data: bytes, hashes: dict[str, str]) -> dict[str, Number]:
    return paragraph_numbers(word_body(data, hashes))


def word_body(data: bytes, hashes: dict[str, str]) -> Element:
    package = Package(data, OfficeLimits())
    try:
        name = package.main_part
        root = package.xml(name)
    finally:
        package.archive.close()
    if package.part_hashes[name] != hashes.get(name):
        raise ValueError("reading_numbering_changed")
    body = root.find(f"{{{W}}}body")
    if body is None:
        raise ValueError("reading_numbering_missing")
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
