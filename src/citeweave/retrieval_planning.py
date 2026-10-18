"""Bounded lexical query metadata; never documentary or intent authority."""

from typing import Literal

from pydantic import Field

from citeweave.conversation_contract import CoreConflict, DurableDTO
from citeweave.conversation_interpretation import LexicalInterpretationResult


class LexicalQueryPlan(DurableDTO):
    revision: Literal["retrieval-lexical-query-v1"] = "retrieval-lexical-query-v1"
    authority: Literal["search_vocabulary_not_intent_state_or_evidence"] = (
        "search_vocabulary_not_intent_state_or_evidence"
    )
    original_query: str
    lexical_hint: str = Field(min_length=1, max_length=120, pattern=r"^[\x20-\x7e]*$")


def actual_retrieval_query(decision, pack):
    from citeweave.conversation_interpretation import NavigationInterpretationResult
    from citeweave.navigation_contract import NavigationSelection

    routes = [d for d in pack.decisions if d.get("reason") == "published_node_queries_v1"]
    if isinstance(decision, NavigationInterpretationResult) and decision.navigation.routes:
        if (
            len(routes) != 1
            or NavigationSelection.model_validate(routes[0]["selection"]) != decision.navigation
        ):
            raise CoreConflict("navigation_query_plan_identity")
        return decision.selected_query
    if routes:
        raise CoreConflict("navigation_query_plan_identity")
    entries = [d for d in pack.decisions if d.get("reason") == "lexical_query_plan_v1"]
    if not entries:
        return decision.selected_query
    if len(entries) != 1 or not isinstance(decision, LexicalInterpretationResult):
        raise CoreConflict("lexical_query_plan_identity")
    plan = LexicalQueryPlan.model_validate(entries[0]["plan"])
    if plan.original_query != decision.selected_query or plan.lexical_hint != decision.lexical_hint:
        raise CoreConflict("lexical_query_plan_identity")
    return plan.lexical_hint
