"""Bounded lexical query metadata; never documentary or intent authority."""

from typing import Literal

from pydantic import Field

from citeweave.conversation_contract import CoreConflict, DurableDTO
from citeweave.conversation_interpretation import LexicalInterpretationResult
from citeweave.navigation_contract import NavigationSelection


class LexicalQueryPlan(DurableDTO):
    revision: Literal["retrieval-lexical-query-v1"] = "retrieval-lexical-query-v1"
    authority: Literal["search_vocabulary_not_intent_state_or_evidence"] = (
        "search_vocabulary_not_intent_state_or_evidence"
    )
    original_query: str
    lexical_hint: str = Field(min_length=1, max_length=120, pattern=r"^[\x20-\x7e]*$")


class NativeOriginalQueryRecall(DurableDTO):
    """Server-authored receipt of the explicitly selected native recall policy."""

    reason: Literal["native_original_query_recall_v1"] = "native_original_query_recall_v1"
    navigation: NavigationSelection
    actual_query: str
    navigation_authority: Literal["ADVISORY_NOT_SOURCE_EXCLUSION"] = "ADVISORY_NOT_SOURCE_EXCLUSION"
    source_scope_changed: Literal[False] = False


def actual_retrieval_query(decision, pack, *, snapshot=None):
    from citeweave.conversation_interpretation import NavigationInterpretationResult
    from citeweave.navigation_contract import NavigationSelection

    routes = [d for d in pack.decisions if d.get("reason") == "published_node_queries_v1"]
    unavailable = [d for d in pack.decisions if d.get("reason") == "navigation_capacity_original_scope_v1"]
    native = [d for d in pack.decisions if d.get("reason") == "native_original_query_recall_v1"]
    lexical = [d for d in pack.decisions if d.get("reason") == "lexical_query_plan_v1"]
    if native:
        if (
            len(native) != 1
            or routes
            or unavailable
            or lexical
            or snapshot is None
            or not isinstance(decision, NavigationInterpretationResult)
        ):
            raise CoreConflict("navigation_query_plan_identity")
        try:
            receipt = NativeOriginalQueryRecall.model_validate(native[0])
        except ValueError:
            raise CoreConflict("navigation_query_plan_identity") from None
        catalogue = receipt.navigation.catalogue
        if (
            receipt.navigation != decision.navigation
            or receipt.actual_query != decision.selected_query
            or catalogue.scope != decision.scope
            or str(catalogue.workspace_id) != snapshot.workspace_id
            or str(catalogue.scope.kb_id) != snapshot.kb_id
            or catalogue.bindings != tuple(snapshot.bindings)
        ):
            raise CoreConflict("navigation_query_plan_identity")
        return receipt.actual_query
    if unavailable:
        if len(unavailable) != 1 or routes or not isinstance(decision, NavigationInterpretationResult):
            raise CoreConflict("navigation_query_plan_identity")
        receipt = unavailable[0]
        aliases = receipt.get("unavailable_aliases")
        if (
            NavigationSelection.model_validate(receipt["selection"]) != decision.navigation
            or not isinstance(aliases, list)
            or not aliases
            or len(set(aliases)) != len(aliases)
            or not set(aliases) <= {r.alias for r in decision.navigation.routes}
            or receipt.get("membership_limit") != 512
            or receipt.get("actual_query") != decision.selected_query
            or receipt.get("actual_profile") != "telecom-structural-v1"
        ):
            raise CoreConflict("navigation_query_plan_identity")
        return decision.selected_query
    if isinstance(decision, NavigationInterpretationResult) and decision.navigation.routes:
        if (
            len(routes) != 1
            or NavigationSelection.model_validate(routes[0]["selection"]) != decision.navigation
        ):
            raise CoreConflict("navigation_query_plan_identity")
        return decision.selected_query
    if routes:
        raise CoreConflict("navigation_query_plan_identity")
    entries = lexical
    if not entries:
        return decision.selected_query
    if len(entries) != 1 or not isinstance(decision, LexicalInterpretationResult):
        raise CoreConflict("lexical_query_plan_identity")
    plan = LexicalQueryPlan.model_validate(entries[0]["plan"])
    if plan.original_query != decision.selected_query or plan.lexical_hint != decision.lexical_hint:
        raise CoreConflict("lexical_query_plan_identity")
    return plan.lexical_hint
