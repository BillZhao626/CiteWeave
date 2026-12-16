"""Optional, turn-local views over validated, scope-limited conversation state."""

import re
from dataclasses import dataclass

from citeweave.conversation_contract import CoreConflict, WorkingState
from citeweave.conversation_history import HistorySource, project_state, within
from citeweave.interpretation_format import FormatFact, FormatReference, quote_span

REVISION = "validated-turn-v4"


def explicit_subject(value):
    """An explicit scope can stand on its own even when it echoes history.

    This is only a prompt hint. Match two content terms following one
    demonstrative against the unique same-scope turn which retired an
    unrelated setting. Never extract a fact or choose an origin here.
    """
    history = value.get("candidate_history", {})
    dormant = value.get("state_restoration_catalogue")
    if value.get("history_fact_catalogue") != [] or history.get("working_state") != [] or not dormant:
        return False
    from citeweave.passage_evidence import words

    if not value.get("scope") or re.search(
        r"\b(?:recall|remember\w*|restor\w*|forget|previous\w*|settings?|saved|our|my|we|withdraw\w*|reactivate|resume|undo)\b",
        value["question"],
        re.I,
    ):
        return False
    phrases = [
        s
        for s in re.findall(r"\b(?:this|that|the same)\s+([^\W_]+[\s-]+[^\W_]+)\b", value["question"], re.I)
        if len(words(s)) == 2
    ]
    if len(phrases) != 1:
        return False
    pattern = re.compile(r"(?<!\w)" + re.escape(phrases[0]) + r"(?!\w)", re.I)
    hits = [
        src
        for group in history["groups"]
        for src in group["sources"]
        if src.get("scope") == value["scope"] and pattern.search(src.get("original_question", ""))
    ]
    if len(hits) != 1:
        return False
    return bool(hits[0].get("source")) and all(
        entry.get("retired_by") == hits[0]["source"]
        and not pattern.search(entry["value"])
        and not pattern.search(re.sub(r"[_.-]+", " ", entry.get("original_key", "")))
        for entry in dormant
    )


def independent_empty(value, context, payload, audit, *, allow_writes=True):
    """An optional empty array is safe only in a completely new conversation."""
    if (
        not isinstance(value, dict)
        or (not allow_writes and (value.get("put") != [] or value.get("facts") != []))
        or "state_uses" in value
        or "state_actions" in value
        or context is None
        or context.previous is not None
        or context.request.expected_head is not None
        or payload.working_state
        or payload.groups
        or context.history.candidates
        or context.history.state_projection
        or value.get("topic_relation") != "shift"
        or value.get("dependency") != "none"
        or any(
            value.get(key) != [] for key in ("relevant_sources", "references", "ambiguities", "corrections")
        )
    ):
        return
    task = FormatFact.model_validate(value.get("turn_task"))
    if (
        task.kind != "task"
        or task.value != context.request.question
        or task.origin.type != "current"
        or task.origin.occurrence != 0
    ):
        return
    from citeweave.state_fact_writes import DeclaredFactWrite

    # A first-turn write is not an operation on an existing ID. Never infer
    # the literal, scope, key or write. Require the complete current origin.
    if not isinstance(value.get("facts"), list) or not isinstance(value.get("put"), list):
        return
    for supplied in value["facts"]:
        fact = FormatFact.model_validate(supplied)
        if fact.origin.type != "current":
            return
        quote_span(context.request.question, fact.value, fact.origin.occurrence)
    for supplied in value["put"]:
        if not isinstance(supplied, dict) or supplied.get("replaces") != []:
            return
        write = DeclaredFactWrite.model_validate(supplied)
        if write.fact_index >= len(value["facts"]):
            return
    value["state_uses"] = []
    audit.append(
        dict(
            kind="new-conversation-no-state",
            effect="no eligible prior identity; explicit current writes unchanged",
        )
    )


def terms(text):
    return set(re.findall(r"[^\W_]+", text.casefold()))


