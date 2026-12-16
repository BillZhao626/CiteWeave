"""Adversarial controls for opt-in selection, independent of the development set."""

from types import SimpleNamespace as Box

import pytest

from citeweave import passage_units as pu
from citeweave import retained_passages as rp


def source(lines):
    return {str(i): Box(text=t, evidence={"boxes": [{"page_index": 0}]}) for i, t in enumerate(lines)}


def test_insertion_never_moves_an_old_anchor():
    assert rp.join(["a", "b", "e"], ["b", "c", "d", "e"]) == list("abcde")
    assert rp.join(["a", "b", "e"], ["e", "b"]) is None
    assert rp.join(["a", "b", "e"], ["a", "e"]) is None


@pytest.mark.parametrize(
    "tokens,limit", [(2010, 2048), (2048, 2048), (2049, 2304), (2304, 2304), (2305, 2560), (4100, 4096)]
)
def test_grant_is_conditional_and_bounded(tokens, limit):
    assert rp.proxy_limit("legacy-v1", tokens, True) == 2048
    assert rp.proxy_limit("adaptive-v3", tokens, False) == 2048
    assert rp.proxy_limit("adaptive-v3", tokens, True) == limit
    assert rp.proxy_limit("fixed-4096", tokens, False) == 4096


def test_claimed_expansion_requires_matching_mode_measurement_and_cap(monkeypatch):
    cfg = Box(
        structural_passage_selection=pu.PROFILE,
        structural_passage_budget="adaptive-v3",
        structural_context_tokenizer="local-bge-v1",
        structural_context_tokenizer_path="test-only",
    )
    marker = dict(reason=rp.REVISION, profile=pu.PROFILE, budget="adaptive-v3", limit=2304)
    pack = Box(decisions=[marker], prompt_json="test", serialized_tokens=2157)
    monkeypatch.setattr(rp, "count", lambda xs, path: [{"bge": 2157}])
    assert rp.validation_limit(pack, cfg) == 2304
    for bad in ([marker, marker], [{**marker, "limit": 4096}], [{**marker, "profile": "off"}]):
        with pytest.raises(ValueError):
            rp.validation_limit(Box(**{**vars(pack), "decisions": bad}), cfg)
    pack.serialized_tokens = 1
    with pytest.raises(ValueError):
        rp.validation_limit(pack, cfg)
    cfg.structural_passage_selection = "off"
    cfg.structural_passage_budget = "legacy-v1"
    with pytest.raises(ValueError):
        rp.validation_limit(pack, cfg)
    pack.decisions = []
    assert rp.validation_limit(pack, cfg) == 2048


def test_open_boundary_or_missing_atom_is_not_promoted():
    atoms = source(["If the value is", "less than zero,", "do not continue."])
    region = dict(ids=list(atoms), selected=set(atoms))
    assert list(rp.sentences(region, atoms)) == [list(atoms)]
    for e in ("1", "2"):
        assert not list(rp.sentences({**region, "selected": set(atoms) - {e}}, atoms))


def test_table_pair_needs_exact_two_operands_and_a_visible_row():
    atoms = source(["| A | append |", "+---+----+", "| D | delete |"])

    def rows(q, prev):
        return list(pu.symbol_pairs(list(atoms), set(atoms), atoms, prev, q))

    assert rows("A versus D", {"0"}) == [list(atoms)]
    assert not rows("A versus DD", {"0"})
    assert not rows("A versus D", set())
    atoms["1"].text = "a different section"
    assert not rows("A versus D", {"0"})


def test_closed_code_output_requires_an_identifier_link_and_full_output():
    atoms = source(
        [
            "class ReportEvent:",
            "def main():",
            "    raise ReportEvent()",
            "main()",
            "Output:",
            ".. code-block:: text",
            "    report",
        ]
    )
    ids = list(atoms)[1:]
    assert pu.code_example(ids, atoms, {"0"}) == ids
    region = dict(ids=ids, selected=set(ids))
    assert not list(pu.units(region, atoms, {"0"}, "What does the constructor take?"))
    assert list(pu.units(region, atoms, {"0"}, "Which jobs print report?")) == [
        ("linked_code_and_output", ids)
    ]
    assert not pu.code_example(ids, atoms, set())
    assert not pu.code_example(ids[:-1], atoms, {"0"})
    atoms["6"].text = "Next chapter"
    assert not pu.code_example(ids, atoms, {"0"})


def test_new_page_example_needs_a_contiguous_lead_and_shared_option_namespace():
    atoms = source(
        ["Set engine.mode as follows:", ".. code-block:: console", "  -o engine.mode=write", "Next example"]
    )
    for e in list(atoms)[1:]:
        atoms[e].evidence["boxes"][0]["page_index"] = 1
    region = dict(ids=list(atoms)[1:], selected=set(atoms) - {"0"}, prior_ends={"0"})
    assert list(pu.units(region, atoms, {"0"}, "mode")) == [("command_after_lead", ["1", "2"])]
    atoms["0"].text = "Set a different option:"
    assert not list(pu.units(region, atoms, {"0"}, "mode"))
    atoms["0"].text = "Set engine.mode as follows:"
    atoms["1"].evidence["boxes"][0]["page_index"] = 3
    assert not list(pu.units(region, atoms, {"0"}, "mode"))
