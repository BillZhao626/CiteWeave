"""Recover a complete native paragraph, never the orphaned end of a clause."""

from __future__ import annotations

import re
from collections import Counter
from hashlib import sha256

# Up to six 960-codepoint canonical blocks. This is a display bound, not a
# parser setting. A longer paragraph stays unavailable as a whole.
MAX_PARTS = 6
Series = tuple[tuple[int, tuple[str, ...]], ...]


def complete_runs(blocks: list[dict], hints: dict) -> Series:
    """Only called on authenticated native blocks in their published order.

    Correlation by word paragraph number or by digest alone is insufficient:
    an author can repeat the exact same sentence several times. Require
    identical physical parent, unique parts and verified, abutting offsets.
    """
    locations = [hints[b["block_id"]]["native_locator"] for b in blocks]
    counts = Counter((loc["part"], loc["path"]) for loc in locations)
    result = []
    for first, loc in enumerate(locations):
        size = loc.get("source_unit_segment_count")
        if not (
            loc.get("segmented") is True
            and loc.get("representation_start") == 0
            and type(size) is int
            and 2 <= size <= MAX_PARTS
            and first + size <= len(blocks)
            and counts[loc["part"], loc["path"]] == size
            and re.fullmatch(r"/document/body/p\[[1-9]\d*\]", loc["path"])
            and loc.get("kind") == "paragraph"
            and loc.get("role") == "BODY"
            and loc.get("math_count") == 0
            and loc.get("quote_offset_basis") == "canonical_segment_codepoints"
            and not {"table_path", "cell", "sheet_state"}.intersection(loc)
            and not re.fullmatch(r"(?:Heading|标题)\s*\d+", loc.get("paragraph_style") or "", re.I)
        ):
            continue
        offset = 0
        pieces = []
        for n in range(first, first + size):
            block = blocks[n]
            part = block["text"]
            hint = hints[block["block_id"]]
            expect = dict(loc, representation_start=offset, representation_end=offset + len(part))
            if not (
                hint.get("source_format") == "DOCX"
                and hint.get("representation_complete") is True
                and hint.get("coverage_gap_indices") == []
                and hint.get("representation_scope") == "SOURCE_UNIT_FRAGMENT"
                and not hint.get("excluded")
                and part.strip()
                and len(part) <= 960
                and locations[n] == expect
            ):
                break
            pieces.append(part)
            offset += len(part)
        else:
            if offset == loc.get("source_unit_codepoint_length") and sha256(
                "".join(pieces).encode()
            ).hexdigest() == loc.get("representation_sha256"):
                result.append((first, tuple(pieces)))
    return tuple(result)
