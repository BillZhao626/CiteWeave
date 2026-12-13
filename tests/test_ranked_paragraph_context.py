"""Original prose: physical scope, retained Pack and durable reproof risks."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from citeweave.ranked_paragraph_context import admission_anchors, members, offers, verify


def sample():
    texts = [
        "If a worker fails",
        "the other workers are stopped.",
        "No new work can then be added.",
        "An unfinished unrelated condition",
    ]
    parent = NS(id="p", content_ids=[f"e{n}" for n in range(4)], confidence="FALLBACK_PAGE", kind="partition")
    atoms = {
        f"e{n}": NS(
            text=text,
            version_id="v",
            evidence=dict(
                locator_kind="pdf_bbox",
                boxes=[dict(page_index=0, left=0.1, right=0.8, top=0.1 + n * 0.012, bottom=0.11 + n * 0.012)],
            ),
        )
        for n, text in enumerate(texts)
    }
    children = {
        f"c{n}": dict(
            row=NS(id=f"c{n}", ordinal=n, parent_node_id="p", artifact_id="a", version_id="v"),
            parent=parent,
            span_ids=[f"e{n}"],
        )
        for n in range(4)
    }
    old_parent = NS(id="old-p", content_ids=["base"], confidence="FALLBACK_PAGE", kind="partition")
    atoms["base"] = deepcopy(atoms["e0"])
    atoms["base"].text = "Existing published evidence."
    children["old"] = dict(
        row=NS(id="old", ordinal=0, parent_node_id="old-p", artifact_id="a", version_id="v"),
        parent=old_parent,
        span_ids=["base"],
    )
    repo = NS(
        children=lambda ids: {k: children[k] for k in ids},
        atoms=lambda ids: {k: atoms[k] for k in ids},
        neighbors=lambda seeds, radius: {
            k: c for k, c in children.items() if c["parent"] is seeds[0]["parent"]
        },
    )
    receipt = offers(repo, ["old", "c2"], children, ["base"], ["old"])[0]
    pack = NS(
        seed_child_ids=["old", "c2"],
        added_chars=150,
        decisions=[receipt],
        spans=[
            NS(evidence_id="base", origin="seed", seed_child_id="old"),
            *[NS(evidence_id=f"e{n}", origin="sibling", seed_child_id="c2") for n in range(3)],
        ],
    )
    return repo, children, atoms, receipt, pack


def test_new_ranked_region_recovers_condition_without_open_tail_or_seed_replacement():
    repo, children, _, receipt, pack = sample()
    assert members(repo, children["c2"]) == ["e0", "e1", "e2"]
    assert receipt["base_seed_child_ids"] == ["old"]
    assert receipt["base_evidence_ids"] == ["base"]
    verify(repo, pack, receipt)


@pytest.mark.parametrize("fault", ["page", "artifact", "version", "gap", "no_stop"])
def test_no_unrelated_or_unfinished_source_completion(fault):
    repo, children, atoms, _, _ = sample()
    if fault == "page":
        atoms["e1"].evidence["boxes"][0]["page_index"] = 1
    elif fault == "gap":
        atoms["e1"].evidence["boxes"][0].update(top=0.5, bottom=0.51)
    elif fault == "no_stop":
        atoms["e2"].text = "an unclosed tail"
    else:
        setattr(children["c1"]["row"], fault + "_id", "other")
    result = members(repo, children["c2"])
    assert not {"e0", "e1", "e2"} <= set(result)


@pytest.mark.parametrize("fault", ["drop_base", "membership", "seed", "lineage", "budget", "rank"])
def test_commit_rejects_forged_source_rank_scope_and_lost_base(fault):
    repo, _, _, receipt, pack = sample()
    if fault == "drop_base":
        pack.spans = pack.spans[1:]
    elif fault == "membership":
        receipt["original_member_ids"] = ["e2"]
    elif fault == "seed":
        pack.seed_child_ids = ["c2"]
    elif fault == "lineage":
        pack.spans[-1].seed_child_id = "old"
    elif fault == "budget":
        pack.added_chars = 3201
    else:
        receipt["ranked_child_ids"] = ["old"]
    with pytest.raises(ValueError, match="ranked_paragraph_"):
        verify(repo, pack, receipt)


def test_four_original_seeds_and_three_derived_anchors_keep_original_cap():
    seeds = ["s1", "s2", "s3", "s4"]
    derived = ["a1", "a2", "a3"]
    pack = NS(
        seed_child_ids=seeds + derived,
        decisions=[
            dict(reason="ranked_closed_paragraph_context_v1", base_seed_child_ids=seeds, anchor_child_id=key)
            for key in derived
        ],
    )
    assert admission_anchors(pack) == (seeds, derived)
    pack.seed_child_ids = seeds + derived[:-1]
    with pytest.raises(ValueError, match="derived_anchors"):
        admission_anchors(pack)


def test_extra_original_seed_cannot_be_disguised_as_ranked_context():
    seeds = ["s1", "s2", "s3", "s4", "s5"]
    pack = NS(
        seed_child_ids=seeds + ["a"],
        decisions=[
            dict(reason="ranked_closed_paragraph_context_v1", base_seed_child_ids=seeds, anchor_child_id="a")
        ],
    )
    with pytest.raises(ValueError, match="original_seeds"):
        admission_anchors(pack)
