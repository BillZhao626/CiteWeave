"""Authored layout/source-contract witnesses; never answer-quality labels."""

import copy
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from citeweave.evidence import Block, Scope, bind_span, resolve_span
from citeweave.fallback_paragraph import connected
from citeweave.navigation_rule_groups import conjunct_groups
from citeweave.navigation_units import (
    SOURCE_LIST_REVISION,
    bind_unit_pack,
    physical_units,
    route_units,
)


def fixture():
    texts = [
        "Credit increases by one:",
        "• After ALPHA or",
        "BETA is acknowledged.",
        "• After GAMMA is rejected.",
    ]
    parent = NS(id="parent", content_ids=[f"a{i}" for i in range(4)], confidence="VERIFIED_RULE")
    atoms = {}
    for i, text in enumerate(texts):
        top = [0.1, 0.14, 0.153, 0.166][i]
        bullet = text.startswith("• ")
        boxes = []
        for n in range(len(text)):
            left = (
                0.13 + n * 0.005
                if bullet and n < 2
                else 0.17 + (n - 2) * 0.005
                if bullet
                else 0.17 + n * 0.005
            )
            if i == 0:
                left -= 0.05
            boxes.append(dict(page_index=0, top=top, bottom=top + 0.01, left=left, right=left + 0.004))
        block = Block(
            scope=Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()),
            source_sha256="a" * 64,
            block_id=f"original-{i}",
            text=text,
            locator_kind="pdf_bbox",
            boxes=boxes,
            char_boxes=boxes,
        )
        span = bind_span(block, 0, len(text), text)
        atoms[f"a{i}"] = NS(
            text=text,
            version_id="v1",
            block=block.model_dump(mode="json"),
            evidence=span.model_dump(mode="json"),
        )
    row = NS(version_id="v1", artifact_id="artifact", parent_node_id="parent", ordinal=1)
    child = dict(parent=parent, row=row, span_ids=["a3"], binding=NS(document_id="doc"))
    left = dict(parent=parent, row=copy.deepcopy(row), span_ids=["a1"])
    right = dict(parent=parent, row=copy.deepcopy(row), span_ids=["a2"])
    right["row"].ordinal = 2
    return parent, child, atoms, left, right


def test_source_layout_axes_keep_predicate_and_both_items_only_when_complete():
    parent, child, atoms, _, _ = fixture()
    before = copy.deepcopy(atoms)
    complete = []
    for hanging, governed in [(False, False), (True, False), (False, True), (True, True)]:
        groups = physical_units(parent, child["row"], atoms, hanging_lists=hanging)
        groups = conjunct_groups(parent, groups, atoms, governed_lists=governed)
        assert [e for group in groups for e in group] == parent.content_ids
        complete.append(parent.content_ids in groups)
    assert complete == [False, False, False, True]
    assert {e: vars(a) for e, a in atoms.items()} == {e: vars(a) for e, a in before.items()}


def test_hanging_body_column_keeps_old_tolerance_and_source_coordinates():
    _, _, atoms, left, right = fixture()
    before = copy.deepcopy(atoms)
    assert not connected(left, right, atoms)
    assert connected(left, right, atoms, hanging_lists=True)
    assert {e: vars(a) for e, a in atoms.items()} == {e: vars(a) for e, a in before.items()}


def test_valid_whole_span_regions_are_not_mistaken_for_character_mapping():
    _, _, atoms, left, right = fixture()
    atom = atoms["a1"]
    block = Block.model_validate(atom.block).model_copy(update=dict(char_boxes=()))
    span = bind_span(block, 0, len(block.text), block.text)
    assert len(span.boxes) == len(block.text)
    assert resolve_span(span, block, block.scope) == atom.text
    atom.block, atom.evidence = block.model_dump(mode="json"), span.model_dump(mode="json")
    assert not connected(left, right, atoms)
    assert not connected(left, right, atoms, hanging_lists=True)


def test_partial_span_measures_its_exact_authoritative_character_slice():
    _, _, atoms, left, right = fixture()
    atom = atoms["a1"]
    original = Block.model_validate(atom.block)
    prefix = "Preamble. "
    block = original.model_copy(
        update=dict(
            text=prefix + original.text,
            char_boxes=(original.char_boxes[0],) * len(prefix) + original.char_boxes,
        )
    )
    span = bind_span(block, len(prefix), len(block.text), original.text)
    assert resolve_span(span, block, block.scope) == atom.text
    atom.block, atom.evidence = block.model_dump(mode="json"), span.model_dump(mode="json")
    assert connected(left, right, atoms, hanging_lists=True)
    atom.evidence["start_offset"] -= 1
    assert not connected(left, right, atoms, hanging_lists=True)


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "artifact",
        "parent",
        "ordinal",
        "page",
        "font",
        "gap",
        "body_column",
        "box_mapping",
        "multiline",
    ],
)
def test_hanging_continuation_keeps_identity_layout_and_mapping_guards(change):
    _, _, atoms, left, right = fixture()
    if change in {"version", "artifact", "parent"}:
        setattr(
            right["row"],
            {"version": "version_id", "artifact": "artifact_id", "parent": "parent_node_id"}[change],
            "other",
        )
    elif change == "ordinal":
        right["row"].ordinal += 1
    elif change == "page":
        for box in atoms["a2"].evidence["boxes"]:
            box["page_index"] = 1
    elif change == "font":
        for box in atoms["a2"].evidence["boxes"]:
            box["bottom"] = box["top"] + 0.04
    elif change == "gap":
        for box in atoms["a2"].evidence["boxes"]:
            box["top"] += 0.05
            box["bottom"] += 0.05
    elif change == "body_column":
        for box in atoms["a2"].evidence["boxes"]:
            box["left"] += 0.05
            box["right"] += 0.05
    elif change == "box_mapping":
        atoms["a1"].evidence["boxes"] = atoms["a1"].evidence["boxes"][:1]
    else:
        atoms["a1"].text += "\n"
    assert not connected(left, right, atoms, hanging_lists=True)


