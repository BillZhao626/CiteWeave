"""An adjacent condition uses the same published anchor and the original bounds."""

import json
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel
from test_navigation_crossrefs import example as example

from citeweave.evidence import digest
from citeweave.evidence_selection import select_evidence
from citeweave.navigation_rule_conditions import (
    COMPANION_REVISION,
    append_condition,
    condition_offers,
    verify_condition,
)
from citeweave.navigation_units import bind_unit_pack, route_units, unit_children
from citeweave.tokenization import TOKENIZERS


@pytest.fixture
def rule(example):
    ids = [
        example.atom("An operator can adjust the recovery interval.", top=0.1, bottom=0.11),
        example.atom("When adjusting the recovery interval, the operator", top=0.14, bottom=0.15),
        example.atom("MUST record the new interval.", top=0.152, bottom=0.162),
    ]
    parent = example.node("1.2", "Timer limits", ids, parent=example.selected)
    anchor, child = example.children[str(parent.id)]
    child["span_ids"] = ids
    children = {anchor: child}
    example.repo.children = lambda ids: {i: children[i] for i in ids}
    units, _ = route_units([anchor], children, example.atoms, conjunct_lists=True, source_expressions=True)
    origin, condition = units
    derived = unit_children(units, children)
    oid = origin["unit_id"]
    derived[oid]["selection_anchor_id"] = anchor
    chunks, pack = select_evidence(
        [oid],
        {oid: NS(document_id=child["binding"].document_id, selection_reason=None, seed_rank=None)},
        {oid: derived[oid]},
        example.repo,
        FakeModel(),
        seed_atoms={i: example.atoms[i] for i in origin["evidence_ids"]},
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=8,
        capacity_profile="whole-rules-v1",
    )
    bind_unit_pack(pack, units, children)
    return NS(
        pack=pack, chunks=chunks, units=units, children=children, parent=parent, ids=ids, condition=condition
    )


def tokenizer(value):
    return NS(
        call=lambda path, body: dict(
            contract=body["contract"],
            tokenizers=TOKENIZERS,
            hashes=[digest(t) for t in body["texts"]],
            counts=[value for _ in body["texts"]],
        )
    )


def test_adjacent_condition_retains_prefix_and_validates_original_suffix(rule, example):
    before = rule.pack
    after, chunks = append_condition(
        before, rule.chunks, rule.units, rule.children, example.atoms, tokenizer(100)
    )
    assert after.spans[: len(before.spans)] == before.spans
    assert after.seed_child_ids == before.seed_child_ids
    assert [str(c.id) for c in chunks] == rule.ids
    assert json.loads(after.prompt_json)["evidence"][:1] == json.loads(before.prompt_json)["evidence"]
    verify_condition(example.repo, after, after.decisions[-1])
    after.decisions[-1]["base_prompt_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="navigation_condition_base_prompt_identity"):
        verify_condition(example.repo, after, after.decisions[-1])


@pytest.mark.parametrize("fault", ["other_page", "other_anchor", "intervening", "no_term", "no_requirement"])
def test_conditions_require_same_anchor_physical_adjacency_and_explicit_relation(rule, fault):
    if fault == "other_page":
        rule.condition["physical_pages_by_evidence"][rule.ids[-1]] = [1]
    elif fault == "other_anchor":
        rule.condition["anchor_child_id"] = "other"
    elif fault == "intervening":
        rule.parent.content_ids = [rule.ids[0], "intervening", *rule.ids[1:]]
    elif fault == "no_term":
        rule.condition["text"] = "When the camera rotates, the operator MUST take a picture."
    else:
        rule.condition["text"] = rule.condition["text"].replace("MUST", "might")
    assert not condition_offers(rule.pack, rule.units, rule.children)


def test_token_budget_refusal_keeps_identical_pack(rule, example):
    after, chunks = append_condition(
        rule.pack, rule.chunks, rule.units, rule.children, example.atoms, tokenizer(1040)
    )
    assert after is rule.pack and chunks is rule.chunks


def test_companion_preserves_selected_anchor_and_requires_a_real_neighbor(rule, example):
    anchor, child = next(iter(rule.children.items()))
    target = str(uuid4())
    child["span_ids"] = rule.ids[:1]
    rule.children[target] = dict(child, row=NS(**{**vars(child["row"]), "id": target}), span_ids=rule.ids[1:])
    example.atoms[rule.ids[1]].text = "Note: The recovery interval may already be set by the implementation."
    units, _ = route_units(
        [anchor, target], rule.children, example.atoms, conjunct_lists=True, source_expressions=True
    )
    assert not condition_offers(rule.pack, units, rule.children)
    after, chunks = append_condition(
        rule.pack, rule.chunks, units, rule.children, example.atoms, tokenizer(100), companion=True
    )
    receipt = after.decisions[-1]
    assert receipt["reason"] == COMPANION_REVISION and receipt["companion_anchor_child_id"] == target
    assert after.spans[: len(rule.pack.spans)] == rule.pack.spans
    assert after.seed_child_ids == rule.pack.seed_child_ids and [str(c.id) for c in chunks] == rule.ids
    assert all(span.seed_child_id == anchor and span.origin == "sibling" for span in after.spans[1:])
    verify_condition(example.repo, after, receipt)
    receipt["companion_anchor_child_id"] = anchor
    with pytest.raises(KeyError):
        verify_condition(example.repo, after, receipt)
