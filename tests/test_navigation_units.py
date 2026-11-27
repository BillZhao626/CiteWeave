"""Original physical fixtures, never model-quality or semantic-support claims."""

from types import SimpleNamespace as NS

import pytest
from test_fallback_continuation import lines

from citeweave.navigation_units import (
    bind_unit_pack,
    complete_arithmetic_assignment,
    physical_units,
    route_units,
    unit_children,
)


def original():
    child, following, atoms = lines()
    parent = child["parent"]
    parent.confidence = "VERIFIED_RULE"
    for eid, atom in atoms.items():
        atom.evidence["boxes"][0].update(left=0.1, right=0.5)
    return child, following, atoms


def test_complete_group_may_intersect_several_actual_children_without_rewriting_them():
    child, following, atoms = original()
    offered, rejected = route_units(["first", "second"], {"first": child, "second": following}, atoms)
    assert rejected == [] and len(offered) == 1
    assert offered[0]["evidence_ids"] == ["a", "b"]
    assert offered[0]["anchor_child_id"] == "first"
    assert offered[0]["text"] == atoms["a"].text + "\n" + atoms["b"].text
    derived = unit_children(offered, {"first": child})
    assert derived[offered[0]["unit_id"]]["span_ids"] == ["a", "b"]
    assert child["span_ids"] == ["a"] and following["span_ids"] == ["b"]


def test_fragment_boundary_is_explicitly_rejected_not_clipped_or_completed():
    child, following, atoms = original()
    atoms["b"].text = "the missing object"
    offered, rejected = route_units(["first"], {"first": child}, atoms)
    assert offered == [] and rejected[0]["reason"] == "physical_unit_unfinished_boundary"


def test_complete_source_equation_without_sentence_punctuation_is_not_discarded_or_rewritten():
    child, _, atoms = original()
    child["parent"].content_ids = ["a"]
    atoms["a"].text = "payload.limit = min(peer_limit+8, local_limit) - header_bytes - option_bytes"
    before = atoms["a"].text
    offered, rejected = route_units(["original-child"], {"original-child": child}, atoms)
    assert not rejected and len(offered) == 1
    assert offered[0]["evidence_ids"] == ["a"] and offered[0]["text"] == before
    assert offered[0]["anchor_child_id"] == "original-child"
    assert offered[0]["boundary_validation"] == "complete-arithmetic-assignment-v1-not-semantic-proof"
    assert atoms["a"].text == before and child["span_ids"] == ["a"]


def test_equation_with_unjoined_following_operator_is_not_misrepresented_as_complete():
    child, _, atoms = original()
    atoms["a"].text = "result = first + second"
    atoms["b"].text = "+ remaining_term"
    atoms["b"].evidence["boxes"][0].update(top=0.6, bottom=0.62)
    offered, rejected = route_units(["first"], {"first": child}, atoms)
    assert not offered and rejected[0]["reason"] == "physical_unit_unfinished_boundary"


@pytest.mark.parametrize("text", ["limit = max(1, measured) + overhead", "rate = (size - 2) / elapsed"])
def test_expression_boundary_recognition_is_generic_syntax_not_protocol_matching(text):
    assert complete_arithmetic_assignment(text)


@pytest.mark.parametrize(
    "text",
    [
        "the missing object",
        "result = first +",
        "result = min(first, second",
        "result = first + second) - overhead",
        "result = first < second",
        "result = True + second",
        "result = 1e999 + second",
        "result = unknown_function(first, second)",
        "result = namespace.function(first, second)",
        "result = first + second; another = 1",
        "result = first + second # incomplete qualifier",
        "result = max(*values)",
        "result = first",
        "result = other = first + second",
        "result = " + "(" * 300 + "first" + ")" * 300,
        "result = " + "a" * 1600,
    ],
)
def test_unproven_source_expression_boundaries_stay_ineligible(text):
    assert not complete_arithmetic_assignment(text)


def test_cross_page_bridge_preserves_intervening_footer_atom():
    child, following, atoms = original()
    footer = NS(
        text="Original Publisher Page 1",
        version_id=atoms["a"].version_id,
        evidence={"boxes": [dict(page_index=0, top=0.9, bottom=0.92, left=0.1, right=0.5)]},
    )
    atoms["footer"] = footer
    atoms["b"].evidence["boxes"][0].update(page_index=1, top=0.1, bottom=0.12)
    child["parent"].content_ids = ["a", "footer", "b"]
    assert physical_units(child["parent"], child["row"], atoms) == [["a", "footer", "b"]]


