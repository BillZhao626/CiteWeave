"""Withhold a restoration when a requested revision has no accepted replacement."""

import re

REQUEST = re.compile(
    r"(?:^|[.!?]\s+)(?:please\s+)?(?:restore|reinstate|recover|resume|bring back)\s+"
    r"(?:(?:the|my|our|that|a|last|most recent|previously)\s+){0,3}"
    r"(?:revised|corrected|amended|updated|changed)\s+([^.!?,;\n]{1,100})",
    re.I,
)


def roots(value):
    return {
        w[:-3] + "y" if len(w) > 4 and w.endswith("ies") else w
        for w in re.findall(r"[^\W_]+", value.casefold())
        if len(w) >= 3
    }


def lacks_revision(context, entry):
    from citeweave.conversation_contract import WorkingState

    if not context.previous or not isinstance(context.previous.state, WorkingState):
        return False
    state = context.previous.state
    q = context.request.question
    markers = REQUEST.findall(q)
    if len(markers) != 1 or entry.active or entry.scope != context.request.scope:
        return False
    if (
        context.request.expected_head != context.previous.id
        or context.conversation_id != context.previous.conversation_id
        or state.source.acceptance_id != context.previous.id
    ):
        return False
    # A revision qualifier can remove authority. It cannot select any source or value.
    fields = roots(re.split(r"\b(?:and|then|for)\b", markers[0], maxsplit=1, flags=re.I)[0])
    if not (fields & roots(entry.item.key) & roots(entry.item.value)):
        return False
    # A later accepted reactivation may carry an earlier replacement forward.
    # No action can be inferred from an unsuccessful run or from another key.
    lineage = [
        e
        for e in state.entries
        if (e.item.kind, e.item.key, e.scope) == (entry.item.kind, entry.item.key, entry.scope)
    ]
    if not lineage or lineage[-1] != entry:
        return False
    superseded = {}
    for revised in lineage:
        if revised.item.value == entry.item.value and any(
            old in superseded and superseded[old] == revised.introduced_by for old in revised.item.replaces
        ):
            return False
        if revised.change == "superseded" and not revised.active:
            superseded[revised.item.id] = revised.changed_by
    return True