def sole_correction(context, entry, phrase):
    """A shared state/reference span may explain an already chosen, recent correction.

    The old literal can corroborate the subject, never supply the value.
    Retired competitors, other subjects and implicit changes fail closed.
    """
    state = context.previous.state
    item = entry.item
    if (
        state.source != entry.introduced_by
        or context.request.expected_head != state.source.acceptance_id
        or state.scope != context.request.scope
        or len(item.replaces) != 1
        or tuple(state.delta.put) != (item,)
        or len(state.entries) != 2
        or state.delta.topic_relation != "continue"
    ):
        return False
    retired = [e for e in state.entries if e.item.id == item.replaces[0] and not e.active]
    if len(retired) != 1:
        return False
    old = retired[0]
    if (
        old.item.key != item.key
        or old.item.kind != item.kind
        or old.scope != state.scope
        or entry.scope != state.scope
        or not any(
            rel.kind == "correction"
            and rel.target == old.introduced_by
            and tuple(rel.state_item_ids) == tuple(item.replaces)
            for rel in state.delta.relations
        )
    ):
        return False
    from citeweave.passage_evidence import words

    clause = next((s for s in re.split(r"[?!.\n]", context.request.question) if phrase.quote in s), "")
    repeated = words(clause.replace(phrase.quote, "")) & words(old.item.value)
    key = terms(item.key)
    return any(
        term in key or (term.endswith("s") and term[:-1] in key) for term in repeated if term.isalpha()
    )


def corrected_count(context, entry, phrase):
    """Check one previously selected count against the exact correction and original slot.

    The retired record is usable for identity, never as a candidate value.
    An unmentioned competitor or a merely similar slot cannot supply a link.
    """
    if entry.item.kind != "constraint" or not sole_correction(context, entry, phrase):
        return False
    state = context.previous.state
    previous = next(e for e in state.entries if e.item.id == entry.item.replaces[0])
    if (
        previous.change != "superseded"
        or previous.changed_by != state.source
        or state.previous_snapshot_id != previous.introduced_by.acceptance_id
        or state.delta.previous_snapshot_id != state.previous_snapshot_id
        or state.delta.deactivate
        or len(state.delta.relations) != 1
        or state.source_turn_id != state.source.turn_id
        or context.previous.conversation_id != context.conversation_id
        or context.previous.id != state.source.acceptance_id
    ):
        return False
    groups = [g for g in context.history.candidates if any(s.ref == state.source for s in g.sources)]
    if len(groups) != 1 or len(groups[0].sources) != 2:
        return False
    sources = {s.ref: s for s in groups[0].sources}
    if set(sources) != {previous.introduced_by, state.source}:
        return False
    change, original = sources[state.source], sources[previous.introduced_by]
    if (
        original.request.scope != state.scope
        or original.acceptance.conversation_id != context.conversation_id
        or change.request.scope != state.scope
        or change.request.expected_head != state.previous_snapshot_id
        or change.acceptance.conversation_id != context.conversation_id
        or change.acceptance.state != state
    ):
        return False
    from citeweave.corrected_count import same_field

    return same_field(
        context.request.question,
        phrase.quote,
        entry.item,
        previous.item.value,
        original.request.question,
        change.request.question,
    )


