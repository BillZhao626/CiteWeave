"""Close an admitted corridor's open sentence using the existing physical proof.

This optional second pass retains the entire old Pack before spending any
remaining capacity. It changes neither ranking nor sentence/geometry rules.
"""

from citeweave.fallback_paragraph import MAX_CHILDREN, open_boundary_completion
from citeweave.source_corridors import EXTRA_CHARACTERS, MAX_ATOMS, physical
from citeweave.source_corridors import REVISION as CORRIDOR_REVISION

REVISION = "bounded_source_corridor_sentence_v1"


def offer(repository, corridor, base_ids):
    members = corridor["original_member_ids"]
    endpoints = repository.children(set(corridor["endpoint_child_ids"]))
    ending = [(key, c) for key, c in endpoints.items() if c["span_ids"][-1] == members[-1]]
    if len(ending) != 1:
        return None
    endpoint_id, endpoint = ending[0]
    neighbors = repository.neighbors([endpoint], radius=MAX_CHILDREN)
    atoms = repository.atoms(
        set(members) | {eid for c in (endpoint, *neighbors.values()) for eid in c["span_ids"]}
    )
    completed = open_boundary_completion(endpoint, neighbors, atoms)
    if not completed or members[-1] not in completed:
        return None
    tail = completed[completed.index(members[-1]) + 1 :]
    closed = members + tail
    parent = list(endpoint["parent"].content_ids)
    start = parent.index(members[0])
    if (
        not tail
        or len(closed) > MAX_ATOMS
        or closed != parent[start : start + len(closed)]
        or not physical(closed, atoms, endpoint["row"].version_id)
        or set(tail) <= set(base_ids)
    ):
        return None
    return dict(
        reason=REVISION,
        anchor_child_id=corridor["anchor_child_id"],
        parent_id=corridor["parent_id"],
        endpoint_child_id=endpoint_id,
        corridor_member_ids=members,
        original_member_ids=closed,
        base_evidence_ids=base_ids,
        added_evidence_ids=[eid for eid in tail if eid not in base_ids],
    )


def verify(repository, pack, receipt):
    if (
        set(receipt)
        != {
            "reason",
            "anchor_child_id",
            "parent_id",
            "endpoint_child_id",
            "corridor_member_ids",
            "original_member_ids",
            "base_evidence_ids",
            "added_evidence_ids",
        }
        or receipt["reason"] != REVISION
    ):
        raise ValueError("source_corridor_sentence_receipt_shape")
    prior = []
    for decision in pack.decisions:
        if decision is receipt or decision == receipt:
            break
        prior.append(decision)
    else:
        raise ValueError("source_corridor_sentence_receipt_order")
    corridors = [
        d
        for d in prior
        if d.get("reason") == CORRIDOR_REVISION
        and d["anchor_child_id"] == receipt["anchor_child_id"]
        and d["parent_id"] == receipt["parent_id"]
        and d["original_member_ids"] == receipt["corridor_member_ids"]
    ]
    if len(corridors) != 1 or offer(repository, corridors[0], receipt["base_evidence_ids"]) != receipt:
        raise ValueError("source_corridor_sentence_original_membership")
    base = receipt["base_evidence_ids"]
    required = {
        eid
        for d in prior
        if d.get("reason") in {CORRIDOR_REVISION, REVISION}
        for eid in [*d["base_evidence_ids"], *d["original_member_ids"]]
    }
    selected = {s.evidence_id: s for s in pack.spans}
    if (
        len(base) != len(set(base))
        or not required <= set(base)
        or not set(base + receipt["original_member_ids"]) <= selected.keys()
        or pack.added_chars > EXTRA_CHARACTERS
        or any(
            selected[eid].origin != "sibling" or selected[eid].seed_child_id != receipt["anchor_child_id"]
            for eid in receipt["added_evidence_ids"]
        )
    ):
        raise ValueError("source_corridor_sentence_retention_or_lineage")
