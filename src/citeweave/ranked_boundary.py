"""Prioritize the indexed successor of a top-ranked, physically open passage.

Reuse existing immutable child membership and PDF-line geometry. No query words,
Gold labels, source-specific identifiers, new retrieval call or evidence text.
"""

import re

from citeweave.fallback_paragraph import connected

REVISION = "ranked_open_boundary_seed_priority_v1"
_END = re.compile(r"[.!?。！？]['\")\]}`]*\s*$")


def priority(order, children, atoms):
    if not order:
        return None
    leader = children[order[0]]
    if leader["parent"].confidence != "FALLBACK_PAGE" or not leader["span_ids"]:
        return None
    if _END.search(atoms[leader["span_ids"][-1]].text):
        return None
    successors = [
        key
        for key in order[1:]
        if children[key]["span_ids"]
        and atoms[children[key]["span_ids"][0]].text.lstrip()[:1].islower()
        and connected(leader, children[key], atoms)
    ]
    if len(successors) != 1:
        return None
    successor = successors[0]
    return dict(
        reason=REVISION,
        leader_child_id=order[0],
        successor_child_id=successor,
        original_successor_rank=order.index(successor) + 1,
        ranking_changed=False,
        source_text_changed=False,
    )


def verify(repository, pack, children, receipt):
    if set(receipt) != {
        "reason",
        "leader_child_id",
        "successor_child_id",
        "original_successor_rank",
        "ranking_changed",
        "source_text_changed",
    }:
        raise ValueError("ranked_boundary_receipt_shape")
    leader, successor = receipt["leader_child_id"], receipt["successor_child_id"]
    if (
        receipt["reason"] != REVISION
        or receipt["ranking_changed"] is not False
        or receipt["source_text_changed"] is not False
        or type(receipt["original_successor_rank"]) is not int
        or not 2 <= receipt["original_successor_rank"] <= 60
        or pack.seed_child_ids[:2] != [leader, successor]
        or leader not in children
        or successor not in children
    ):
        raise ValueError("ranked_boundary_receipt_identity")
    selected = {key: children[key] for key in (leader, successor)}
    atoms = repository.atoms({eid for c in selected.values() for eid in c["span_ids"]})
    if priority([leader, successor], selected, atoms) is None:
        raise ValueError("ranked_boundary_original_membership")
