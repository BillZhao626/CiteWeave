"""Conjunct-linked physical list groups; a derived unit is not semantic proof."""

import re

REVISION = "physical-conjunct-list-v1"
_BULLET = re.compile(r"^\s*[-•◦▪]\s+")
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