def link_existing(
    value,
    uses,
    context,
    payload,
    audit,
    *,
    same_mention=False,
    correction_link=False,
    same_predicate=False,
    binary=False,
):
    """Co-refer only to the exact, separately chosen state fact about this object.

    A repeated noun may supply an object link, never authority to inherit.
    A competing owner is not resolved by recency. We don't fill raw fact,
    source or action omissions here.
    """
    raw = value.get("references")
    if (
        len(uses) != 1
        or uses[0].use != "inherit_value"
        or value.get("topic_relation") != "continue"
        or value.get("dependency") != "required"
        or not isinstance(raw, list)
        or len(raw) != 1
        or any(value.get(k) != [] for k in ("ambiguities", "facts", "put", "corrections"))
        or context.previous is None
        or not isinstance(context.previous.state, WorkingState)
        or len(payload.working_state) != 1
        or project_state(context.previous.state, context.request.scope) != payload.working_state
    ):
        return
    ref = FormatReference.model_validate(raw[0])
    if ref.candidates:
        return
    use = uses[0]
    entry = payload.working_state[0]
    source = entry.introduced_by.model_dump(mode="json")
    question = context.request.question
    if (
        entry.item.id != use.item_id
        or entry.item.kind not in ("constraint", "entity", "topic")
        or value.get("relevant_sources") != [source]
        or not entry.active
        or not within(entry.scope, context.request.scope)
    ):
        return
    phrase = ref.mention
    if binary and same_mention and phrase.quote == "it":
        from citeweave.selected_switch import switch_reference

        if switch_reference(context, entry, use, phrase):
            attach_reference(raw, entry, source, phrase, audit, "same-selected-switch")
        return
    if (
        correction_link == "selected-count"
        and same_mention
        and phrase == use.mention
        and question.count(phrase.quote) == 1
        and corrected_count(context, entry, phrase)
    ):
        quote_span(question, phrase.quote, phrase.occurrence)
        attach_reference(raw, entry, source, phrase, audit, "same-corrected-count")
        return
    nominal = re.fullmatch(r"(?:this|that|the same|the current)\s+([a-z][a-z-]+)", phrase.quote, re.I)
    if not nominal and same_predicate and same_mention:
        from citeweave.lookup_choices import possessive

        nominal = possessive(phrase, use, entry, question, context.request.scope)
        if nominal and (
            nominal[1].casefold() not in terms(entry.item.value)
            or nominal[1].casefold() not in terms(entry.item.key)
        ):
            return
    if not nominal or question.count(phrase.quote) != 1:
        return
    quote_span(question, phrase.quote, phrase.occurrence)
    quote_span(question, use.mention.quote, use.mention.occurrence)
    key = terms(entry.item.key)
    noun = nominal[1].casefold()
    from citeweave.passage_evidence import words

    topic = words(question.replace(phrase.quote, "")) & words(entry.item.value)
    slot = key - {noun}
    corrected = (
        correction_link is True
        and same_mention
        and phrase == use.mention
        and sole_correction(context, entry, phrase)
    )
    if not corrected and (
        noun not in key
        or not (
            (same_mention and phrase == use.mention and noun in terms(entry.item.value))
            or slot & topic
            or (
                slot & words(use.mention.quote)
                and topic & words(question.replace(use.mention.quote, "").replace(phrase.quote, ""))
            )
        )
    ):
        return
    # Include retired, similarly named objects when proving uniqueness.
    if any(
        other.item.key != entry.item.key
        and noun in terms(other.item.key)
        and within(other.scope, context.request.scope)
        for other in context.previous.state.entries
    ):
        return
    attach_reference(raw, entry, source, phrase, audit, "co-refer-selected-item")


def attach_reference(raw, entry, source, phrase, audit, kind):
    raw[0]["candidates"] = [
        dict(
            kind=entry.item.kind,
            value=entry.item.value,
            origin=dict(type="state", source=source, state_item_id=str(entry.item.id)),
        )
    ]
    audit.append(
        dict(
            kind=kind,
            mention=phrase.model_dump(),
            item_id=str(entry.item.id),
            introduced_by=source,
            effect="same active fact and scope; no new value or write",
        )
    )


def restoration_channels(value, restorables, visible):
    """Give an eligible setting one route back to its original key.

    Keep unrelated facts, even ones with identical values. A repeated signal
    is an alias only if the source actually depended on this precise origin.
    """
    if not restorables:
        return
    from citeweave.conversation_contract import SourceRef

    choices = []
    for entry, fact in restorables.values():
        choices.append(
            dict(
                item_id=str(entry.item.id),
                original_key=entry.item.key,
                kind=entry.item.kind,
                value=fact["value"],
                introduced_by=fact["origin"]["source"],
                retired_by=entry.changed_by.model_dump(mode="json") if entry.changed_by else None,
            )
        )

    def alias(fact):
        if fact["origin"]["type"] != "history":
            return False
        ref = SourceRef.model_validate(fact["origin"]["source"])
        source = visible.get(ref)
        return any(
            (entry.item.kind, entry.item.value) == (fact["kind"], fact["value"])
            and (
                ref == entry.introduced_by
                or (
                    source
                    and any(
                        rel.kind == "dependency" and rel.target == entry.introduced_by
                        for rel in source.relations
                    )
                )
            )
            for entry, _ in restorables.values()
        )

    value["history_fact_catalogue"] = [f for f in value["history_fact_catalogue"] if not alias(f)]
    value["state_restoration_catalogue"] = choices
    value["return_decision"] = dict(
        when="Only if the user returns to an eligible previous setting. If a name is ambiguous, clarify. For an unrelated new question leave this catalogue unused.",
        topic_relation="return",
        dependency="required",
        state_uses="Declare restore_value with the matching offered item_id and an exact current mention.",
        relevant_sources="Select that row's introduced_by. The application supplies its original fact AND original key.",
        other_fields="Do not also copy this setting into facts, references, corrections or put. A withdrawn or replaced value is never eligible. Recency cannot substitute for object identity.",
    )