@pytest.mark.parametrize(
    ("before", "after", "before_top", "after_top", "page", "joins"),
    [
        ("Use either the hardware switch or", "GPIO can be driven by the controller.", 0.81, 0.09, 1, True),
        ("Use either the hardware switch", "GPIO can be driven by the controller.", 0.81, 0.09, 1, False),
        ("Use either the hardware switch or", "GPIO CONFIGURATION", 0.81, 0.09, 1, False),
        ("Use either the hardware switch or", "GPIO can be driven by the controller.", 0.60, 0.09, 1, False),
        ("Use either the hardware switch or", "GPIO can be driven by the controller.", 0.81, 0.31, 1, False),
        ("Use either the hardware switch or", "GPIO can be driven by the controller.", 0.81, 0.09, 2, False),
    ],
)
def test_coordinated_page_break_requires_literal_and_physical_boundaries(
    before, after, before_top, after_top, page, joins
):
    child, _, atoms = original()
    atoms["a"].text = before
    atoms["a"].evidence["boxes"][0].update(top=before_top, bottom=before_top + 0.01)
    atoms["b"].text = after
    atoms["b"].evidence["boxes"][0].update(page_index=page, top=after_top, bottom=after_top + 0.01)
    atoms["footer"] = NS(
        text="Original Publisher Page 1",
        version_id=atoms["a"].version_id,
        evidence={"boxes": [dict(page_index=0, top=0.9, bottom=0.92, left=0.1, right=0.5)]},
    )
    child["parent"].content_ids = ["a", "footer", "b"]
    baseline, _ = route_units(["first"], {"first": child}, atoms)
    units, _ = route_units(["first"], {"first": child}, atoms, coordinated_page_breaks=True)
    assert not baseline
    assert [u["evidence_ids"] for u in units] == ([["a", "footer", "b"]] if joins else [])
    if joins:
        assert units[0]["text"] == "\n".join((before, atoms["footer"].text, after))
        assert units[0]["anchor_child_id"] == "first"


@pytest.mark.parametrize("change", ["page_gap", "uppercase", "too_many_intermediate"])
def test_ambiguous_page_bridge_stays_unjoined(change):
    child, following, atoms = original()
    atoms["b"].evidence["boxes"][0].update(page_index=1)
    if change == "page_gap":
        atoms["b"].evidence["boxes"][0]["page_index"] = 2
    elif change == "uppercase":
        atoms["b"].text = "New independent paragraph."
    else:
        extras = []
        for n in range(4):
            eid = f"f{n}"
            extras.append(eid)
            atoms[eid] = NS(
                text=f"Publisher {n}",
                version_id=atoms["a"].version_id,
                evidence={
                    "boxes": [
                        dict(page_index=0, top=0.6 + n * 0.06, bottom=0.62 + n * 0.06, left=0.1, right=0.5)
                    ]
                },
            )
        child["parent"].content_ids = ["a", *extras, "b"]
    assert not any("a" in g and "b" in g for g in physical_units(child["parent"], child["row"], atoms))


def test_durable_pack_anchors_and_origins_return_to_real_children():
    child, following, atoms = original()
    units, _ = route_units(["actual-child"], {"actual-child": child}, atoms)
    uid = units[0]["unit_id"]
    spans = [
        NS(seed_child_id=uid, evidence_id=e, parent_id=str(child["parent"].id), origin="seed")
        for e in ["a", "b"]
    ]
    pack = NS(seed_child_ids=[uid], spans=spans, decisions=[])
    bind_unit_pack(pack, units, {"actual-child": child})
    assert pack.seed_child_ids == ["actual-child"]
    assert [s.origin for s in pack.spans] == ["seed", "sibling"]
    assert pack.decisions[-1]["selected_unit_ids"] == [uid]
    assert pack.decisions[-1]["units"][0]["text"] == units[0]["text"]


def test_composed_query_never_drops_original_intent_when_bounds_reject_hint():
    from citeweave.model_client import GatewayError
    from citeweave.navigation_unit_retrieval import composed_rerank_query

    seen = []

    class Model:
        def query_tokens(self, text):
            seen.append(text)
            if "\n" in text:
                raise GatewayError("model_http_422")
            return {"bge_query": 4}

    text, tokens, reason = composed_rerank_query(Model(), "actual original conditions", "focused words")
    assert seen == ["actual original conditions\nfocused words", "actual original conditions"]
    assert text == "actual original conditions" and "http422" in reason
    assert tokens == {"bge_query": 4}
    seen.clear()
    text, _, reason = composed_rerank_query(Model(), "a" * 500, "b" * 120)
    assert seen == ["a" * 500] and text == "a" * 500 and "character_bound" in reason


def test_composed_query_does_not_hide_model_transport_failure():
    from citeweave.model_client import GatewayError
    from citeweave.navigation_unit_retrieval import composed_rerank_query

    class Model:
        def query_tokens(self, text):
            raise GatewayError("model_timeout")

    with pytest.raises(GatewayError, match="model_timeout"):
        composed_rerank_query(Model(), "original", "focus")
