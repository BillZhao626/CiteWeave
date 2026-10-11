"""Bounded physical paragraph membership, without query or Gold inspection."""

import re

REVISION = "physical-paragraph-v1"
MAX_CHILDREN = 8
MAX_ATOMS = 24


def connected(left, right, atoms):
    a, b = left["row"], right["row"]
    ids, incoming = left["span_ids"], right["span_ids"]
    if (
        not ids
        or not incoming
        or (
            a.version_id != b.version_id
            or a.artifact_id != b.artifact_id
            or a.parent_node_id != b.parent_node_id
            or b.ordinal != a.ordinal + 1
        )
    ):
        return False
    contents = left["parent"].content_ids
    if ids[-1] not in contents or incoming[0] not in contents:
        return False
    start = contents.index(ids[-1]) + 1
    if list(contents[start : start + len(incoming)]) != list(incoming):
        return False
    last, first = atoms[ids[-1]], atoms[incoming[0]]
    # A new numbered/list section is a boundary even without a blank line.
    if re.match(r"^\s*(?:\d+(?:\.\d+)*[.)]|[-•])\s+", first.text):
        return False
    pages = {box["page_index"] for eid in (*ids, *incoming) for box in atoms[eid].evidence["boxes"]}
    if len(pages) != 1 or any(atoms[eid].version_id != last.version_id for eid in incoming):
        return False
    prior, following = last.evidence["boxes"], first.evidence["boxes"]
    height = max(b["bottom"] for b in prior) - min(b["top"] for b in prior)
    next_height = max(b["bottom"] for b in following) - min(b["top"] for b in following)
    gap = min(b["top"] for b in following) - max(b["bottom"] for b in prior)
    # Normal line leading only; a blank line or font-size transition terminates.
    return (
        height > 0
        and 0.75 <= next_height / height <= 1.33
        and -1e-6 <= gap <= 0.9 * height
        and abs(min(b["left"] for b in prior) - min(b["left"] for b in following)) <= 2 * height
    )


def paragraph_completion(child, neighbors, atoms):
    if child["parent"].confidence != "FALLBACK_PAGE":
        return []
    row = child["row"]
    by_ordinal = {
        c["row"].ordinal: c
        for c in (child, *neighbors.values())
        if c["row"].parent_node_id == row.parent_node_id
        and c["row"].artifact_id == row.artifact_id
        and c["row"].version_id == row.version_id
    }
    group = [child]
    for direction in (-1, 1):
        for _ in range(MAX_CHILDREN):
            edge = group[0] if direction < 0 else group[-1]
            adjacent = by_ordinal.get(edge["row"].ordinal + direction)
            if adjacent is None:
                contents = child["parent"].content_ids
                at_boundary = (
                    edge["span_ids"][0] == contents[0]
                    if direction < 0
                    else edge["span_ids"][-1] == contents[-1]
                )
                if not at_boundary:
                    return []  # No proof of a boundary within bounded read.
                break
            left, right = (adjacent, edge) if direction < 0 else (edge, adjacent)
            if not connected(left, right, atoms):
                break
            group.insert(0, adjacent) if direction < 0 else group.append(adjacent)
            if len(group) > MAX_CHILDREN or sum(len(c["span_ids"]) for c in group) > MAX_ATOMS:
                return []
    return [eid for c in group for eid in c["span_ids"]]
