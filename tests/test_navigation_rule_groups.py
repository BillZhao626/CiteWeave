"""Synthetic physical grammar controls, never real quality labels."""

from types import SimpleNamespace

import pytest

from citeweave.navigation_rule_groups import conjunct_groups
from citeweave.navigation_units import CONJUNCT_REVISION, bind_unit_pack, route_units, unit_children


def source(texts):
    ids = [f"s{i}" for i in range(len(texts))]
    parent = SimpleNamespace(content_ids=ids)
    atoms = {
        eid: SimpleNamespace(text=text, version_id="immutable-v1")
        for eid, text in zip(ids, texts, strict=True)
    }
    return parent, [[eid] for eid in ids], atoms


@pytest.mark.parametrize("connector", ["and", "or", "AND"])
def test_introducer_and_both_conjuncts_are_one_complete_unit(connector):
    parent, groups, atoms = source(
        [
            "The event occurs only when:",
            f"• condition alpha holds, {connector}",
            "• condition beta holds.",
            "A different complete rule.",
        ]
    )
    assert conjunct_groups(parent, groups, atoms) == [["s0", "s1", "s2"], ["s3"]]


def test_independent_bullets_do_not_become_an_oversized_whole_section():
    parent, groups, atoms = source(
        ["The participant:", "• performs one complete action.", "• performs another complete action."]
    )
    assert conjunct_groups(parent, groups, atoms) == groups


def test_no_missing_conjunct_is_invented_and_no_intervening_atom_is_dropped():
    parent, groups, atoms = source(
        ["The conditions are:", "• condition alpha, and", "Unrelated text.", "• condition beta."]
    )
    assert conjunct_groups(parent, groups, atoms) == [["s0", "s1"], ["s2"], ["s3"]]


def test_large_conjunct_unit_keeps_every_atom_for_downstream_whole_group_rejection():
    texts = ["Conditions:"] + ["• another condition, and"] * 25 + ["• the final condition."]
    parent, groups, atoms = source(texts)
    merged = conjunct_groups(parent, groups, atoms)
    assert merged == [parent.content_ids] and len(merged[0]) > 24


def test_incomplete_reordered_or_cross_version_membership_is_rejected():
    parent, groups, atoms = source(["Conditions:", "• alpha, and", "• beta."])
    for bad in (groups[:-1], groups[::-1], groups + groups[:1]):
        with pytest.raises(ValueError, match="complete_parent_membership"):
            conjunct_groups(parent, bad, atoms)
    atoms["s2"].version_id = "other-version"
    with pytest.raises(ValueError, match="cross_version"):
        conjunct_groups(parent, groups, atoms)


def navigation_source(texts):
    parent, _, atoms = source(texts)
    parent.id = "parent"
    parent.confidence = "VERIFIED_RULE"
    for n, atom in enumerate(atoms.values()):
        atom.evidence = dict(
            boxes=[dict(page_index=0, top=0.1 + n * 0.05, bottom=0.11 + n * 0.05, left=0.1, right=0.8)]
        )
    row = SimpleNamespace(version_id="immutable-v1", artifact_id="artifact", parent_node_id=parent.id)
    child = dict(parent=parent, row=row, span_ids=["s1"], binding=SimpleNamespace(document_id="document"))
    return child, atoms


def test_opt_in_route_closes_conditions_with_actual_anchor_and_default_stays_rejected():
    child, atoms = navigation_source(["The event occurs when:", "• alpha holds, and", "• beta holds."])
    old, old_rejected = route_units(["actual-child"], {"actual-child": child}, atoms)
    assert old == [] and old_rejected[0]["reason"] == "physical_unit_unfinished_boundary"
    units, rejected = route_units(["actual-child"], {"actual-child": child}, atoms, conjunct_lists=True)
    assert rejected == [] and len(units) == 1
    unit = units[0]
    assert unit["evidence_ids"] == ["s0", "s1", "s2"] and unit["unit_revision"] == CONJUNCT_REVISION
    assert unit["text"] == "\n".join(atoms[i].text for i in unit["evidence_ids"])
    assert unit_children(units, {"actual-child": child})[unit["unit_id"]]["span_ids"] == unit["evidence_ids"]
    assert child["span_ids"] == ["s1"]
    pack = SimpleNamespace(
        seed_child_ids=[unit["unit_id"]],
        spans=[
            SimpleNamespace(seed_child_id=unit["unit_id"], evidence_id=i, parent_id="parent", origin="seed")
            for i in unit["evidence_ids"]
        ],
        decisions=[],
    )
    bind_unit_pack(pack, units, {"actual-child": child})
    assert pack.seed_child_ids == ["actual-child"] and pack.decisions[-1]["reason"] == CONJUNCT_REVISION
    assert [s.origin for s in pack.spans] == ["sibling", "seed", "sibling"]


