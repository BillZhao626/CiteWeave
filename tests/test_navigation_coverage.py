"""Original controls for selected-locator obligations; not answer quality."""

from citeweave.navigation_coverage import locator_responsibility_order


def test_selected_locator_gets_whole_unit_before_same_source_broad_expansion_can_consume_anchors():
    rankings = [["broad-1", "broad-2", "direct"], ["loss", "broad-1"]]
    observations = [
        dict(route_id="Q1", alias="N1", allowed_ids=["selected-child"]),
        dict(route_id="Q2", alias="N2", allowed_ids=["loss-child"]),
    ]
    units = {
        u: dict(anchor_child_id=a)
        for u, a in [
            ("broad-1", "other"),
            ("broad-2", "another"),
            ("direct", "selected-child"),
            ("loss", "loss-child"),
        ]
    }
    order, audit = locator_responsibility_order(rankings, observations, units)
    assert order == ["direct", "loss", "broad-1", "broad-2"]
    assert set(order) == {"broad-1", "broad-2", "direct", "loss"}
    assert audit["original_order"] == ["broad-1", "loss", "broad-2", "direct"]
    assert [r["unit_id"] for r in audit["obligations"]] == ["direct", "loss"]


def test_missing_full_node_unit_is_reported_without_inventing_evidence():
    order, audit = locator_responsibility_order(
        [["retrieved"]],
        [dict(route_id="Q1", alias="N1", allowed_ids=["unread"])],
        {"retrieved": dict(anchor_child_id="different")},
    )
    assert order == ["retrieved"] and audit["obligations"][0]["unit_id"] is None
