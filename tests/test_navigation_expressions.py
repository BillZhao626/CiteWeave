"""Authored physical-source controls; no model or semantic quality labels."""

from types import SimpleNamespace as NS

import pytest

from citeweave.navigation_expressions import source_expression_groups


def source(texts):
    ids = [str(i) for i in range(len(texts))]
    return (
        NS(content_ids=ids, confidence="VERIFIED_RULE"),
        [[i] for i in ids],
        {i: NS(text=t, version_id="v1") for i, t in zip(ids, texts, strict=True)},
    )


def original():
    return [
        "The output is computed as:",
        "out = min(left, right) - offset",
        "where:",
        "• left is the left limit.",
        "• right is the right limit.",
        "• offset is the adjustment.",
        "Another independent rule.",
    ]


def test_complete_equation_and_all_local_definitions_preserve_every_source_atom():
    p, g, a = source(original())
    out, proof = source_expression_groups(p, g, a)
    assert out == [["0", "1"], ["2", "3", "4", "5"], ["6"]]
    assert [e for group in out for e in group] == p.content_ids
    assert proof[0]["variables"] == ["left", "offset", "right"]


def test_excluded_parent_is_not_an_incomplete_expression_group():
    from test_navigation_rule_groups import navigation_source

    from citeweave.navigation_units import route_units

    child, _ = navigation_source(original())
    child["parent"].confidence = "HEURISTIC"
    # Exclusion occurs before source access; no atom or publication authority is
    # acquired by enabling the optional expression transform.
    for enabled in (False, True):
        assert route_units(
            ["actual-child"],
            {"actual-child": child},
            {},
            conjunct_lists=True,
            source_expressions=enabled,
        ) == ([], [])


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "extra", "no_where", "no_colon", "incomplete", "unrelated_between"]
)
def test_unbound_or_ambiguous_source_blocks_do_not_gain_completeness(change):
    text = original()
    if change == "missing":
        text.pop(4)
    elif change == "duplicate":
        text[4] = "• left is another definition."
    elif change == "extra":
        text.insert(6, "• extra is not in the expression.")
    elif change == "no_where":
        text[2] = "Elsewhere:"
    elif change == "no_colon":
        text[0] = "A complete independent assertion."
    elif change == "incomplete":
        text[1] = "out = min(left, right) -"
    else:
        text.insert(4, "Unrelated paragraph.")
    p, g, a = source(text)
    out, proof = source_expression_groups(p, g, a)
    assert out == g and proof == []


@pytest.mark.parametrize("change", ["missing_atom", "cross_version", "reorder", "duplicate_group"])
def test_scope_or_membership_mismatch_is_rejected(change):
    p, g, a = source(original())
    if change == "missing_atom":
        a.pop("4")
    elif change == "cross_version":
        a["4"].version_id = "other"
    elif change == "reorder":
        g = g[::-1]
    else:
        g = g + g[:1]
    with pytest.raises(ValueError):
        source_expression_groups(p, g, a)


def test_min_identifier_is_not_assumed_to_be_a_builtin_call():
    p, g, a = source(["Computed as:", "out = min + adjustment", "where:", "• adjustment is the amount."])
    assert source_expression_groups(p, g, a) == (g, [])


def test_same_spelling_used_as_an_operand_still_needs_its_own_source_definition():
    p, g, a = source(
        [
            "Computed as:",
            "out = min(left, right) + min",
            "where:",
            "• left is the first value.",
            "• right is the second value.",
        ]
    )
    assert source_expression_groups(p, g, a) == (g, [])


def test_following_independent_formula_is_not_silently_absorbed():
    p, g, a = source(original() + ["Later:", "second = left + right"])
    out, proof = source_expression_groups(p, g, a)
    assert len(proof) == 1 and out[-2:] == [["7"], ["8"]]


def test_fallback_parent_cannot_claim_the_verified_clause_grammar():
    p, g, a = source(original())
    p.confidence = "FALLBACK_PAGE"
    assert source_expression_groups(p, g, a) == (g, [])


def test_default_units_stay_exact_and_opt_in_carries_both_complete_source_parts():
    from test_navigation_rule_groups import navigation_source

    from citeweave.navigation_units import EXPRESSION_REVISION, bind_unit_pack, route_units

    child, atoms = navigation_source(original())
    children = {"actual-child": child}
    old = route_units(["actual-child"], children, atoms, conjunct_lists=True)
    assert old == route_units(
        ["actual-child"], children, atoms, conjunct_lists=True, source_expressions=False
    )
    units, _ = route_units(["actual-child"], children, atoms, conjunct_lists=True, source_expressions=True)
    unit = next(u for u in units if "out =" in u["text"])
    assert unit["evidence_ids"] == ["s0", "s1"]
    assert unit["unit_revision"] == EXPRESSION_REVISION
    assert unit["source_expression_binding"]["definition_group"] == ["s2", "s3", "s4", "s5"]
    assert unit["boundary_validation"] == "literal-source-expression-introducer-v1-not-semantic-proof"
    spans = [
        NS(seed_child_id=unit["unit_id"], evidence_id=e, parent_id="parent", origin="seed")
        for e in unit["evidence_ids"]
    ]
    pack = NS(seed_child_ids=[unit["unit_id"]], spans=spans, decisions=[])
    bind_unit_pack(pack, units, children)
    assert pack.seed_child_ids == ["actual-child"] and pack.decisions[0]["reason"] == EXPRESSION_REVISION


def test_source_expression_profile_cannot_be_silently_activated():
    from uuid import uuid4

    from citeweave.conversation_contract import CoreConflict, Scope
    from citeweave.conversation_evidence import validate_evidence
    from citeweave.navigation_units import EXPRESSION_REVISION
    from citeweave.settings import settings

    assert settings().structural_navigation_source_expressions is False
    value = NS(snapshot=None, citations=(), pack=NS(decisions=[dict(reason=EXPRESSION_REVISION)]))
    with pytest.raises(CoreConflict, match="source_expressions_not_enabled"):
        validate_evidence(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), value)


@pytest.mark.parametrize(
    "flags",
    [
        dict(),
        dict(unit_profile=True, conjunct_lists=True),
        dict(
            unit_profile=True,
            conjunct_lists=True,
            unique_anchor_units=True,
            version_blend=True,
            source_lists=True,
            anchor_limit=8,
            capacity_profile="whole-rules-v1",
        ),
    ],
)
def test_runtime_requires_explicit_compatible_source_expression_settings(flags):
    from unittest.mock import patch

    from citeweave.navigation_retrieval import NavigationRetriever

    with (
        patch("citeweave.navigation_retrieval.StructuralSnapshot.model_validate", return_value=NS()),
        patch("citeweave.navigation_retrieval.NavigationSelection.model_validate", return_value=NS()),
        patch("citeweave.navigation_retrieval.StructuralRepository"),
    ):
        with pytest.raises(ValueError, match="source_expressions_require"):
            NavigationRetriever(
                None,
                selection=NS(model_dump=lambda **_: {}),
                model=object(),
                source_expressions=True,
                **flags,
            )
