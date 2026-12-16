"""Synthetic bounds only. No real-model or frozen confirmation scores here."""

from types import SimpleNamespace as NS

import pytest
from test_source_corridor_sentence import case

from citeweave import passage_evidence as selection
from citeweave.query_evidence import SourceCoverage
from citeweave.settings import Settings


def example(monkeypatch, *, profile="coverage-v1", tokens=121):
    children, atoms, repo, _, _ = case()
    monkeypatch.setattr(selection, "count", lambda texts, path: [{"bge": tokens} for t in texts])
    atoms["e1"].text = "When storage is read only,"
    atoms["e2"].text = "no more storage writes are allowed."
    for atom in atoms.values():
        atom.evidence["end_offset"] = len(atom.text)
    coverage = SourceCoverage(requested=[], eligible=["d"], selected=["d"], missing=[], coverage_unmet=False)
    cfg = NS(structural_passage_selection=profile, structural_context_tokenizer_path="pinned")
    query = "When can I attempt more storage writes?"

    def build():
        return selection.build(
            repo, children, ["c1"], query, coverage, profile, cfg.structural_context_tokenizer_path
        )

    return repo, children, atoms, query, cfg, build


@pytest.mark.parametrize("profile", ["coverage-v1", "relevance-v1"])
def test_actual_membership_and_identity(monkeypatch, profile):
    repo, children, atoms, q, cfg, build = example(monkeypatch, profile=profile)
    selected, pack = build()
    assert pack.seed_child_ids == ["c1"]
    assert atoms["e2"] in selected and atoms["e1"] in selected
    assert [s.label for s in pack.spans] == [f"E{i + 1}" for i in range(len(selected))]
    assert pack.serialized_tokens <= 2048 and pack.added_chars <= 3200
    selection.verify(repo, children, pack, q, cfg)


@pytest.mark.parametrize(
    "kind",
    [
        "foreign",
        "unregistered",
        "duplicate",
        "oversize",
        "missing_geometry",
        "wrong_page",
        "multi_binding",
        "off",
    ],
)
def test_candidate_does_not_relax_bounds(monkeypatch, kind):
    repo, children, atoms, _, _, build = example(
        monkeypatch,
        tokens=2049 if kind == "oversize" else 121,
        profile="off" if kind == "off" else "coverage-v1",
    )
    if kind == "foreign":
        atoms["e2"].version_id = "other"
    elif kind == "unregistered":
        children["c1"]["parent"].confidence = "OTHER"
    elif kind == "duplicate":
        children["c1"]["parent"].content_ids.append("e1")
    elif kind == "missing_geometry":
        atoms["e2"].evidence["boxes"] = []
    elif kind == "wrong_page":
        atoms["e2"].evidence["boxes"][0]["page_index"] = 1
    elif kind == "multi_binding":
        repo.snapshot.bindings *= 2
    assert build() is None
    assert Settings(_env_file=None).structural_passage_selection == "off"


@pytest.mark.parametrize(
    "kind", ["query", "prompt", "profile", "duplicate", "source", "seed", "group", "budget", "disabled"]
)
def test_rebind_rejects_forgery(monkeypatch, kind):
    repo, children, atoms, q, cfg, build = example(monkeypatch)
    _, pack = build()
    if kind == "query":
        q += " additional task"
    elif kind == "prompt":
        pack.prompt_json += " "
    elif kind == "profile":
        cfg.structural_passage_selection = "relevance-v1"
    elif kind == "duplicate":
        pack.decisions *= 2
    elif kind == "source":
        atoms["e2"].text = "Storage writes are now allowed."
    elif kind == "seed":
        pack.spans[0].seed_child_id = "c5"
    elif kind == "group":
        pack.decisions[0]["additional_units"].append(["e3"])
    elif kind == "budget":
        pack.serialized_tokens = 1
    elif kind == "disabled":
        cfg.structural_passage_selection = "off"
    with pytest.raises(ValueError, match="passage_"):
        selection.verify(repo, children, pack, q, cfg)
