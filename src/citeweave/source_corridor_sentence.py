"""Close an admitted corridor's open sentence using the existing physical proof.

This optional second pass retains the entire old Pack before spending any
remaining capacity. It changes neither ranking nor sentence/geometry rules.
"""

from citeweave.fallback_paragraph import MAX_CHILDREN, open_boundary_completion
from citeweave.source_corridors import EXTRA_CHARACTERS, MAX_ATOMS, physical
from citeweave.source_corridors import REVISION as CORRIDOR_REVISION

REVISION = "bounded_source_corridor_sentence_v1"


def offer(repository, corridor, base_ids, *, single_passage=False):
    members = corridor["original_member_ids"]
    endpoints = repository.children(set(corridor["endpoint_child_ids"]))
    ending = [(key, c) for key, c in endpoints.items() if c["span_ids"][-1] == members[-1]]
    if len(ending) != 1:
        return None
    endpoint_id, endpoint = ending[0]
    parent = list(endpoint["parent"].content_ids)
    if single_passage:
        # The caller supplies the actual display order. A different parent, an
        # interior gap or an already covered ending cannot receive a suffix.
        if not base_ids or base_ids[-1] != members[-1] or len(base_ids) >= MAX_ATOMS:
            return None
        end = parent.index(members[-1]) + 1
        if (
            end < len(base_ids)
            or parent[end - len(base_ids) : end] != base_ids
            or base_ids[-len(members) :] != members
        ):
            return None
    neighbors = repository.neighbors([endpoint], radius=MAX_CHILDREN)
    atoms = repository.atoms(
        set(base_ids if single_passage else members)
        | {eid for c in (endpoint, *neighbors.values()) for eid in c["span_ids"]}
    )
    completed = open_boundary_completion(endpoint, neighbors, atoms)
    if not completed or members[-1] not in completed:
        return None
    tail = completed[completed.index(members[-1]) + 1 :]
    closed = members + tail
    if single_passage and (
        len(base_ids + tail) > MAX_ATOMS
        or set(base_ids).intersection(tail)
        or not physical(base_ids + tail, atoms, endpoint["row"].version_id)
    ):
        return None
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


def verify(repository, pack, receipt, *, single_passage=False):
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
    if (
        len(corridors) != 1
        or offer(repository, corridors[0], receipt["base_evidence_ids"], single_passage=single_passage)
        != receipt
    ):
        raise ValueError("source_corridor_sentence_original_membership")
    base = receipt["base_evidence_ids"]
    if single_passage and (
        [s.evidence_id for s in pack.spans] != base + receipt["added_evidence_ids"]
        or any(s.parent_id != receipt["parent_id"] or s.label != f"E{i}" for i, s in enumerate(pack.spans, 1))
    ):
        raise ValueError("source_corridor_sentence_display_order")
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


# Fingerprinted separately from ranked intervals. This path closes a selected
# seed even when no interval between two ranked hits was admitted.
SEED_REVISION = "retained_seed_sentence_v1"


def failed_seeds(decisions):
    return {d["seed_child_id"] for d in decisions if d.get("reason") == "continuation_addition_budget"}


def seed_offer(identity, child, neighbors, atoms, display):
    # Do not replace an already selected span with a larger one. Every
    # preceding and following line must have a single physical proof.
    if not set(child["span_ids"]) <= set(display):
        return None
    members = open_boundary_completion(child, neighbors, atoms)
    if not members or not physical(members, atoms, child["row"].version_id):
        return None
    added = [eid for eid in members if eid not in display]
    if not added:
        return None
    return dict(
        reason=SEED_REVISION,
        anchor_child_id=identity,
        parent_id=str(child["parent"].id),
        base_evidence_ids=display,
        original_member_ids=members,
        added_evidence_ids=added,
    )


def retains_order(display, proof):
    extra = set(proof["added_evidence_ids"])
    members = proof["original_member_ids"]
    if not members or members[0] not in display:
        return False
    start = display.index(members[0])
    return (
        display[start : start + len(members)] == members
        and [eid for eid in display if eid not in extra] == proof["base_evidence_ids"]
    )


