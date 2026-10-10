"""Opt-in physical next-line projection, never a semantic support decision."""


def fallback_continuation(child, neighbor, atoms):
    if child["parent"].confidence != "FALLBACK_PAGE" or neighbor is None:
        return []
    row, following = child["row"], neighbor["row"]
    ids, incoming = child["span_ids"], neighbor["span_ids"]
    if (
        not ids
        or not incoming
        or len(incoming) > 24
        or following.parent_node_id != row.parent_node_id
        or following.version_id != row.version_id
        or following.artifact_id != row.artifact_id
        or following.ordinal != row.ordinal + 1
    ):
        return []
    contents = child["parent"].content_ids
    if ids[-1] not in contents or incoming[0] not in contents:
        return []
    start = contents.index(ids[-1]) + 1
    if list(contents[start : start + len(incoming)]) != list(incoming):
        return []
    last, first = atoms[ids[-1]], atoms[incoming[0]]
    if not last.text.rstrip()[-1:].isalpha() or not first.text.lstrip()[:1].islower():
        return []
    previous_boxes = last.evidence["boxes"]
    next_boxes = first.evidence["boxes"]
    pages = {b["page_index"] for eid in (*ids, *incoming) for b in atoms[eid].evidence["boxes"]}
    if len(pages) != 1 or any(atoms[eid].version_id != last.version_id for eid in incoming):
        return []
    bottom = max(b["bottom"] for b in previous_boxes)
    height = bottom - min(b["top"] for b in previous_boxes)
    gap = min(b["top"] for b in next_boxes) - bottom
    if height <= 0 or not -1e-6 <= gap <= 2.5 * height:
        return []
    return list(incoming)
