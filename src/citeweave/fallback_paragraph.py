"""Bounded physical paragraph membership, without query or Gold inspection."""

import re

REVISION = "physical-paragraph-v1"
FRAGMENT_REVISION = "physical-open-boundary-v1"
BRANCH_REVISION = "physical-labelled-branch-v1"
MAX_CHILDREN = 8
MAX_ATOMS = 24
MAX_COMPLETION_ATOMS = 8
_SENTENCE_END = re.compile(r"""[.!?。！？]['")\]}]*\s*$""")
_CODE_LABEL = re.compile(r"[ \t\xa0]{2,}([a-zA-Z_][a-zA-Z_0-9]{0,31}):")
_CODE_LINE = re.compile(r"([ \t\xa0]{3,})[a-zA-Z][a-zA-Z0-9_.]{0,15}[ \t]{2,}([a-zA-Z0-9_., \t+-]+)")


def connected(left, right, atoms, *, hanging_lists=False):
    if type(hanging_lists) is not bool:
        raise ValueError("explicit_hanging_list_geometry")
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
    list_boundary = (
        r"^\s*(?:\d+(?:\.\d+)*[.)]|[-•◦▪])\s+" if hanging_lists else r"^\s*(?:\d+(?:\.\d+)*[.)]|[-•])\s+"
    )
    if re.match(list_boundary, first.text):
        return False
    pages = {box["page_index"] for eid in (*ids, *incoming) for box in atoms[eid].evidence["boxes"]}
    if len(pages) != 1 or any(atoms[eid].version_id != last.version_id for eid in incoming):
        return False
    return _line_geometry(last, first, hanging_lists)


def _line_geometry(last, first, hanging_lists=False):
    prior, following = last.evidence["boxes"], first.evidence["boxes"]
    if not prior or not following:
        return False
    height = max(b["bottom"] for b in prior) - min(b["top"] for b in prior)
    next_height = max(b["bottom"] for b in following) - min(b["top"] for b in following)
    gap = min(b["top"] for b in following) - max(b["bottom"] for b in prior)
    # Normal line leading only; a blank line or font-size transition terminates.
    return (
        height > 0
        and 0.75 <= next_height / height <= 1.33
        and -1e-6 <= gap <= 0.9 * height
        and abs(_line_left(last, hanging_lists) - min(b["left"] for b in following)) <= 2 * height
    )


def _line_left(atom, hanging_lists):
    """Measure a literal bullet's body column without changing its source boxes."""
    boxes = atom.evidence["boxes"]
    original = min(b["left"] for b in boxes)
    if not hanging_lists:
        return original
    marker = re.match(r"^\s*[-•◦▪]\s+", atom.text)
    if (
        marker is None
        or len(boxes) != len(atom.text)
        or marker.end() == len(atom.text)
        or "\n" in atom.text
        or "\r" in atom.text
    ):
        return original
    # Cardinality alone does not make region boxes a character map. Whole PDF
    # spans may legally carry any number of region boxes without char_boxes.
    block = getattr(atom, "block", {})
    start, end = atom.evidence.get("start_offset"), atom.evidence.get("end_offset")
    if (
        not isinstance(block, dict)
        or block.get("locator_kind") != "pdf_bbox"
        or atom.evidence.get("locator_kind") != "pdf_bbox"
        or not block.get("char_boxes")
        or len(block["char_boxes"]) != len(block.get("text", ""))
        or type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= len(block["text"])
        or block["text"][start:end] != atom.text
        or list(block["char_boxes"][start:end]) != list(boxes)
    ):
        return original
    return min(b["left"] for b in boxes[marker.end() :])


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


