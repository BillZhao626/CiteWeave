"""Bounded lexical query metadata; never documentary or intent authority."""

import re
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


class RetiredTopicSearch(DurableDTO):
    reason: Literal["retired_topic_search_v1"] = "retired_topic_search_v1"
    original_query: str
    projected_query: str
    withdrawn_start: int = Field(ge=0)
    withdrawn_end: int = Field(gt=0)


_WITHDRAWN_TOPIC = re.compile(
    r"^(?:更正[：:][ \t]*(?:这次|现在)?(?:只)?关注[^\r\n。；！？,，:：<>`\"“”]{2,70}?"
    r"(?P<zh>而非[ \t]+(?P<zh_topic>[A-Za-z0-9][A-Za-z0-9_.-]{0,39}))(?=[ \t]*[。；])"
    r"|Correction:[ \t]*(?:(?:now|only)[ \t]+)?focus on [^\r\n.!?;,:<>`\"“”]{2,70}?"
    r"(?P<en>[ \t]+rather than[ \t]+(?P<en_topic>[A-Za-z0-9][A-Za-z0-9_.-]{0,39}?))"
    r"(?=[ \t]*[.;](?:[ \t]|$)))",
    re.IGNORECASE,
)


def retired_topic_search(query: str) -> RetiredTopicSearch | None:
    """Drop the explicitly withdrawn topic delimiter from the search copy only."""
    if "\n" in query or "\r" in query:
        return None
    match = _WITHDRAWN_TOPIC.match(query)
    if match is None:
        return None
    segment = "zh" if match["zh"] is not None else "en"
    start, end = match.span(segment)
    projected = query[:start] + query[end:]
    topic = re.escape(match[f"{segment}_topic"])
    if re.search(rf"(?<![A-Za-z0-9_.-]){topic}(?![A-Za-z0-9_.-])", projected, re.IGNORECASE):
        return None
    return RetiredTopicSearch(
        original_query=query, projected_query=projected, withdrawn_start=start, withdrawn_end=end
    )


def flat_outline(selection):
    return (
        selection is not None
        and not selection.routes
        and not selection.catalogue.nodes
        and not any(selection.catalogue.omitted.values())
    )


def actual_retrieval_query(decision, pack, *, snapshot=None):
    from citeweave.conversation_interpretation import NavigationInterpretationResult
    from citeweave.navigation_contract import NavigationSelection

    routes = [d for d in pack.decisions if d.get("reason") == "published_node_queries_v1"]
    unavailable = [d for d in pack.decisions if d.get("reason") == "navigation_capacity_original_scope_v1"]
    native = [d for d in pack.decisions if d.get("reason") == "native_original_query_recall_v1"]
    lexical = [d for d in pack.decisions if d.get("reason") == "lexical_query_plan_v1"]
    projected = [d for d in pack.decisions if d.get("reason") == "retired_topic_search_v1"]
    aliases = [d for d in pack.decisions if d.get("reason") == "source-option-aliases-v1"]
    if aliases:
        from citeweave.source_option_aliases import option_alias_receipt

        if routes or unavailable or native or lexical or projected or snapshot is None:
            raise CoreConflict("source_option_alias_conflict")
        try:
            alias = option_alias_receipt(pack, snapshot)
        except (KeyError, TypeError, ValueError):
            raise CoreConflict("source_option_alias_identity") from None
        if alias.original_query != decision.selected_query:
            raise CoreConflict("source_option_alias_identity")
        return alias.projected_query
    if projected:
        if (
            len(projected) != 1
            or routes
            or unavailable
            or native
            or lexical
            or snapshot is None
            or not isinstance(decision, NavigationInterpretationResult)
            or decision.mode != "USE_ORIGINAL"
            or decision.selected_query != decision.original_question
            or not flat_outline(decision.navigation)
        ):
            raise CoreConflict("retired_topic_search_identity")
        catalogue = decision.navigation.catalogue
        expected = retired_topic_search(decision.original_question)
        if (
            expected is None
            or expected.model_dump(mode="json") != projected[0]
            or catalogue.scope != decision.scope
            or str(catalogue.workspace_id) != snapshot.workspace_id
            or catalogue.bindings != tuple(snapshot.bindings)
        ):
            raise CoreConflict("retired_topic_search_identity")
        return expected.projected_query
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
