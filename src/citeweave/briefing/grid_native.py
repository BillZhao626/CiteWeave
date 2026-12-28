"""Join visible literal values to verified physical coordinates, without reindexing.

Never treat a formatted display, formula, cache, inferred PDF column or merged
area as an independent literal. Use the same bounded OOXML reader as ingestion.
"""

from __future__ import annotations

import re
from xml.etree.ElementTree import Element

from citeweave.document_profiles import content_hash
from citeweave.office_parsing import OfficeLimits, Package, S, W

from .contract import CellAddress


def simple_word_tables(body: Element, *, narrative: dict[str, str] | None = None) -> set[str]:
    """Independent cells and, separately, native prose with a verified shape.

    Never admit a multi-paragraph cell into the value grid. A framed caption
    is not a data cell either. Roles still require authored text evidence.
    """
    result: set[str] = set()
    skip = {
        f"{{{W}}}{n}"
        for n in (
            "gridBefore",
            "gridAfter",
            "hMerge",
            "vMerge",
            "tblPrChange",
            "vanish",
            "del",
            "ins",
            "hidden",
        )
    }
    for index, table in enumerate(body.findall(f"{{{W}}}tbl"), 1):
        if (
            any(
                n.tag in skip or n.tag == f"{{{W}}}gridSpan" and n.get(f"{{{W}}}val") != "1"
                for n in table.iter()
            )
            or table.find(f".//{{{W}}}tbl") is not None
        ):
            continue
        rows = table.findall(f"{{{W}}}tr")
        widths = {len(row.findall(f"{{{W}}}tc")) for row in rows}
        if narrative is not None and rows and len(widths) == 1:
            lengths = [[len(c.findall(f"{{{W}}}p")) for c in r.findall(f"{{{W}}}tc")] for r in rows]
            name = f"/document/body/tbl[{index}]"
            if lengths == [[1]]:
                narrative[name] = "caption"
            elif lengths == [[2]]:
                # Two authored paragraphs behind a single frame. This never
                # grants numeric, general prose or single-caption eligibility.
                narrative[name] = "callout"
            elif (
                widths == {2}
                and all(a == 1 and b >= 1 for a, b in lengths)
                and (len(rows) == 1 or any(b > 1 for _, b in lengths))
            ):
                narrative[name] = "fields"
        if len(rows) < 2 or len(widths) != 1 or not 2 <= next(iter(widths)) <= 16384:
            continue
        if any(len(cell.findall(f"{{{W}}}p")) != 1 for row in rows for cell in row.findall(f"{{{W}}}tc")):
            continue
        result.add(f"/document/body/tbl[{index}]")
    return result


def word_cell(loc: dict, simple: set[str]) -> CellAddress | None:
    frame = loc.get("table_path")
    if not frame or frame not in simple or loc.get("grid_span") != 1 or loc.get("vertical_merge") is not None:
        return None
    return CellAddress(
        frame=content_hash([loc["part"], frame]), row=loc["row_index"] + 1, column=loc["column_index"] + 1
    )


def _number_styles(package: Package) -> set[str]:
    """Conservative unscaled numbers. Dates, percentages and custom units require Excel."""
    styles = [r for r in package.rels(package.main_part).values() if r.get("Type", "").endswith("/styles")]
    if not styles:
        return {"0"}
    if len(styles) != 1 or styles[0].get("TargetMode") == "External":
        return set()
    root = package.xml(package.resolve(package.main_part, styles[0].get("Target")))
    formats = {
        n.get("numFmtId"): n.get("formatCode", "") for n in root.findall(f"{{{S}}}numFmts/{{{S}}}numFmt")
    }

    def plain(fmt):
        if fmt in formats:
            return bool(re.fullmatch(r"(?:#,##)?0(?:\.[0#]+)?|General", formats[fmt], re.I))
        return fmt in {"0", "1", "2", "3", "4", "49"}

    return {
        str(i)
        for i, n in enumerate(root.findall(f"{{{S}}}cellXfs/{{{S}}}xf"))
        if plain(n.get("numFmtId", "0"))
    }


def _hidden(node: Element) -> bool:
    return node.get("hidden", "0").lower() not in ("0", "false") or node.get(
        "collapsed", "0"
    ).lower() not in ("0", "false")


def _coordinate(address: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", address)
    if m is None:
        return None
    column = 0
    for letter in m[1]:
        column = column * 26 + ord(letter) - 64
    return int(m[2]), column


def _visible(sheet: Element, frame: str, styles: set[str]) -> dict[str, CellAddress]:
    if sheet.find(f"{{{S}}}mergeCells/{{{S}}}mergeCell") is not None:
        return {}
    defaults = sheet.find(f"{{{S}}}sheetFormatPr")
    if defaults is not None and defaults.get("zeroHeight", "0").lower() not in ("0", "false"):
        return {}
    # A difference array bounds even adversarial overlapping column ranges.
    events: dict[int, int] = {}
    for column_rule in sheet.findall(f"{{{S}}}cols/{{{S}}}col"):
        if (
            _hidden(column_rule)
            or float(column_rule.get("width", "1")) <= 0
            or column_rule.get("style", "0") not in styles
        ):
            low, high = int(column_rule.get("min", "0")), int(column_rule.get("max", "0"))
            if not 1 <= low <= high <= 16384:
                return {}
            events[low] = events.get(low, 0) + 1
            events[high + 1] = events.get(high + 1, 0) - 1
    hidden = set()
    if events:
        count = 0
        for index in range(1, 16385):
            count += events.get(index, 0)
            if count:
                hidden.add(index)
    result = {}
    first = None
    for row in sheet.findall(f"{{{S}}}sheetData/{{{S}}}row"):
        omit = _hidden(row) or float(row.get("ht", "1")) <= 0 or row.get("s", "0") not in styles
        for c in row.findall(f"{{{S}}}c"):
            address = c.get("r", "")
            position = _coordinate(address)
            if position is None:
                return {}
            n, col = position
            if row.get("r", str(n)) != str(n):
                return {}
            if not any(c.find(f"{{{S}}}{kind}") is not None for kind in ("v", "is", "f")):
                continue
            if first is None:
                first = n
            if (
                omit
                or col in hidden
                or c.get("s", "0") not in styles
                or c.find(f"{{{S}}}f") is not None
                or c.get("t", "n") not in {"n", "s", "inlineStr", "str"}
            ):
                if n == first:
                    return {}
                continue
            result[address] = CellAddress(frame=frame, row=n, column=col)
    return result


def visible_cells(data: bytes, info: dict) -> dict[tuple[str, str], CellAddress]:
    package = Package(data, OfficeLimits())
    try:
        hashes = info["native_metadata"]["parsed_part_hashes"]
        if package.part_hashes != hashes:
            raise ValueError("reading_sheet_changed")
        parts = {
            hint["native_locator"]["part"]
            for hint in info["native_locators"].values()
            if hint["native_locator"].get("sheet_state") == "visible"
        }
        styles = _number_styles(package)
        output = {}
        for part in parts:
            sheet = package.xml(part)
            for address, cell in _visible(sheet, content_hash([part]), styles).items():
                output[part, address] = cell
        return output
    finally:
        package.archive.close()