def open_boundary_completion(child, neighbors, atoms):
    """Close a visibly unfinished trailing sentence with original nearby atoms.

    A one-line seed that starts mid-sentence may also recover its original
    contiguous preceding lines. Completeness here is a layout decision.
    """
    parent, row = child["parent"], child["row"]
    if parent.confidence != "FALLBACK_PAGE" or not child["span_ids"]:
        return []
    seed = child["span_ids"]
    if _SENTENCE_END.search(atoms[seed[-1]].text):
        return []
    ordered = {
        c["row"].ordinal: c
        for c in (child, *neighbors.values())
        if c["row"].version_id == row.version_id
        and c["row"].artifact_id == row.artifact_id
        and c["row"].parent_node_id == row.parent_node_id
    }
    right = ordered.get(row.ordinal + 1)
    if right is None or not connected(child, right, atoms):
        return []
    if not atoms[right["span_ids"][0]].text.lstrip()[:1].islower():
        return []
    members = list(parent.content_ids)
    if seed[0] not in members or seed[-1] not in members:
        return []
    low, high = members.index(seed[0]), members.index(seed[-1])
    if members[low : high + 1] != list(seed):
        return []
    available = {eid for c in ordered.values() for eid in c["span_ids"]}

    def adjacent(a, b):
        if a not in available or b not in available:
            return False
        left, right = atoms[a], atoms[b]
        return (
            left.version_id == right.version_id == row.version_id
            and len({box["page_index"] for atom in (left, right) for box in atom.evidence["boxes"]}) == 1
            and _line_geometry(left, right)
        )

    tail = high
    for i in range(high + 1, min(len(members), high + MAX_COMPLETION_ATOMS + 1)):
        if not adjacent(members[i - 1], members[i]):
            break
        content = atoms[members[i]].text.lstrip()
        if not content[:1].islower():
            break
        if _SENTENCE_END.search(content):
            tail = i
            break
    if tail == high:
        return []
    head = low
    if low == high and atoms[members[low]].text.lstrip()[:1].islower():
        for i in range(low - 1, max(-1, low - (MAX_COMPLETION_ATOMS - (tail - high)) - 1), -1):
            if not adjacent(members[i], members[i + 1]):
                break
            prev = atoms[members[i]].text.lstrip()
            if _SENTENCE_END.search(prev):
                break
            head = i
            if prev[:1].isupper():
                break
        if head == low or not atoms[members[head]].text.lstrip()[:1].isupper():
            return []
    if tail - head + 1 > MAX_ATOMS:
        return []
    return members[head : tail + 1]


def labelled_branch_completion(child, neighbors, atoms, displayed):
    """Recover the first omitted line of an indented, physically continuous labelled example."""
    row, parent = child["row"], child["parent"]
    if parent.confidence != "FALLBACK_PAGE":
        return None
    available = {
        eid
        for c in (child, *neighbors.values())
        if c["row"].version_id == row.version_id
        and c["row"].artifact_id == row.artifact_id
        and c["row"].parent_node_id == row.parent_node_id
        for eid in c["span_ids"]
    }
    members = parent.content_ids
    offered = set()
    for identity in child["span_ids"]:
        if identity not in displayed or not (label := _CODE_LABEL.fullmatch(atoms[identity].text)):
            continue
        left = atoms[identity]
        indentation = None
        body = []
        start = members.index(identity) + 1
        for eid in members[start : start + 7]:
            if eid not in available or eid not in atoms:
                break
            right = atoms[eid]
            parsed = _CODE_LINE.fullmatch(right.text)
            if (
                not parsed
                or right.version_id != row.version_id
                or len({b["page_index"] for atom in (left, right) for b in atom.evidence["boxes"]}) != 1
                or not _line_geometry(left, right)
                or indentation is not None
                and indentation != parsed[1]
            ):
                break
            if eid not in displayed:
                if len(body) >= 2 and parsed[2].split(",")[-1].strip() == label[1]:
                    offered.add(eid)
                break
            if parsed[2].split(",")[-1].strip() == label[1]:
                break  # The reference has already been shown.
            body.append(eid)
            left, indentation = right, parsed[1]
    return next(iter(offered)) if len(offered) == 1 else None