def check_seed_pack(pack, cfg):
    receipts = [r for r in pack.decisions if r.get("reason") == SEED_REVISION]
    if cfg.structural_source_corridor_sentence_completion == "seed-sentences" and not any(
        d.get("reason") in (REVISION, CORRIDOR_REVISION) for d in pack.decisions
    ):
        rejected = failed_seeds(pack.decisions)
        added = {
            (s.seed_child_id, s.evidence_id)
            for s in pack.spans
            if s.seed_child_id in rejected and s.origin == "sibling"
        }
        if added != {
            (proof["anchor_child_id"], eid) for proof in receipts for eid in proof["added_evidence_ids"]
        }:
            raise ValueError("seed_sentence_unaccounted_additions")
    if not receipts:
        return
    if (
        cfg.structural_source_corridor_sentence_completion != "seed-sentences"
        or not cfg.structural_source_corridor_completion
        or not cfg.structural_fallback_paragraph_completion
        or cfg.structural_ranked_paragraph_completion
        or pack.degraded
        or len({s.version_id for s in pack.spans}) != 1
        or pack.added_chars > EXTRA_CHARACTERS
        or any(d.get("reason") in (REVISION, CORRIDOR_REVISION) for d in pack.decisions)
    ):
        raise ValueError("seed_sentence_profile")
    display = [s.evidence_id for s in pack.spans]
    if len(set(display)) != len(display):
        raise ValueError("seed_sentence_display")
    seen = set()
    allowed = failed_seeds(pack.decisions)
    for receipt in reversed(receipts):
        identity = receipt["anchor_child_id"]
        extra = receipt["added_evidence_ids"]
        if (
            identity in seen
            or identity not in allowed
            or identity not in pack.seed_child_ids
            or not extra
            or not retains_order(display, receipt)
            or any(
                s.origin != "sibling"
                or s.cross_page
                or s.seed_child_id != identity
                or s.parent_id != receipt["parent_id"]
                for s in pack.spans
                if s.evidence_id in extra
            )
        ):
            raise ValueError("seed_sentence_binding")
        seen.add(identity)
        display = receipt["base_evidence_ids"]
    if not {s.evidence_id for s in pack.spans if s.origin == "seed"} <= set(display):
        raise ValueError("seed_sentence_seed_loss")


def verify_seeds(repository, pack, children):
    from citeweave.evidence_selection import union_chars
    from citeweave.fallback_paragraph import FRAGMENT_REVISION, paragraph_completion
    from citeweave.settings import settings

    receipts = [r for r in pack.decisions if r.get("reason") == SEED_REVISION]
    cfg = settings()
    # A deleted refusal AND a deleted receipt must not turn a sentence
    # suffix into an unchecked sibling, even if a new pack hash is supplied.
    ordinary = (
        cfg.structural_source_corridor_sentence_completion == "seed-sentences"
        and len(repository.snapshot.bindings) == 1
        and cfg.structural_fallback_paragraph_completion
        and not cfg.structural_fallback_labelled_branch_completion
        and not cfg.structural_fallback_markdown_page_opening
        and not cfg.structural_ranked_paragraph_completion
        and not any(d.get("reason") == CORRIDOR_REVISION for d in pack.decisions)
    )
    if not ordinary:
        if receipts:
            raise ValueError("seed_sentence_scope")
        return
    siblings = {
        (s.seed_child_id, s.evidence_id)
        for s in pack.spans
        if s.origin == "sibling" and children[s.seed_child_id]["parent"].confidence == "FALLBACK_PAGE"
    }
    if not siblings and not receipts:
        return
    sentence_ids = {(r["anchor_child_id"], k) for r in receipts for k in r["added_evidence_ids"]}
    previous = siblings - sentence_ids
    paragraphs = {
        d["seed_child_id"]: d["evidence_ids"]
        for d in pack.decisions
        if d.get("reason") == "bounded_physical_paragraph_completion"
    }
    fragments = {
        (d["seed_child_id"], k)
        for d in pack.decisions
        if d.get("reason") == FRAGMENT_REVISION
        for k in d["evidence_ids"]
    }
    # Fragment identity is already re-proved by the durable fragment check.
    required = previous - fragments
    if any(k not in paragraphs.get(i, ()) for i, k in required):
        raise ValueError("seed_sentence_missing_lineage")
    anchors = [children[r["anchor_child_id"]] for r in receipts]
    prior = {i for i, _ in required}
    adjacent = repository.neighbors(anchors + [children[i] for i in prior], radius=MAX_CHILDREN)
    ids = {s.evidence_id for s in pack.spans}
    seed_ids = {eid for i in pack.seed_child_ids for eid in children[i]["span_ids"]}
    atoms = repository.atoms(ids | seed_ids | {eid for part in adjacent.values() for eid in part["span_ids"]})
    for identity in prior:
        if paragraphs[identity] != paragraph_completion(children[identity], adjacent, atoms):
            raise ValueError("seed_sentence_false_paragraph")
    if not receipts:
        return
    seed_chars = union_chars(atoms[k] for k in seed_ids)
    if pack.seed_chars != seed_chars or pack.added_chars != union_chars(atoms[k] for k in ids) - seed_chars:
        raise ValueError("seed_sentence_counts")
    for receipt, child in zip(receipts, anchors, strict=True):
        base = receipt["base_evidence_ids"]
        group = paragraph_completion(child, adjacent, atoms)
        if not group or union_chars(atoms[k] for k in set(base).union(group)) - seed_chars <= min(
            seed_chars, EXTRA_CHARACTERS
        ):
            raise ValueError("seed_sentence_not_over_budget")
        if seed_offer(receipt["anchor_child_id"], child, adjacent, atoms, base) != receipt:
            raise ValueError("seed_sentence_source")
