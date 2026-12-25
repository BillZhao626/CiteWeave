"""Recover page-level reading boundaries without changing canonical evidence."""

from __future__ import annotations

import re
from collections import defaultdict


def page_titles(blocks: list[dict]) -> set[int]:
    """Handle the simple single-column, one prominent title per page case.

    Demand a consistent template across pages. Compare normalized line heights
    at one part per thousand of the physical page to ignore coordinate noise.
    Broken pages, repeating running headers and ties disable the projection.
    """
    pages: dict[int, list[tuple[int, dict]]] = defaultdict(list)
    last = -1
    for i, row in enumerate(blocks):
        if not row["text"].strip():
            continue
        boxes = row.get("boxes")
        if row.get("locator_kind") != "pdf_bbox" or not boxes or len(boxes) != 1:
            return set()
        box = boxes[0]
        pg = box["page_index"]
        if pg < last or pg > last + 1:
            return set()
        pages[pg].append((i, box))
        last = pg
    if len(pages) < 2:
        return set()
    signals = set()
    names = set()
    positions = set()
    for lines in pages.values():
        if len(lines) < 3:
            return set()
        n, title = lines[0]
        height = round(title["bottom"] - title["top"], 3)
        text = blocks[n]["text"].strip()
        if re.search(r"[。？！!?；;]$", text) or len(text) > 96:
            return set()
        names.add(re.sub(r"[\d\s]+", "", text).casefold())
        signals.add((round(title["top"], 3), height))
        edge = title["bottom"]
        for _, box in lines[1:]:
            if box["top"] < edge or round(box["bottom"] - box["top"], 3) >= height:
                return set()
            edge = box["bottom"]
        positions.add(n)
    return positions if len(signals) == 1 and len(names) == len(pages) and "" not in names else set()
