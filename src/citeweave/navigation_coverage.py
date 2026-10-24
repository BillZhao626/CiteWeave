"""Opt-in selected-locator responsibility; no inferred source or condition rules."""

from citeweave.navigation_retrieval import interleave


def locator_responsibility_order(rankings, observations, units):
    """Reserve one real complete unit per explicitly selected node, then ranks.

    A same-version expansion cannot consume every anchor before the selected
    locator itself has a chance to supply evidence. Whole-unit and all Pack
    bounds still decide admission. This establishes locator responsibility,
    not semantic sufficiency or automatic support for a conclusion.
    """
    if len(rankings) != len(observations):
        raise ValueError("navigation_route_responsibility_count")
    reserved, obligations = [], []
    for ranking, observation in zip(rankings, observations, strict=True):
        allowed = set(observation["allowed_ids"])
        winner = next((u for u in ranking if units[u]["anchor_child_id"] in allowed), None)
        if winner is not None and winner not in reserved:
            reserved.append(winner)
        obligations.append(dict(route_id=observation["route_id"], alias=observation["alias"], unit_id=winner))
    original = interleave(rankings)
    return reserved + [u for u in original if u not in reserved], dict(
        revision="explicit-locator-unit-responsibility-v1",
        authority="selection_obligation_not_semantic_sufficiency",
        original_order=original,
        obligations=obligations,
    )
