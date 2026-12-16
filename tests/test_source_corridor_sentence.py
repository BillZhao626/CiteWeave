"""Original synthetic source: bounded closure, retained capacity and commit proof."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest
from test_evidence_selection import Counter
from test_source_corridors import sample

from citeweave.evidence_selection import select_evidence
from citeweave.query_evidence import StructuralCandidate
from citeweave.settings import Settings, settings
from citeweave.source_corridor_sentence import REVISION, offer, verify


def case():
    children, atoms, repo, pack, corridor = sample()
    for n, atom in enumerate(atoms.values()):
        atom.evidence["boxes"] = [dict(page_index=0, left=10, right=110, top=12 * n, bottom=12 * n + 10)]
    atoms["e5"].text = "Improved handling of both input kinds"
    atoms["e6"].text = "and correct preservation of the counter."
    for atom in atoms.values():
        atom.evidence["end_offset"] = len(atom.text)
    binding = NS(version_id="v", document_id="d", filename="original.pdf")
    for key, child in children.items():
        child["parent"].heading_ids = []
        child["row"].id, child["row"].ordinal = key, int(key[1:])
        child["binding"] = binding
    children["c6"] = dict(
        row=NS(id="c6", ordinal=6, parent_node_id="p", version_id="v", artifact_id="a"),
        parent=children["c5"]["parent"],
        span_ids=["e6"],
        binding=binding,
    )
    repo.neighbors = lambda seeds, radius=1: {"c6": children["c6"]}
    repo.snapshot = NS(evidence_mode="single", requested_documents=[], bindings=[binding])
    return children, atoms, repo, pack, corridor


def completed():
    children, atoms, repo, pack, corridor = case()
    receipt = offer(repo, corridor, [s.evidence_id for s in pack.spans])
    pack.spans.append(NS(evidence_id="e6", origin="sibling", seed_child_id="c1"))
    pack.decisions.append(receipt)
    return children, atoms, repo, pack, receipt


def test_original_contiguous_sentence_is_reproved_and_keeps_all_prior_evidence():
    _, _, repo, pack, receipt = completed()
    assert receipt["added_evidence_ids"] == ["e6"]
    assert receipt["original_member_ids"] == [f"e{i}" for i in range(1, 7)]
    verify(repo, pack, receipt)


@pytest.mark.parametrize("fault", ["closed", "gap", "page", "version", "artifact", "parent", "no_stop"])
def test_open_boundary_requires_original_layout_scope_and_complete_stop(fault):
    children, atoms, repo, pack, corridor = case()
    if fault == "closed":
        atoms["e5"].text += "."
    elif fault == "gap":
        atoms["e6"].evidence["boxes"][0].update(top=200, bottom=210)
    elif fault == "page":
        atoms["e6"].evidence["boxes"][0]["page_index"] = 1
    elif fault == "no_stop":
        atoms["e6"].text = "and an unfinished counter condition"
    elif fault == "version":
        atoms["e6"].version_id = "other"
    else:
        setattr(children["c6"]["row"], "artifact_id" if fault == "artifact" else "parent_node_id", "other")
    assert offer(repo, corridor, [s.evidence_id for s in pack.spans]) is None


@pytest.mark.parametrize("fault", ["membership", "endpoint", "drop_old", "lineage", "budget", "order"])
def test_commit_reproof_rejects_changed_membership_dropped_base_and_forged_lineage(fault):
    _, _, repo, pack, receipt = completed()
    if fault == "membership":
        receipt["original_member_ids"] = receipt["original_member_ids"][:-1]
    elif fault == "endpoint":
        receipt["endpoint_child_id"] = "c1"
    elif fault == "drop_old":
        pack.spans = [s for s in pack.spans if s.evidence_id != "e0"]
    elif fault == "lineage":
        pack.spans[-1].seed_child_id = "other"
    elif fault == "budget":
        pack.added_chars = 3201
    else:
        pack.decisions.reverse()
    with pytest.raises(ValueError, match="source_corridor_sentence_"):
        verify(repo, pack, receipt)


def select_case(monkeypatch, *, counter=None, mode=True):
    children, _, repo, _, _ = case()
    ranked = {k: c for k, c in children.items() if k != "c6"}
    candidates = {
        key: StructuralCandidate(
            candidate_id=key,
            child_id=key,
            document_id="d",
            version_id="v",
            artifact_id="a",
            parent_id="p",
            section_path=[],
            evidence_ids=c["span_ids"],
            retrieval=[],
            rrf_rank=n,
            rrf_score=0.1,
            pool_reason="top20",
        )
        for n, (key, c) in enumerate(ranked.items(), 1)
    }
    monkeypatch.setattr(settings(), "structural_source_corridor_completion", True)
    args = list(ranked), candidates, ranked, repo, counter or Counter()
    _, baseline = select_evidence(*deepcopy(args[:3]), *args[3:])
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", mode)
    _, candidate = select_evidence(*deepcopy(args[:3]), *args[3:])
    return repo, baseline, candidate


def test_selector_preserves_original_pack_labels_and_caps(monkeypatch):
    repo, baseline, candidate = select_case(monkeypatch)
    assert candidate.seed_child_ids == baseline.seed_child_ids
    assert [s.model_dump() for s in candidate.spans[: len(baseline.spans)]] == [
        s.model_dump() for s in baseline.spans
    ]
    assert candidate.spans[-1].evidence_id == "e6"
    assert candidate.serialized_tokens <= 2048 and candidate.serialized_chars <= 6400
    assert len(candidate.spans) <= 96
    verify(repo, candidate, next(d for d in candidate.decisions if d.get("reason") == REVISION))


def test_single_passage_adds_only_a_complete_display_suffix(monkeypatch):
    repo, base, candidate = select_case(monkeypatch, mode="single-passage")
    assert candidate.spans[:-1] == base.spans
    receipt = next(d for d in candidate.decisions if d.get("reason") == REVISION)
    verify(repo, candidate, receipt, single_passage=True)
    assert receipt["base_evidence_ids"] == [s.evidence_id for s in base.spans]
    for fault in ("order", "label", "owner"):
        bad = candidate.model_copy(deep=True)
        if fault == "order":
            bad.spans.reverse()
        elif fault == "label":
            bad.spans[0].label = "E42"
        else:
            bad.spans[0].parent_id = "wrong"
        with pytest.raises(ValueError, match="source_corridor_sentence_display_order"):
            verify(repo, bad, receipt, single_passage=True)


@pytest.mark.parametrize("bad", ["gap", "follows", "other", "reversed", "prefix_page"])
def test_single_passage_rejects_otherwise_eligible_interior_completion(bad):
    _, atoms, repo, pack, corridor = case()
    visible = [s.evidence_id for s in pack.spans]
    if bad == "gap":
        visible.remove("e3")
    elif bad == "follows":
        visible.append("other")
    elif bad == "other":
        visible[0] = "other"
    elif bad == "reversed":
        visible.reverse()
    else:
        atoms["e0"].evidence["boxes"][0]["page_index"] = 1
    assert offer(repo, corridor, visible) is not None
    assert offer(repo, corridor, visible, single_passage=True) is None


def test_insufficient_final_capacity_retains_exact_original_pack(monkeypatch):
    class Full(Counter):
        def count(self, texts):
            return [{"bge": 2049 if "preservation of the counter" in t else len(t) // 4 + 1} for t in texts]

    _, baseline, candidate = select_case(monkeypatch, counter=Full())
    assert candidate.model_dump() == baseline.model_dump()


@pytest.mark.parametrize(
    "raw,mode",
    [
        ("true", True),
        ("false", False),
        ("single-passage", "single-passage"),
        ("seed-sentences", "seed-sentences"),
    ],
)
def test_legacy_and_narrow_profiles_load_from_environment(monkeypatch, raw, mode):
    monkeypatch.setenv("CW_STRUCTURAL_SOURCE_CORRIDOR_SENTENCE_COMPLETION", raw)
    assert Settings(_env_file=None).structural_source_corridor_sentence_completion == mode


def test_default_stays_off_and_completion_cannot_be_enabled_alone(monkeypatch):
    assert Settings(_env_file=None).structural_source_corridor_sentence_completion is False
    monkeypatch.setattr(settings(), "structural_source_corridor_sentence_completion", True)
    monkeypatch.setattr(settings(), "structural_source_corridor_completion", False)
    with pytest.raises(ValueError, match="source_corridor_sentence_requires_corridor"):
        select_evidence([], {}, {}, NS(), Counter())