@pytest.mark.parametrize("marker", ["-", "•", "◦", "▪"])
def test_new_literal_item_remains_a_boundary(marker):
    _, _, atoms, left, right = fixture()
    atoms["a2"].text = marker + " Another independent item."
    assert not connected(left, right, atoms, hanging_lists=True)


def test_governor_does_not_jump_intervening_text_or_join_unintroduced_items():
    parent = NS(content_ids=["a", "b", "c", "d"])
    texts = ["The participant:", "• performs an action.", "Unrelated paragraph.", "• another action."]
    atoms = {e: NS(text=t, version_id="v1") for e, t in zip(parent.content_ids, texts, strict=True)}
    groups = [[e] for e in parent.content_ids]
    assert conjunct_groups(parent, groups, atoms, governed_lists=True) == [["a", "b"], ["c"], ["d"]]
    atoms["a"].text = "A separate rule."
    assert conjunct_groups(parent, groups, atoms, governed_lists=True) == groups


def test_repaired_unit_keeps_actual_anchor_and_marks_governor_as_source_sibling():
    parent, child, atoms, _, _ = fixture()
    original, _ = route_units(["real-child"], {"real-child": child}, atoms, conjunct_lists=True)
    repaired, rejected = route_units(
        ["real-child"], {"real-child": child}, atoms, conjunct_lists=True, source_lists=True
    )
    assert original[0]["evidence_ids"] == ["a3"]
    assert not rejected and len(repaired) == 1
    unit = repaired[0]
    assert unit["evidence_ids"] == parent.content_ids and unit["unit_revision"] == SOURCE_LIST_REVISION
    pack = NS(
        seed_child_ids=[unit["unit_id"]],
        spans=[
            NS(seed_child_id=unit["unit_id"], evidence_id=e, parent_id="parent", origin="seed")
            for e in parent.content_ids
        ],
        decisions=[],
    )
    bind_unit_pack(pack, repaired, {"real-child": child})
    assert pack.seed_child_ids == ["real-child"]
    assert [s.origin for s in pack.spans] == ["sibling", "sibling", "sibling", "seed"]
    assert child["span_ids"] == ["a3"]


def test_oversized_governed_list_is_rejected_whole_without_limit_increase():
    parent, child, atoms, _, _ = fixture()
    parent.content_ids = ["a0"]
    for i in range(1, 26):
        e = f"b{i}"
        parent.content_ids.append(e)
        atoms[e] = NS(
            text="• A complete action.",
            version_id="v1",
            evidence=dict(
                boxes=[dict(page_index=0, top=0.2 + i * 0.02, bottom=0.21 + i * 0.02, left=0.13, right=0.5)]
            ),
        )
    child["span_ids"] = ["b1"]
    units, rejected = route_units(
        ["real-child"], {"real-child": child}, atoms, conjunct_lists=True, source_lists=True
    )
    assert units == [] and rejected[0]["reason"] == "physical_unit_size_bound"
    assert rejected[0]["evidence_ids"] == parent.content_ids


def test_source_list_profile_requires_explicit_units_and_defaults_off():
    from citeweave.settings import Settings

    _, child, atoms, _, _ = fixture()
    assert Settings(_env_file=None).structural_navigation_source_lists is False
    for conjunct, source in [(False, True), (True, "true")]:
        with pytest.raises(ValueError, match="source_lists_require_conjunct_units"):
            route_units(["c"], {"c": child}, atoms, conjunct_lists=conjunct, source_lists=source)


def test_enabled_pipeline_preserves_revision_identity_through_final_pack(monkeypatch):
    from test_navigation_version_blend import fixture_retriever

    from citeweave.navigation_contract import NavigationUnitCandidate

    first, _, retriever, resolver, config, _ = fixture_retriever(monkeypatch)
    retriever.conjunct_lists = retriever.source_lists = True
    chunks, candidates = retriever.retrieve("receiver message conditions", [str(first.version)])
    assert chunks
    units = [c for c in candidates if isinstance(c, NavigationUnitCandidate)]
    assert units and {u.unit_revision for u in units} == {SOURCE_LIST_REVISION}
    assert {o["unit_derivation"] for o in retriever.route_observations} == {SOURCE_LIST_REVISION}
    final = next(d for d in retriever.pack.decisions if d["reason"] == "published_node_queries_v1")
    assert final["ranking"].startswith(SOURCE_LIST_REVISION + ";")
    assert any(d["reason"] == SOURCE_LIST_REVISION for d in retriever.pack.decisions)
    from citeweave.evaluation.foundation.navigation_observation import observe_navigation

    trace = observe_navigation(retriever, resolver, configuration=config, trace_ref="source-list-fixture")
    assert trace.stages and retriever.pack.seed_child_ids
