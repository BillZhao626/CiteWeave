"""Verify one declared edit against its own clause and the selected active item.

No proposal is synthesized. In particular, a literal in a second question
cannot supply the proposed setting in the first. The normal role decoder
still checks every occurrence, source and proposed write before use.
"""

import re

from citeweave.conversation_contract import CoreConflict, WorkingState
from citeweave.conversation_history import project_state
from citeweave.corrected_count import _contains, _measure, _words
from citeweave.independent_question import single_question
from citeweave.interpretation_format import quote_span
from citeweave.substitution_option import CLAUSE, FORBIDDEN
from citeweave.withdrawal_binding import IDENTIFIER, SEPARATE

REVISION = "explicit-replacement-binding-v1"
# A command may precede a distinct lookup. Do not turn free prose into a command.
_COUNT = re.compile(
    r"(?i:change|correct|set|update|replace) (?:the )?"
    r"(?:(?P<before>[A-Z][\w-]*) (?P<left>[a-z]+(?:[ -][a-z]+)*) count|"
    r"(?P<right>[a-z]+(?:[ -][a-z]+)*) count for (?P<after>[A-Z][\w-]*))"
    r" (?i:to|with) (?P<new>[0-9]+)"
)
_ASSIGN = re.compile(
    r"(?i:correction:|update:) (?:the )?(?P<field>[a-z]+(?:[ -][a-z]+)*)"
    r" for (?P<owner>[A-Z][\w-]*) is now (?P<new>[\w-]+)"
)
_QUANTITY = re.compile(
    r"(?i:make that|change that to|set that to) (?P<new>[0-9]+) (?P<field>[a-z]+(?:[ -][a-z]+)*)"
    r" for (?P<owner>[A-Z][\w-]*)"
)


def unique(text, identifier):
    # Punctuation inside the identifier is not a word boundary. In particular
    # an earlier "Name.QA" or "Name/QA" never vouches for "Name".
    return re.findall(IDENTIFIER, text).count(identifier) == 1


def _owner(key, initial, owner):
    # Do not apply plural stemming to names.
    key_parts = re.findall(r"[^\W_]+", key.casefold())
    name = re.findall(r"[^\W_]+", owner.casefold())
    return unique(initial, owner) and any(key_parts[i : i + len(name)] == name for i in range(len(key_parts)))


def _source(payload, entry):
    selected = [s for g in payload.groups for s in g.sources if s.source == entry.introduced_by]
    if len(selected) != 1 or selected[0].scope != entry.scope:
        raise CoreConflict("replacement_unavailable_declaration")
    return selected[0]


def _declared_unit(text, key):
    prior = re.search(r"\b[0-9]+ ([a-z]+(?:[ -][a-z]+)*?)(?: for (?:the )?[A-Z][\w-]*(?: [a-z]+)*)?$", text)
    return prior[1] if prior and _contains(key, _words(prior[1])) else None


def _validate_count(match, item, initial):
    owner = match["before"] or match["after"]
    unit = _declared_unit(initial, item.key)
    if unit and not _measure(unit, match[0], owner, item.key, initial):
        raise CoreConflict("replacement_count_unit")


DISTINCT_COUNT = (
    "The first clause names a count with an additional qualifier. Keep the existing broader "
    "setting active. Do not replace, invalidate or inherit it merely because the owner and "
    "unit overlap. If a separate count is explicitly being set, use continue, no state_uses, "
    "a current constraint quoting the entire setting including owner, qualifier and number, "
    "and one direct put with a distinct key naming the owner and full qualified unit. "
    "If the intended change is ambiguous, clarify without making changes."
)


def separate_count(question, projection):
    """Recognize one additional restriction, using only the authorized active projection."""
    if len(projection) != 1:
        return None
    first, *rest = SEPARATE.split(question, maxsplit=1)
    match = _COUNT.fullmatch(first)
    if not match or not first.lower().startswith("set "):
        return None
    tail = rest[0].strip() if rest else ""
    if tail and (not single_question(tail) or SEPARATE.search(tail[:-1]) or FORBIDDEN.search(tail)):
        return None
    (entry,) = projection
    item = entry.item
    owner = match["before"] or match["after"]
    initial = SEPARATE.split(item.value, maxsplit=1)[0]
    if not entry.active or item.kind != "constraint" or item.replaces or not _owner(item.key, initial, owner):
        return None
    unit = _declared_unit(initial, item.key)
    if not unit or _measure(unit, first, owner, item.key, initial):
        return None
    old, new = _words(unit), _words(match["left"] or match["right"])
    if (
        len(new) > len(old)
        and new[-len(old) :] == old
        and not set(new[: -len(old)]).intersection(
            {"overall", "total", "new", "updated", "current", "original", "old", "previous", "corrected"}
        )
    ):
        return match, owner, new
    return None


