"""Retain the old Pack, then admit bounded closed prose from existing ranks."""

import re

from citeweave.fallback_paragraph import MAX_CHILDREN, paragraph_completion
from citeweave.source_corridors import EXTRA_CHARACTERS, physical

REVISION = "ranked_closed_paragraph_context_v1"
RANK_WINDOW = 12
MAX_ADMISSIONS = 3
MAX_ATOMS = 8
_END = re.compile(r"""[.!?。！？]['")\]}]*\s*$""")


def members(repository, child):
    """Reuse physical paragraph proof; discard visibly open outer fragments.

    Conservative English-prose entry is deliberate. It does not infer a heading,
    statement's applicability, or semantic relevance from its punctuation.
    """
    parent = child["parent"]
    if parent.confidence != "FALLBACK_PAGE" or parent.kind not in {"page", "partition"}:
        return []
    near = repository.neighbors([child], radius=MAX_CHILDREN)
    atoms = repository.atoms({eid for c in (child, *near.values()) for eid in c["span_ids"]})
    group = paragraph_completion(child, near, atoms)
    if not group or not set(child["span_ids"]) <= set(group):
        return []
    first = next((n for n, eid in enumerate(group) if re.match(r"\s*[A-Z]", atoms[eid].text)), None)
    stops = [n for n, eid in enumerate(group) if _END.search(atoms[eid].text)]
    if first is None or not stops:
        return []
    closed = group[first : stops[-1] + 1]
    if not closed or len(closed) > MAX_ATOMS or not set(child["span_ids"]) <= set(closed):
        return []
    contents = list(parent.content_ids)
    start = contents.index(closed[0])
    if closed != contents[start : start + len(closed)] or not physical(
        closed, atoms, child["row"].version_id
    ):
        return []
    return closed


def offers(repository, order, children, base_ids, seed_ids):
    rank_ids = order[:RANK_WINDOW]
    represented = {str(children[key]["parent"].id) for key in seed_ids}
    choices, seen = [], set()
    for rank, key in enumerate(rank_ids):
        child = children[key]
        group = members(repository, child)
        if not group or set(group) <= set(base_ids) or tuple(group) in seen:
            continue
        seen.add(tuple(group))
        choices.append(
            (
                str(child["parent"].id) in represented,
                rank,
                dict(
                    reason=REVISION,
                    anchor_child_id=key,
                    parent_id=str(child["parent"].id),
                    ranked_child_ids=rank_ids,
                    base_seed_child_ids=list(seed_ids),
                    original_member_ids=group,
                    base_evidence_ids=list(base_ids),
                    added_evidence_ids=[eid for eid in group if eid not in base_ids],
                ),
            )
        )
    # Recover a missing source region before spending spare capacity on a
    # redundant prefix in an already represented parent. No score is recomputed.
    return [offer for _, _, offer in sorted(choices, key=lambda c: (c[0], c[1]))]


def original_seeds(pack):
    from citeweave.retained_passages import REVISION as RETAINED

    retained = [d for d in pack.decisions if d.get("reason") == RETAINED]
    if retained:
        return retained[0]["original_seeds"]
    receipts = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not receipts:
        return pack.seed_child_ids
    return receipts[0]["base_seed_child_ids"]


def admission_anchors(pack):
    """Separate original seed admission from explicitly derived lineage anchors.

    Full immutable membership/lineage proof still runs in verify(). This only
    keeps derived context from consuming the pre-existing original-seed cap.
    """
    receipts = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not 1 <= len(receipts) <= MAX_ADMISSIONS:
        raise ValueError("ranked_paragraph_admission_count")
    seeds = receipts[0]["base_seed_child_ids"]
    if (
        not 1 <= len(seeds) <= 4
        or len(seeds) != len(set(seeds))
        or any(d["base_seed_child_ids"] != seeds for d in receipts)
    ):
        raise ValueError("ranked_paragraph_original_seeds")
    derived = list(dict.fromkeys(d["anchor_child_id"] for d in receipts if d["anchor_child_id"] not in seeds))
    if pack.seed_child_ids != seeds + derived:
        raise ValueError("ranked_paragraph_derived_anchors")
    return seeds, derived


def verify(repository, pack, receipt):
    if set(receipt) != {
        "reason",
        "anchor_child_id",
        "parent_id",
        "ranked_child_ids",
        "base_seed_child_ids",
        "original_member_ids",
        "base_evidence_ids",
        "added_evidence_ids",
    }:
        raise ValueError("ranked_paragraph_receipt_shape")
    ranks, seeds = receipt["ranked_child_ids"], receipt["base_seed_child_ids"]
    if (
        receipt["reason"] != REVISION
        or not 1 <= len(ranks) <= RANK_WINDOW
        or len(ranks) != len(set(ranks))
        or receipt["anchor_child_id"] not in ranks
        or not 1 <= len(seeds) <= 4
        or len(seeds) != len(set(seeds))
    ):
        raise ValueError("ranked_paragraph_anchor_identity")
    children = repository.children(set(ranks + seeds))
    child = children[receipt["anchor_child_id"]]
    base, group = receipt["base_evidence_ids"], receipt["original_member_ids"]
    displayed = {s.evidence_id: s for s in pack.spans}
    receipts = [d for d in pack.decisions if d.get("reason") == REVISION]
    derived = list(dict.fromkeys(d["anchor_child_id"] for d in receipts if d["anchor_child_id"] not in seeds))
    if (
        str(child["parent"].id) != receipt["parent_id"]
        or members(repository, child) != group
        or len(base) != len(set(base))
        or not set(base + group) <= displayed.keys()
        or receipt["added_evidence_ids"] != [eid for eid in group if eid not in base]
        or pack.seed_child_ids != seeds + derived
        or pack.added_chars > EXTRA_CHARACTERS
        or any(d["base_seed_child_ids"] != seeds for d in receipts)
    ):
        raise ValueError("ranked_paragraph_source_or_retention")
    prior = []
    for decision in pack.decisions:
        if decision == receipt:
            break
        if decision.get("reason") == REVISION:
            prior.extend(decision["original_member_ids"])
    else:
        raise ValueError("ranked_paragraph_receipt_order")
    if not set(prior) <= set(base) or any(
        displayed[eid].origin != "sibling" or displayed[eid].seed_child_id != receipt["anchor_child_id"]
        for eid in receipt["added_evidence_ids"]
    ):
        raise ValueError("ranked_paragraph_lineage")
