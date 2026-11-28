"""Conjunct-linked physical list groups; a derived unit is not semantic proof."""

import re

REVISION = "physical-conjunct-list-v1"
_BULLET = re.compile(r"^\s*([-•◦▪])\s+")
_CONNECTOR = re.compile(r"\b(?:and|or)\s*[,;]?\s*$", re.IGNORECASE)


def conjunct_groups(parent, groups, atoms, *, governed_lists=False):
    """Preserve complete ordered parent membership; never clip or invent spans.

    Join a literal bullet ending in and/or to the next literal bullet. Include
    its directly adjacent colon introducer. Independent obligations stay separate.
    Optional governed lists retain an adjacent colon introducer with every
    contiguous literal bullet, even if the items have no trailing connector.
    Existing downstream whole-unit size/token checks still reject oversized groups.
    No question, Gold, case identity, normative keyword or model output is used.
    """
    if type(governed_lists) is not bool:
        raise ValueError("explicit_governed_list_profile")
    flattened = [eid for group in groups for eid in group]
    if flattened != list(parent.content_ids) or len(set(flattened)) != len(flattened):
        raise ValueError("rule_group_complete_parent_membership")
    if any(eid not in atoms for eid in flattened):
        raise ValueError("rule_group_missing_original_atom")
    if flattened and len({str(atoms[eid].version_id) for eid in flattened}) != 1:
        raise ValueError("rule_group_cross_version")

    def text(group):
        return "\n".join(atoms[eid].text for eid in group)

    output = []
    index = 0
    while index < len(groups):
        group = list(groups[index])
        index += 1
        if (
            governed_lists
            and _BULLET.match(text(group))
            and output
            and text(output[-1]).rstrip().endswith(":")
        ):
            group = output.pop() + group
            while index < len(groups) and _BULLET.match(text(groups[index])):
                group += groups[index]
                index += 1
            output.append(group)
            continue
        if not _BULLET.match(text(group)) or not _CONNECTOR.search(text(group)):
            output.append(group)
            continue
        if output and text(output[-1]).rstrip().endswith(":"):
            group = output.pop() + group
        while _CONNECTOR.search(text(group)) and index < len(groups) and _BULLET.match(text(groups[index])):
            group += groups[index]
            index += 1
        output.append(group)
    if [eid for group in output for eid in group] != flattened:
        raise ValueError("rule_group_original_order_changed")
    return output


def _same_page_list_geometry(intro, items, end, following):
    rows = [atom.evidence["boxes"] for atom in (intro, *items, end, following)]
    if any(not boxes for boxes in rows):
        return False
    if len({box["page_index"] for boxes in rows for box in boxes}) != 1:
        return False
    lefts = [min(box["left"] for box in boxes) for boxes in rows]
    height = max(box["bottom"] for box in rows[-2]) - min(box["top"] for box in rows[-2])
    gap = min(box["top"] for box in rows[-1]) - max(box["bottom"] for box in rows[-2])
    return (
        height > 0
        and gap > 0.9 * height
        and abs(lefts[0] - lefts[-1]) <= 2 * height
        and max(lefts[1:-2]) - min(lefts[1:-2]) <= height
    )


def closed_unpunctuated_lists(groups, atoms, *, external_only=False):
    """Keep colon-governed bullets with an observable transition to body prose."""
    result, closed = [], set()
    i = 0
    while i < len(groups):
        intro = groups[i]
        end = i + 1
        bullets = []
        if atoms[intro[-1]].text.rstrip().endswith(":"):
            while end < len(groups) and (marker := _BULLET.match(atoms[groups[end][0]].text)):
                bullets.append(marker[1])
                end += 1
        if len(bullets) < 2 or len(set(bullets)) != 1 or end == len(groups):
            result.append(intro)
            i += 1
            continue
        last = atoms[groups[end - 1][-1]]
        following = atoms[groups[end][0]]
        if (
            last.text.rstrip()[-1:].isalnum()
            and not _CONNECTOR.search(last.text)
            and following.text.lstrip()[:1].isupper()
            and _same_page_list_geometry(
                atoms[intro[0]], [atoms[g[0]] for g in groups[i + 1 : end]], last, following
            )
        ):
            combined = [eid for g in groups[i:end] for eid in g]
            from citeweave.navigation_crossrefs import has_external_section_references

            if not external_only or has_external_section_references(
                "\n".join(atoms[e].text for e in combined)
            ):
                result.append(combined)
                closed.add(tuple(combined))
            else:
                result.extend(groups[i:end])
            i = end
        else:
            result.append(intro)
            i += 1
    return result, closed