def validate_separate_count(question, projection, draft, targets):
    spec = separate_count(question, projection)
    if spec is None:
        return
    # Neither an implicit shift nor an explicit withdrawal can be a
    # substitute for setting this distinct quantity. A clarification
    # already discards writes in the authoritative reducer.
    match, owner, unit = spec
    if targets or len(draft.put) != 1 or draft.topic_relation != "continue" or draft.dependency != "none":
        raise CoreConflict("qualified_count_unresolved")
    (write,) = draft.put
    origins = [f.span for f in draft.facts if f.kind == write.kind and f.value == write.value]
    if (
        write.kind != "constraint"
        or len(origins) != 1
        or not origins[0]
        or origins[0].start > match.start("before" if match["before"] else "right")
        or not match.end("new") <= origins[0].end <= match.end() + 1
        or not _owner(write.key, write.value, owner)
        or not _contains(write.key, unit)
        or write.key == projection[0].item.key
    ):
        raise CoreConflict("qualified_count_literal")


def _sole(value, context, payload, entry, source):
    previous = context.previous
    history = context.history
    state = previous.state if previous else None
    return (
        isinstance(state, WorkingState)
        and previous.conversation_id == context.conversation_id
        and previous.id == context.request.expected_head == history.head == entry.introduced_by.acceptance_id
        and state.source == entry.introduced_by
        and state.entries == payload.working_state == project_state(state, context.request.scope) == (entry,)
        and state.scope == context.request.scope == entry.scope
        and len(state.scope.version_ids) == 1
        and not entry.item.replaces
        and entry.item.kind == "constraint"
        and len(payload.groups) == len(payload.groups[0].sources) == 1
        and not (payload.groups[0].superseded or payload.groups[0].partially_superseded)
        and not (context.required or history.failure or history.cutoff or history.search_incomplete)
        and not (source.signals.task or source.signals.topic or source.signals.entities)
        and source.signals.constraints == (entry.item.value,)
        and entry.item.value in source.original_question
        and value.get("dependency") == "none"
        and value.get("relevant_sources") == [entry.introduced_by.model_dump(mode="json")]
        and all(
            value.get(k) == []
            for k in ("facts", "put", "references", "ambiguities", "corrections", "navigation_queries")
        )
        and value.get("turn_task")
        == dict(kind="task", value=context.request.question, origin=dict(type="current", occurrence=0))
    )


def _field(match, initial, item):
    """A named property in the declaration or a demonstrative with a unique quantity."""
    field = match["field"]
    if not _contains(item.key, _words(field)):
        return False
    if match.re is _ASSIGN:
        anchor = f"{field} for {match['owner']} is "
        return initial.count(anchor) == 1 and (match["owner"] + " is ") in item.value
    if len(re.findall(r"\b[0-9]+\b", initial)) != 1:
        return False
    # "that" may omit a qualifier only when the original has a single
    # count, on the same key, with the exact requested unit at its end.
    prior = re.search(r"\b[0-9]+ ([a-z]+(?:[ -][a-z]+)*?)(?= (?:in|for|on|at|with) |$)", initial)
    return bool(
        prior
        and _contains(item.key, _words(prior[1]))
        and prior[1].split()[-len(field.split()) :] == field.split()
    )


def _match(question):
    command = SEPARATE.split(question, maxsplit=1)[0]
    return (
        CLAUSE.match(question)
        or _COUNT.fullmatch(command)
        or _ASSIGN.fullmatch(command)
        or _QUANTITY.fullmatch(command)
    )