def changes_for(context, decision):
    """Applied after interpret() validated the proposed delta with reduce_state().

    Explicit user changes only. Implicit retirement on shift is not a withdrawal.
    A precondition is never sent as a second effective value.
    """
    if decision.mode == "CLARIFY":
        return ()
    delta = decision.delta
    if (
        delta.previous_snapshot_id != context.request.expected_head
        or delta.source_turn_id != context.turn_id
        or decision.scope != context.request.scope
    ):
        raise CoreConflict("turn_effect_scope")
    active = {
        e.item.id: e
        for e in context.history.state_projection
        if e.active and within(e.scope, context.request.scope)
    }
    corrected = {i: r.target for r in delta.relations if r.kind == "correction" for i in r.state_item_ids}
    result = []
    replaced = set()
    for item in delta.put:
        if item.kind == "ambiguity":
            continue
        if item.replaces:
            for i in item.replaces:
                old = active.get(i)
                if (
                    old is None
                    or corrected.get(i) != old.introduced_by
                    or (old.item.key, old.item.kind) != (item.key, item.kind)
                ):
                    raise CoreConflict("turn_effect_replacement")
                replaced.add(i)
            operation = "replace"
        elif (
            delta.topic_relation == "return"
            and context.previous
            and isinstance(context.previous.state, WorkingState)
            and any(
                f.source == e.introduced_by
                and not e.active
                and within(e.scope, decision.scope)
                and f.value == item.value == e.item.value
                and f.kind == item.kind == e.item.kind
                and e.item.key == item.key
                for f in decision.facts
                for e in context.previous.state.entries
            )
        ):
            operation = "restore"
        else:
            operation = "remember"
        result.append(dict(operation=operation, key=item.key, current=item.value))
    for i in delta.deactivate:
        if delta.topic_relation != "continue" or i in replaced or i not in corrected:
            continue
        entry = active.get(i)
        if entry is None or corrected[i] != entry.introduced_by:
            raise CoreConflict("turn_effect_target")
        if entry.item.kind != "ambiguity":
            result.append(dict(operation="withdraw", key=entry.item.key))
    return tuple(result)


def prior_withdrawals(context, decision, *, bind_owner=False, notes_owner=False, note_attribution=False):
    if decision.mode == "CLARIFY":
        return ()
    return tuple(
        x.key
        for x in _withdrawals(
            context,
            decision,
            bind_owner=bind_owner,
            notes_owner=notes_owner,
            note_attribution=note_attribution,
        )
    )


@dataclass(frozen=True)
class Withdrawal:
    """Internal comparison material only. Never serialize it to generation."""

    key: str
    origin: HistorySource
    removal: HistorySource


def delivery_withdrawals(context, decision):
    """Determine which past actions will actually inform a reply."""
    from citeweave.settings import settings

    cfg = settings()
    if cfg.turn_memory != "lifecycle-v4" or cfg.interpretation_state_use_profile != "exclusive-return-v2":
        return ()
    if decision.mode == "CLARIFY":
        return clarification_sources(context, decision) if cfg.turn_note_attribution else ()
    # An explicit request to restore a setting needs proof of that field,
    # not merely a matching owner or a word shared with another property.
    if cfg.turn_independent_question and cfg.turn_note_attribution and restore_boundary(context, decision):
        return clarification_sources(context, decision)
    return _withdrawals(
        context,
        decision,
        bind_owner=cfg.turn_withdrawal_binding,
        notes_owner=cfg.turn_notes_owner,
        note_attribution=cfg.turn_note_attribution,
    )


def restore_boundary(context, decision):
    """End of the operation, with no authority to change, infer or revive a value."""
    from citeweave.withdrawal_binding import SEPARATE, restore_request

    question = context.request.question
    if not restore_request(question) or decision.sources or decision.bindings:
        return None
    first_end = len(SEPARATE.split(question, maxsplit=1)[0])
    if decision.mode == "USE_ORIGINAL":
        if (
            decision.topic_relation != "shift"
            or decision.selected_query != question
            or context.history.state_projection
            or decision.delta.put
            or decision.delta.deactivate
            or decision.delta.relations
            or decision.facts
            or decision.ambiguities
        ):
            return None
        return first_end
    if decision.mode != "CLARIFY" or len(decision.ambiguities) != 1:
        return None
    unresolved = decision.ambiguities[0]
    if (
        unresolved.reason != "unresolved_reference"
        or unresolved.candidates
        or not unresolved.mention
        or unresolved.mention.start != 0
        or unresolved.mention.end < first_end
    ):
        return None
    return unresolved.mention.end


