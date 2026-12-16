"""Prove a selected operation and an empty pronoun reference point at one switch."""

import re

from citeweave.interpretation_format import quote_span

SWITCH = re.compile(
    r"(?i)^\s*(?:what if|suppose|imagine)\s+(?:we|i)\s+(?:temporarily\s+)?"
    r"(?:(?:turn(?:ed)?|switch(?:ed)?)\s+(it)\s+(on|off)|(enable[d]?|disable[d]?)\s+(it))"
    r"(?:\s+(?:temporarily|briefly|once|for\s+(?:a|an|one)\s+"
    r"(?:(?:training|short|brief|practice)\s+)?(?:demo|demonstration|exercise|test|illustration|trial|simulation)))?"
    r"\s*[?.]"
)


def switch_reference(context, entry, use, phrase):
    previous = context.previous
    q = context.request.question
    if (
        entry.item.kind != "constraint"
        or use.use != "inherit_value"
        or entry.item.replaces
        or not entry.active
        or entry.introduced_by != previous.state.source
        or previous.id != context.request.expected_head
        or previous.conversation_id != context.conversation_id
        or not (entry.scope == previous.state.scope == context.request.scope)
        or len(context.request.scope.version_ids) != 1
        or previous.state.entries != (entry,)
        or context.history.state_projection != (entry,)
        or previous.state.delta.put != (entry.item,)
        or context.history.search_incomplete
        or context.history.failure
        or context.history.cutoff
        or phrase != use.mention
        or use.item_id != entry.item.id
        or phrase.quote != "it"
        or len(re.findall(r"\bit\b", q, re.I)) != 1
    ):
        return False
    signals = previous.state.delta.signals
    if signals.topic or signals.task or signals.entities or signals.constraints != (entry.item.value,):
        return False
    match = SWITCH.match(q)
    if not match:
        return False
    if re.search(
        r"(?i)\b(?:remember|update|change|instead|restore|withdraw|remove|enable|disable)\b", q[match.end() :]
    ):
        return False
    span = quote_span(q, phrase.quote, phrase.occurrence)
    if match.span(1 if match[1] else 4) != (span.start, span.end):
        return False
    values = re.findall(r"\b(?:disabled|enabled)\b", entry.item.value.casefold())
    if (
        len(values) != 1
        or re.search(r"(?i)\b(?:not|never|and|or|neither|except|unless|if)\b", entry.item.value)
        or not re.search(r"(?i)\s(?:enabled|disabled)\.?$", entry.item.value)
    ):
        return False
    now_off = values[0] == "disabled"
    to_on = (match[2] or match[3]).lower() in {"on", "enable", "enabled"}
    if now_off != to_on:
        return False
    sources = [s for g in context.history.candidates for s in g.sources]
    return (
        len(sources) == 1
        and sources[0].ref == entry.introduced_by
        and sources[0].acceptance.state == previous.state
        and sources[0].request.scope == entry.scope
        and entry.item.value in sources[0].request.question
    )
