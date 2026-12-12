"""Immutable-source and budget risks; original synthetic text, no quality claim."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from citeweave.source_corridors import MAX_ATOMS, offers, physical, verify


def sample():
    members = [f"e{i}" for i in range(7)]
    parent = NS(id="p", kind="partition", confidence="FALLBACK_PAGE", content_ids=members)
    atoms = {
        eid: NS(
            version_id="v",
            text=f"Original sentence {n}.",
            evidence=dict(
                locator_kind="pdf_bbox",
                boxes=[dict(page_index=0)],
                block_id=f"b{n}",
                start_offset=0,
                end_offset=20,
            ),
        )
        for n, eid in enumerate(members)
    }
    children = {
        f"c{n}": dict(
            row=NS(parent_node_id="p", version_id="v", artifact_id="a"),
            parent=parent,
            span_ids=[members[n]],
        )
        for n in (1, 5)
    }
    repo = NS(
        children=lambda ids: {i: children[i] for i in ids}, atoms=lambda ids: {i: atoms[i] for i in ids}
    )
    receipt = offers(["c1", "c5"], children, ["c1"], atoms, base_ids=["e0", "e1"], seed_ids=["e1"])[0]
    receipt["added_evidence_ids"] = ["e2", "e3", "e4", "e5"]
    pack = NS(
        seed_child_ids=["c1"],
        spans=[
            NS(evidence_id=e, origin="seed" if e == "e1" else "sibling", seed_child_id="c1")
            for e in members[:6]
        ],
        added_chars=100,
        decisions=[receipt],
    )
    return children, atoms, repo, pack, receipt


def test_reproves_original_closed_sentence_interval_and_retained_old_expansion():
    children, _, repo, pack, receipt = sample()
    verify(repo, pack, children, receipt)
    # Both endpoints are closed sentences; no query-keyword/open-line shortcut.
    assert receipt["original_member_ids"] == [f"e{i}" for i in range(1, 6)]
    assert receipt["base_evidence_ids"] == ["e0", "e1"]


@pytest.mark.parametrize("fault", ["version", "artifact", "parent", "membership", "oversize"])
def test_interval_rejects_unrelated_or_unbounded_endpoints(fault):
    children, atoms, _, _, _ = sample()
    if fault == "membership":
        children["c5"]["span_ids"] = ["not-member"]
    elif fault == "oversize":
        parent = children["c1"]["parent"]
        parent.content_ids = ["e1", *[f"gap{i}" for i in range(MAX_ATOMS)], "e5"]
    else:
        attr = "parent_node_id" if fault == "parent" else fault + "_id"
        setattr(children["c5"]["row"], attr, "unrelated")
    assert offers(["c1", "c5"], children, ["c1"], atoms) == []


@pytest.mark.parametrize("fault", ["page", "version", "native"])
def test_original_membership_alone_does_not_authorize_physical_scope(fault):
    _, atoms, _, _, _ = sample()
    if fault == "page":
        atoms["e3"].evidence["boxes"][0]["page_index"] = 1
    elif fault == "native":
        atoms["e3"].evidence["locator_kind"] = "native"
    else:
        atoms["e3"].version_id = "other"
    assert not physical(["e1", "e2", "e3"], atoms, "v")


@pytest.mark.parametrize("fault", ["drop_base", "change_member", "forge_seed", "lineage", "budget"])
def test_acceptance_reproof_rejects_forged_receipt(fault):
    children, _, repo, pack, receipt = sample()
    if fault == "drop_base":
        pack.spans = [s for s in pack.spans if s.evidence_id != "e0"]
    elif fault == "change_member":
        receipt["original_member_ids"] = receipt["original_member_ids"][:-1]
    elif fault == "forge_seed":
        receipt["seed_evidence_ids"] = ["e2"]
    elif fault == "lineage":
        pack.spans[-1].seed_child_id = "other"
    else:
        pack.added_chars = 3201
    with pytest.raises(ValueError, match="source_corridor_"):
        verify(repo, pack, children, receipt)


def test_selector_keeps_original_pack_and_global_caps(monkeypatch):
    from test_evidence_selection import Counter

    from citeweave import fallback_paragraph
    from citeweave.evidence_selection import select_evidence
    from citeweave.query_evidence import StructuralCandidate
    from citeweave.settings import settings

    children, _, repo, _, _ = sample()
    binding = NS(version_id="v", document_id="d", filename="original.pdf")
    for key, child in children.items():
        child["parent"].heading_ids = []
        child["row"].id, child["row"].ordinal = key, int(key[1:])
        child["binding"] = binding
    order = list(children)
    candidates = {
        key: StructuralCandidate(
            candidate_id=key,
            child_id=key,
            document_id="d",
            version_id="v",
            artifact_id="a",
            parent_id="p",
            section_path=[],
            evidence_ids=child["span_ids"],
            retrieval=[],
            rrf_rank=n,
            rrf_score=0.1,
            pool_reason="top20",
        )
        for n, (key, child) in enumerate(children.items(), 1)
    }
    repo.snapshot = NS(evidence_mode="single", requested_documents=[], bindings=[binding])
    neighbor = {**children["c1"], "span_ids": ["e0"]}
    neighbor["row"] = NS(id="c0", ordinal=0, parent_node_id="p", version_id="v", artifact_id="a")
    repo.neighbors = lambda seeds, radius=1: {"c0": neighbor}
    monkeypatch.setattr(fallback_paragraph, "paragraph_completion", lambda *_: ["e0", "e1"])
    options = dict(fallback_paragraph_completion=True)
    _, baseline = select_evidence(order, deepcopy(candidates), children, repo, Counter(), **options)
    monkeypatch.setattr(settings(), "structural_source_corridor_completion", True)
    _, candidate = select_evidence(order, deepcopy(candidates), children, repo, Counter(), **options)
    assert baseline.seed_child_ids == candidate.seed_child_ids
    assert "e0" in {s.evidence_id for s in baseline.spans}
    assert {s.evidence_id for s in baseline.spans} <= {s.evidence_id for s in candidate.spans}
    assert {"e2", "e3", "e4"} <= {s.evidence_id for s in candidate.spans}
    receipts = [d for d in candidate.decisions if "endpoint_child_ids" in d]
    assert len(receipts) == 1
    verify(repo, candidate, children, receipts[0])
    assert candidate.serialized_tokens <= 2048 and candidate.serialized_chars <= 6400
    assert len(candidate.spans) <= 96