def clarification_sources(context, decision):
    """Reproducible at inspection even after turning the optional path off."""
    if not restore_boundary(context, decision):
        return ()
    return _withdrawals(
        context, decision, bind_owner=True, notes_owner=True, note_attribution=True, require_field=True
    )


def clarification_delivery(decision, withdrawals):
    """Preserve CLARIFY, the unresolved span, and its exact original delta."""
    from citeweave.conversation_contract import ProducedResult

    if decision.mode != "CLARIFY" or not withdrawals:
        return decision
    return decision.model_copy(
        update=dict(
            control_result=ProducedResult(
                kind="clarification",
                text=(
                    "That setting was withdrawn from this conversation. I haven’t restored it. "
                    "Please give the value you want to use now. I haven’t checked the documentation yet."
                ),
            )
        )
    )


def _withdrawals(context, decision, *, bind_owner, notes_owner, note_attribution, require_field=False):
    """A conversation can answer a later question about a removed preference.

    Supply only keys. Prove withdrawal against the most recent binding and
    original in-scope accepted change. A topic shift or replacement does not
    establish withdrawal. Never provide a previous value or use this to
    create a fact, change an intent, or rewrite a search query.
    """
    if not context.previous or not isinstance(context.previous.state, WorkingState):
        return ()
    if (
        context.previous.id != context.request.expected_head
        or context.previous.conversation_id != context.conversation_id
        or decision.scope != context.request.scope
    ):
        raise CoreConflict("withdrawal_view_scope")
    bind_owner = bind_owner or notes_owner or note_attribution
    visible = {}
    for group in context.history.candidates:
        for source in group.sources:
            if source.ref in visible and visible[source.ref] != source:
                raise CoreConflict("provenance_identity_conflict")
            visible[source.ref] = source
    latest = {(e.item.kind, e.item.key): e for e in context.previous.state.entries}
    query = terms(context.request.question)
    matches = []
    for (_, key), e in latest.items():
        if (
            e.item.kind not in {"entity", "constraint"}
            or e.active
            or e.change != "deactivated"
            or not within(e.scope, decision.scope)
        ):
            continue
        if any(v.key == key for v in decision.delta.put) or not query & terms(key):
            continue
        update = visible.get(e.changed_by)
        initial = visible.get(e.introduced_by)
        if (
            not update
            or not initial
            or any(
                s.acceptance.conversation_id != context.conversation_id
                or not within(s.request.scope, decision.scope)
                for s in (initial, update)
            )
        ):
            continue
        state = update.acceptance.state
        if not isinstance(state, WorkingState) or state.source != e.changed_by:
            continue
        delta = state.delta
        if (
            delta.topic_relation != "continue"
            or e.item.id not in delta.deactivate
            or any(e.item.id in v.replaces for v in delta.put)
            or not any(
                r.target == e.introduced_by and r.kind == "correction" and e.item.id in r.state_item_ids
                for r in delta.relations
            )
        ):
            continue
        if bind_owner:
            from citeweave.withdrawal_binding import matches as matches_subject

            others = [
                other.item.key
                for other in latest.values()
                if other.item.id != e.item.id
                and other.item.kind in {"entity", "constraint"}
                and within(other.scope, decision.scope)
            ]
            if not matches_subject(
                e,
                initial.request.question,
                update.request.question,
                context.request.question,
                [*others, *(v.key for v in decision.delta.put)],
                notes_owner=notes_owner,
                note_attribution=note_attribution,
                require_field=require_field,
            ):
                continue
        matches.append(Withdrawal(key, initial, update))
    if bind_owner and len(matches) != 1:
        return ()
    return tuple(matches)


