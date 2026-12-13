"""Bounded original-source intervals between ranked hits, without new retrieval.

Retain the original four seeds. A source interval is context, not semantic proof.
The existing final token/character/atom caps remain authoritative.
"""

from citeweave.ranked_boundary import priority

REVISION = "bounded_ranked_source_corridor_v1"
RANK_WINDOW = 12
MAX_ATOMS = 24
MAX_PARENTS = 3
EXTRA_CHARACTERS = 3200


def interval(anchor, endpoints):
    parent, row = anchor["parent"], anchor["row"]
    if parent.confidence != "FALLBACK_PAGE" or parent.kind not in {"page", "partition"}:
        return []
    members = list(parent.content_ids)
    positions = {eid: n for n, eid in enumerate(members)}
    if len(positions) != len(members):
        return []
    source = []
    for child in endpoints:
        other = child["row"]
        if (
            str(other.parent_node_id) != str(parent.id)
            or other.version_id != row.version_id
            or other.artifact_id != row.artifact_id
            or not child["span_ids"]
            or any(e not in positions for e in child["span_ids"])
        ):
            return []
        source.extend(child["span_ids"])
    if not source:
        return []
    low, high = min(positions[e] for e in source), max(positions[e] for e in source)
    return members[low : high + 1] if 1 < high - low + 1 <= MAX_ATOMS else []


def offers(order, children, seeds, atoms, *, base_ids=None, seed_ids=None):
    boundary = priority(order, children, atoms)
    output, seen = [], set()
    base_ids = (
        base_ids
        if base_ids is not None
        else list(dict.fromkeys(e for key in seeds for e in children[key]["span_ids"]))
    )
    seed_ids = seed_ids if seed_ids is not None else list(base_ids)
    for anchor_id in seeds:
        anchor = children[anchor_id]
        parent_id = str(anchor["parent"].id)
        if parent_id in seen:
            continue
        seen.add(parent_id)
        if len(seen) > MAX_PARENTS:
            break
        endpoints = list(
            dict.fromkeys(
                [anchor_id, *(i for i in order[:RANK_WINDOW] if str(children[i]["parent"].id) == parent_id)]
            )
        )
        if boundary and boundary["leader_child_id"] == anchor_id:
            endpoints.append(boundary["successor_child_id"])
            endpoints = list(dict.fromkeys(endpoints))
        members = interval(anchor, [children[i] for i in endpoints])
        # A bounded open boundary remains useful when distant same-page hits
        # would make the full corridor too large. No seed is removed.
        if not members and boundary and boundary["leader_child_id"] == anchor_id:
            endpoints = [anchor_id, boundary["successor_child_id"]]
            members = interval(anchor, [children[i] for i in endpoints])
        if members and not set(members) <= set(base_ids):
            output.append(
                dict(
                    reason=REVISION,
                    anchor_child_id=anchor_id,
                    parent_id=parent_id,
                    endpoint_child_ids=endpoints,
                    original_member_ids=members,
                    base_evidence_ids=base_ids,
                    seed_evidence_ids=seed_ids,
                    rank_window=RANK_WINDOW,
                    source_atom_limit=MAX_ATOMS,
                    extra_character_limit=EXTRA_CHARACTERS,
                )
            )
    return output


def physical(members, atoms, version):
    return (
        bool(members)
        and all(
            str(atoms[e].version_id) == str(version)
            and atoms[e].evidence.get("locator_kind") == "pdf_bbox"
            and atoms[e].evidence["boxes"]
            for e in members
        )
        and len({b["page_index"] for e in members for b in atoms[e].evidence["boxes"]}) == 1
    )


def verify(repository, pack, children, receipt):
    if set(receipt) != {
        "reason",
        "anchor_child_id",
        "parent_id",
        "endpoint_child_ids",
        "original_member_ids",
        "base_evidence_ids",
        "seed_evidence_ids",
        "rank_window",
        "source_atom_limit",
        "extra_character_limit",
        "added_evidence_ids",
    } or (
        receipt["reason"] != REVISION
        or receipt["rank_window"] != RANK_WINDOW
        or receipt["source_atom_limit"] != MAX_ATOMS
        or receipt["extra_character_limit"] != EXTRA_CHARACTERS
        or receipt["anchor_child_id"] not in pack.seed_child_ids
        or not 1 <= len(receipt["endpoint_child_ids"]) <= RANK_WINDOW + 2
        or receipt["anchor_child_id"] not in receipt["endpoint_child_ids"]
        or len(set(receipt["endpoint_child_ids"])) != len(receipt["endpoint_child_ids"])
    ):
        raise ValueError("source_corridor_receipt_shape")
    anchor = children[receipt["anchor_child_id"]]
    endpoints = repository.children(set(receipt["endpoint_child_ids"]))
    members = interval(anchor, [endpoints[i] for i in receipt["endpoint_child_ids"]])
    from citeweave.evidence_selection import merge_atoms

    base = []
    from citeweave.ranked_paragraph_context import original_seeds

    seeds = original_seeds(pack)
    seed_atoms = repository.atoms({e for key in seeds for e in children[key]["span_ids"]})
    for key in seeds:
        base, _ = merge_atoms(base, children[key]["span_ids"], seed_atoms)
    selected = {s.evidence_id: s for s in pack.spans}
    if (
        receipt["parent_id"] != str(anchor["parent"].id)
        or members != receipt["original_member_ids"]
        or base != receipt["seed_evidence_ids"]
        or not set(base) <= set(receipt["base_evidence_ids"])
        or not set(receipt["base_evidence_ids"] + members) <= selected.keys()
        or pack.added_chars > EXTRA_CHARACTERS
    ):
        raise ValueError("source_corridor_original_membership")
    atoms = repository.atoms(set(members))
    if not physical(members, atoms, anchor["row"].version_id):
        raise ValueError("source_corridor_physical_scope")
    prior = set(receipt["base_evidence_ids"])
    for previous in pack.decisions:
        if previous is receipt or previous == receipt:
            break
        if previous.get("reason") == REVISION:
            prior.update(previous["original_member_ids"])
    if receipt["added_evidence_ids"] != [e for e in members if e not in prior]:
        raise ValueError("source_corridor_incremental_membership")
    if any(
        selected[e].origin != "sibling" or selected[e].seed_child_id != receipt["anchor_child_id"]
        for e in receipt["added_evidence_ids"]
    ):
        raise ValueError("source_corridor_lineage")