def test_oversized_conjunct_unit_is_rejected_whole_without_relaxing_24_atom_bound():
    child, atoms = navigation_source(
        ["Conditions:"] + ["• another condition, and"] * 25 + ["• final condition."]
    )
    units, rejected = route_units(["actual-child"], {"actual-child": child}, atoms, conjunct_lists=True)
    assert units == [] and rejected[0]["reason"] == "physical_unit_size_bound"
    assert rejected[0]["evidence_ids"] == child["parent"].content_ids


@pytest.mark.parametrize("change", [None, "mixed_marker", "new_page", "no_paragraph_break", "dangling"])
def test_unpunctuated_governed_list_needs_physical_transition(change):
    child, atoms = navigation_source(
        ["A request has these properties:", "• a registered method", "• no payload", "Use a separate path."]
    )
    if change == "mixed_marker":
        atoms["s2"].text = "- no payload"
    elif change == "new_page":
        atoms["s3"].evidence["boxes"][0]["page_index"] = 1
    elif change == "no_paragraph_break":
        atoms["s3"].evidence["boxes"][0].update(top=0.215, bottom=0.225)
    elif change == "dangling":
        atoms["s2"].text = "• no payload or"
    kwargs = dict(conjunct_lists=True, source_expressions=True)
    before, _ = route_units(["actual-child"], {"actual-child": child}, atoms, **kwargs)
    after, _ = route_units(
        ["actual-child"], {"actual-child": child}, atoms, closed_governed_lists=True, **kwargs
    )
    assert not before
    if change:
        assert not after
    else:
        [unit] = after
        assert unit["evidence_ids"] == ["s0", "s1", "s2"]
        assert unit["text"] == "\n".join(atoms[i].text for i in unit["evidence_ids"])
        assert unit["anchor_child_id"] == "actual-child"
        assert unit["boundary_validation"] == "navigation-closed-governed-list-v1"


@pytest.mark.parametrize("reference", ["Section 2.3", "Section 2.3 of [PEER]"])
def test_external_list_scope_keeps_local_fragments_and_closes_linked_lists(reference):
    child, atoms = navigation_source(
        [
            "A request has these properties:",
            f"• a registered method (see {reference})",
            "• no payload",
            "Use a separate path.",
        ]
    )
    args = (["actual-child"], {"actual-child": child}, atoms)
    kwargs = dict(conjunct_lists=True, source_expressions=True)
    scoped, _ = route_units(*args, closed_governed_lists=True, external_lists_only=True, **kwargs)
    if reference.endswith("[PEER]"):
        [unit] = scoped
        assert unit["evidence_ids"] == ["s0", "s1", "s2"]
    else:
        base, _ = route_units(*args, **kwargs)
        assert scoped == base


def test_conjunct_profile_rejects_non_boolean_enablement():
    child, atoms = navigation_source(["Conditions:", "• alpha, and", "• beta."])
    for value in (1, "true", None):
        with pytest.raises(ValueError, match="explicit_conjunct_list_profile"):
            route_units(["actual-child"], {"actual-child": child}, atoms, conjunct_lists=value)


def test_unchanged_membership_keeps_unit_identity_and_tie_breaks_across_profiles():
    child, atoms = navigation_source(
        ["Context.", "• alpha is a complete independent rule.", "• beta is independent."]
    )
    baseline, _ = route_units(["actual-child"], {"actual-child": child}, atoms)
    candidate, _ = route_units(["actual-child"], {"actual-child": child}, atoms, conjunct_lists=True)
    assert [u["unit_id"] for u in baseline] == [u["unit_id"] for u in candidate]
    assert [u["evidence_ids"] for u in baseline] == [u["evidence_ids"] for u in candidate]


def test_default_configuration_does_not_enable_conjunct_groups():
    from citeweave.settings import Settings

    config = Settings(_env_file=None)
    assert config.structural_navigation_conjunct_lists is False


def test_retriever_conjunct_flag_requires_explicit_unit_mode(monkeypatch):
    from test_evaluation_e1a_components import observed
    from test_navigation_query import catalogue

    import citeweave.navigation_retrieval as module
    from citeweave.navigation_contract import NavigationRoute, NavigationSelection

    fixture, _, _, _, _ = observed()
    monkeypatch.setattr(module, "StructuralRepository", lambda snapshot: fixture.repository)
    selection = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="literal words"),)
    )
    for value, units in ((True, False), ("true", True)):
        with pytest.raises(ValueError, match="explicit_unit_profile"):
            module.NavigationRetriever(
                fixture.snapshot, selection=selection, unit_profile=units, conjunct_lists=value
            )