def withdraw_and_switch(value, uses, context, payload, audit):
    """Documentary shift plus one unambiguous withdrawal of the only setting.

    The declared withdrawal already accounts for every active item. Encode
    the actual change as a continuation: otherwise a mere topic retirement
    would be restorable. Do not infer an edit or discard a second binding.
    """
    if (
        value.get("topic_relation") != "shift"
        or value.get("dependency") != "none"
        or len(uses) != 1
        or uses[0].use != "invalidate_target"
        or any(value.get(k) != [] for k in ("ambiguities", "facts", "references", "put", "corrections"))
        or not context.previous
        or not isinstance(context.previous.state, WorkingState)
        or len(payload.working_state) != 1
        or project_state(context.previous.state, context.request.scope) != payload.working_state
    ):
        return
    entry = payload.working_state[0]
    use = uses[0]
    if (
        not entry.active
        or entry.item.id != use.item_id
        or entry.item.kind not in ("entity", "constraint")
        or not within(entry.scope, context.request.scope)
        or value.get("relevant_sources") != [entry.introduced_by.model_dump(mode="json")]
    ):
        return
    phrase = use.mention.quote
    question = context.request.question
    quote_span(question, phrase, use.mention.occurrence)
    if question.count(phrase) != 1 or not question.replace(phrase, "").strip(" \n.,?!"):
        return
    # Confirm that the same explicit subject and attribute occur in the
    # operation, prior source and key. No switch for an unnamed setting.
    if len(terms(phrase) & terms(entry.item.key) & terms(entry.item.value)) < 2:
        return
    value["topic_relation"] = "continue"
    audit.append(
        dict(
            kind="document-shift-explicit-withdrawal",
            document="shift",
            state="continue",
            item_id=str(entry.item.id),
            effect="only explicit withdrawal, no inherited value",
        )
    )


def disambiguate_owners(value, context, payload, audit):
    """Explain an already selected source on a pure clarification only.

    A mention of a shared setting belonging to multiple active owners is
    evidence of ambiguity only. No mutation or inheritance is permitted.
    """
    from citeweave.interpretation_format import FormatAmbiguity

    if (
        value.get("dependency") != "unresolved"
        or value.get("topic_relation") != "continue"
        or "state_actions" in value
        or value.get("state_uses", []) != []
        or any(value.get(key) != [] for key in ("facts", "put", "corrections"))
        or not isinstance(value.get("ambiguities"), list)
        or len(value["ambiguities"]) != 1
        or not isinstance(value.get("references"), list)
        or len(value["references"]) > 1
        or context.previous is None
        or not isinstance(context.previous.state, WorkingState)
        or project_state(context.previous.state, context.request.scope) != payload.working_state
    ):
        return
    problem = FormatAmbiguity.model_validate(value["ambiguities"][0])
    phrase = problem.mention
    if (
        not phrase
        or problem.candidates
        or problem.reason not in ("multiple_candidates", "unresolved_reference")
    ):
        return
    for ref in value["references"]:
        link = FormatReference.model_validate(ref)
        if link.mention != phrase or link.candidates:
            return
    quote_span(context.request.question, phrase.quote, phrase.occurrence)
    owners = [e for e in payload.working_state if e.active and e.item.kind in ("constraint", "entity")]
    if len(owners) < 2 or len(owners) != len(payload.working_state):
        return
    source = owners[0].introduced_by
    if value.get("relevant_sources") != [source.model_dump(mode="json")] or any(
        e.introduced_by != source
        or e.item.kind != owners[0].item.kind
        or not within(e.scope, context.request.scope)
        for e in owners
    ):
        return
    shared = set.intersection(*(terms(e.item.key) for e in owners))
    # A plural can explain why we are asking a clarification. It can
    # never select an item, authorize inheritance or change a key.
    labels = shared | {term + "s" for term in shared if len(term) > 3 and not term.endswith("s")}
    if not (terms(phrase.quote) & labels) or len({frozenset(terms(e.item.key)) for e in owners}) != len(
        owners
    ):
        return
    candidates = [
        dict(
            kind=e.item.kind,
            value=e.item.value,
            origin=dict(type="state", source=source.model_dump(mode="json"), state_item_id=str(e.item.id)),
        )
        for e in owners
    ]
    empty_roles_implicit = "state_uses" not in value
    value["state_uses"] = []
    value["ambiguities"][0].update(reason="multiple_candidates", candidates=candidates)
    audit.append(
        dict(
            kind="shared-setting-ambiguous",
            empty_roles_implicit=empty_roles_implicit,
            ids=[str(e.item.id) for e in owners],
            effect="clarify only, no value selected",
        )
    )