def validate_assignment(question, draft, entries, sources):
    """Use typed origins before generation and again under the PG head lock."""
    match = _match(question)
    if not match:
        return
    writes = [v for v in draft.put if v.replaces]
    if len(writes) != 1 or len(writes[0].replaces) != 1 or len(draft.corrections) != 1:
        raise CoreConflict("replacement_multiple_targets")
    (write,) = writes
    entry = entries[write.replaces[0]]
    source = sources[entry.introduced_by]
    initial = SEPARATE.split(source.request.question, maxsplit=1)[0]
    owner = (match["before"] or match["after"]) if match.re is _COUNT else match["owner"]
    if match.re is CLAUSE and match.end() < len(question) and not question[match.end()].isspace():
        raise CoreConflict("replacement_owner_suffix")
    if not _owner(entry.item.key, initial, owner):
        raise CoreConflict("replacement_owner_conflict")
    if match.re is _COUNT:
        _validate_count(match, entry.item, initial)
    elif match.re is CLAUSE:
        old = match["old"] or match["prior"]
        if not unique(initial, old) or not unique(entry.item.value, old):
            raise CoreConflict("replacement_old_conflict")
    elif not _field(match, initial, entry.item):
        raise CoreConflict("replacement_field_conflict")
    target = "new" if match["new"] else "next"
    end = match.end() if match.re is CLAUSE else match.end() + 1
    origins = [f.span for f in draft.facts if f.kind == write.kind and f.value == write.value]
    if len(origins) != 1 or not origins[0] or draft.corrections[0].mention.end > end:
        raise CoreConflict("replacement_origin_conflict")
    (replacement,) = origins
    if not (replacement.start <= match.start(target) < match.end(target) <= replacement.end <= end):
        raise CoreConflict("replacement_outside_edit")


def bind(value, uses, context, payload, entries, audit):
    """Only two representations need normalization. Never edit the proposed setting."""
    if len(uses) != 1:
        return uses
    (use,) = uses
    question = context.request.question
    output = _match(question)
    if not output or output.re is _COUNT:
        return uses
    sub = output.re is CLAUSE
    if (sub and use.mention.occurrence == 0) or (not sub and value.get("topic_relation") != "shift"):
        return uses
    entry = entries[use.item_id]
    source = _source(payload, entry)
    if not _sole(value, context, payload, entry, source):
        return uses
    command = output[0].removesuffix(".")
    if not question.startswith(command + ". "):
        return uses
    tail = question[len(command) + 1 :].strip()
    if not single_question(tail, require_independent=not sub) or SEPARATE.search(tail[:-1]):
        return uses
    initial = SEPARATE.split(source.original_question, maxsplit=1)[0]
    owner = output["owner"]
    if not owner or not _owner(entry.item.key, initial, owner) or not unique(question, owner):
        return uses
    if FORBIDDEN.search(tail) or re.search(r"(?i)\b(?:and|or|without|never|not|if|unless|except)\b", initial):
        return uses
    if sub and value.get("topic_relation") == "continue":
        # The selected old value has one exact position, itself inside
        # the already validated substitution. Change only its invalid ordinal.
        old = output["old"] or output["prior"]
        target = "new" if output["new"] else "next"
        replacement = quote_span(question, use.replacement.quote, use.replacement.occurrence)
        start = question.find(old)
        if (
            use.mention.occurrence == 0
            or use.mention.quote != old
            or question.find(old, start + 1) >= 0
            or not unique(entry.item.value, old)
            or not unique(initial, old)
            or not unique(entry.item.value, owner)
            or len({old.casefold(), owner.casefold(), output[target].casefold()}) != 3
            or output[target].casefold() in initial.casefold()
            or not replacement.start <= start < start + len(old) <= replacement.end
        ):
            return uses
        uses = [use.model_copy(update={"mention": use.mention.model_copy(update={"occurrence": 0})})]
        change = dict(
            path="state_uses[0].mention.occurrence",
            original=use.mention.occurrence,
            effective=0,
            span=quote_span(question, old, 0).model_dump(),
        )
    elif not sub and value.get("topic_relation") == "shift":
        if (
            use.mention.quote.rstrip(".") != command
            or use.mention.occurrence
            or not _field(output, initial, entry.item)
        ):
            return uses
        value["topic_relation"] = "continue"
        change = dict(path="topic_relation", original="shift", effective="continue", document_question=tail)
    else:
        return uses
    audit.append(
        dict(
            kind=REVISION,
            item_id=str(use.item_id),
            source=entry.introduced_by.model_dump(mode="json"),
            replacement=use.replacement.model_dump(),
            change=change,
        )
    )
    return uses
