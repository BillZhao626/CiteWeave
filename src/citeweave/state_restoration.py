"""Offer source-bound retired identities; the existing core proves eligibility.

This is an explicit, default-off wire operation. It never recovers facts from
question prose or resurrects a corrected value by changing the source guards.
"""

from typing import Literal
from uuid import UUID, uuid5

from citeweave.conversation_contract import CoreConflict, DurableDTO, StateValue, WorkingState
from citeweave.conversation_history import MAX_PROJECTION, within
from citeweave.conversation_interpretation import (
    IntentFact,
    InterpretationDraft,
    RetrievalRewrite,
    _state_kind,
    interpret,
)
from citeweave.history_fact_selection import fact_catalogue
from citeweave.interpretation_format import FormatFact, Mention

REVISION = "exclusive-state-return-v2"
CONTRACT = (
    "restore_value uses an offered retired StateItem identity, not an active target. "
    "Declare {item_id, use:'restore_value', mention:{quote,occurrence}} only when the user "
    "returns to a still-valid previously requested setting. Select its actual introducing "
    "source in relevant_sources, topic_relation=return and dependency=required. The application "
    "proposes exactly its offered historical fact and ORIGINAL key; do not duplicate it in "
    "facts or put. This does not alter the old inactive item or imply that a withdrawn, "
    "superseded or differently scoped value is valid. No eligible identity means no restore. "
    "Do not guess among conflicting owners/values; preserve ambiguity and clarify. Direct "
    "put is for new current settings and independently legal facts, not an alternate key "
    "for an offered retired setting. New active-item inheritance/replacement/invalidation "
    "keeps the exclusive-v1 contract. Normal source, return, rewrite, reducer and Acceptance "
    "validation all still apply; a catalogue entry is capability, not a relevance decision."
)


class RestorationUse(DurableDTO):
    item_id: UUID
    use: Literal["restore_value"]
    mention: Mention


def binding_key(entry):
    return entry.item.kind, "topic" if entry.item.kind == "topic" else entry.item.key


def reject_obsolete_aliases(value, context):
    """Reject declared old factual inheritance; never remove it to rescue output."""
    if context.previous is None or not isinstance(context.previous.state, WorkingState):
        return
    entries = context.previous.state.entries
    latest = {binding_key(e): e for e in entries}
    facts = list(value.get("facts", []))
    for name in ("references", "ambiguities"):
        facts.extend(f for group in value.get(name, []) for f in group.get("candidates", []))
    for proposed in facts:
        fact = FormatFact.model_validate(proposed)
        if fact.origin.type != "history":
            continue
        if any(
            (e.item.kind, e.item.value, e.introduced_by)
            == (_state_kind(fact.kind), fact.value, fact.origin.source)
            and latest[binding_key(e)].item.id != e.item.id
            for e in entries
        ):
            raise CoreConflict("state_restoration_obsolete_fact_alias")


def restoration_candidates(context, payload, *, withheld=None):
    """No new authority: prove each exact typed fact with the unchanged interpreter."""
    if context.previous is None or not isinstance(context.previous.state, WorkingState):
        return {}
    if any(e.active and e.item.kind == "ambiguity" for e in payload.working_state):
        return {}
    catalogue = fact_catalogue(payload)
    output = {}
    active_keys = {(e.item.kind, e.item.key) for e in payload.working_state if e.active}
    # Reducer entries retain append-only effective order. After a restored
    # copy is corrected/withdrawn, its older aliases must remain unavailable.
    latest = {binding_key(e): e for e in context.previous.state.entries}
    for entry in latest.values():
        if (
            entry.active
            or entry.item.kind not in {"topic", "entity", "constraint"}
            or not within(entry.scope, context.request.scope)
            or (entry.item.kind, entry.item.key) in active_keys
        ):
            continue
        fact = dict(
            kind=entry.item.kind,
            value=entry.item.value,
            origin=dict(type="history", source=entry.introduced_by.model_dump(mode="json")),
        )
        if fact not in catalogue:
            continue
        # Candidate construction is not a model source selection. The actual
        # declaration must independently select sources before decoding. This
        # bounded closure also proves the provenance needed to retire unrelated
        # active items on a return; it never becomes the actual source choice.
        probe = context.model_copy(
            update={"history": context.history.model_copy(update={"selected": context.history.candidates})}
        )
        draft = InterpretationDraft(
            topic_relation="return",
            dependency="required",
            facts=(IntentFact(kind=entry.item.kind, value=entry.item.value, source=entry.introduced_by),),
            put=(
                StateValue(
                    id=uuid5(context.turn_id, "restoration-proof:" + str(entry.item.id)),
                    kind=entry.item.kind,
                    key=entry.item.key,
                    value=entry.item.value,
                ),
            ),
            rewrite=RetrievalRewrite(
                text=context.request.question + "\n" + entry.item.value,
                scope=context.request.scope,
                retained=context.required,
            ),
        )
        try:
            interpret(probe, draft=draft)
        except CoreConflict as exc:
            if str(exc) != "interpretation_source_superseded":
                raise
            # A withdrawn/superseded source is ineligible. Other core failures
            # propagate instead of being disguised as an empty catalogue.
            continue
        output[entry.item.id] = (entry, fact)
        if len(output) > MAX_PROJECTION:
            raise CoreConflict("state_restoration_catalogue_cap")
    from citeweave.settings import settings

    if (
        settings().turn_require_revision
        and settings().turn_memory == "lifecycle-v4"
        and len(output) == 1
        and not payload.working_state
    ):
        from citeweave.revision_proof import lacks_revision

        entry, _ = next(iter(output.values()))
        if lacks_revision(context, entry):
            if withheld is not None:
                withheld.append(entry.item.id)
            return {}
    return output


def offer(value, context, payload):
    withheld = []
    candidates = restoration_candidates(context, payload, withheld=withheld)
    if withheld:
        value["unverified_revision"] = (
            "The user asks for a revised setting, but the sole historical candidate has no proven accepted "
            "replacement. The earlier value cannot stand in for a revision. Ask for clarification using "
            "dependency=unresolved, a current ambiguity mention with no candidates, topic_relation=continue, "
            "and empty relevant_sources, references, facts, state_uses, put, corrections and navigation_queries."
        )
    schema = RestorationUse.model_json_schema()
    schema.pop("$defs", None)
    schema["properties"]["item_id"]["enum"] = [str(i) for i in candidates]
    uses = value["output_schema"]["properties"]["state_uses"]
    uses["items"]["oneOf"].append(schema)
    uses["maxItems"] += len(candidates)
    value["state_restoration_catalogue"] = [
        dict(
            item_id=str(entry.item.id),
            original_key=entry.item.key,
            fact=fact,
            retired_by=entry.changed_by.model_dump(mode="json") if entry.changed_by else None,
        )
        for entry, fact in candidates.values()
    ]
    # Source signals establish what was said, not that the old setting remains
    # current. Expose effective lifecycle status before the model chooses facts.
    # No provider output, selected source or authoritative state is repaired.
    entries = (
        context.previous.state.entries
        if context.previous and isinstance(context.previous.state, WorkingState)
        else ()
    )
    latest = {binding_key(e): e for e in entries if within(e.scope, context.request.scope)}
    visible = {s.ref: s for group in context.history.candidates for s in group.sources}
    statuses = []
    blocked = []
    for entry in latest.values():
        if entry.item.kind not in {"topic", "entity", "constraint"}:
            continue
        change = visible.get(entry.changed_by)
        status = (
            "ACTIVE"
            if entry.active
            else "RETIRED_RESTORABLE"
            if entry.item.id in candidates
            else "INACTIVE_NOT_RESTORABLE"
        )
        statuses.append(
            dict(
                item_id=str(entry.item.id),
                key=entry.item.key,
                status=status,
                value=entry.item.value,
                introduced_by=entry.introduced_by.model_dump(mode="json"),
                changed_by=entry.changed_by.model_dump(mode="json") if entry.changed_by else None,
                change_relation=change.acceptance.state.delta.topic_relation
                if change and isinstance(change.acceptance.state, WorkingState)
                else None,
            )
        )
    if len(statuses) > MAX_PROJECTION:
        raise CoreConflict("state_lifecycle_status_cap")
    for fact in value["history_fact_catalogue"]:
        if fact["origin"]["type"] != "history":
            continue
        if any(
            (e.item.kind, e.item.value, e.introduced_by.model_dump(mode="json"))
            == (fact["kind"], fact["value"], fact["origin"]["source"])
            and (latest[binding_key(e)].item.id != e.item.id or not e.active and e.item.id not in candidates)
            for e in entries
            if within(e.scope, context.request.scope)
        ):
            blocked.append(fact)
    value["unavailable_historical_state_facts"] = blocked
    value["history_fact_catalogue"] = [f for f in value["history_fact_catalogue"] if f not in blocked]
    from citeweave.settings import settings

    if settings().turn_memory != "off":
        from citeweave.turn_memory import restoration_channels

        restoration_channels(value, candidates, visible)
        if settings().turn_memory == "lifecycle-v4" and payload.working_state:
            value["transition_effects"] = dict(
                shift="Ends ALL active settings in this scope for a different topic. A requested withdrawal or replacement takes precedence over a second, separate documentary question: choose continue and declare the exact target. A documentary shift accompanying a sole complete explicit withdrawal is represented as continue for the state change.",
                keep="On the same subject use continue. A hypothetical or comparison is not permission to retire, change or replace a saved choice. Keep hypothetical values out of put.",
                ambiguity="When several objects fit and none is specified, declare only a clarification. Use actual candidates for the ambiguous mention. Never choose by recency alone.",
                binding="An inherit_value entry already binds its exact mention. Do not add an empty reference for a resolved mention.",
            )
            owners = [
                e.item.key
                for e in payload.working_state
                if e.active and e.item.kind in ("constraint", "entity")
            ]
            if len(owners) > 1:
                value["owner_choice_contract"] = dict(
                    active_keys=owners,
                    clarification=(
                        "A request to ask which object before editing is itself an unresolved task. "
                        "Keep topic_relation=continue, dependency=unresolved. "
                        "Declare the current ambiguous quote in ambiguities, with its offered candidates "
                        "and their relevant_sources. Return state_uses=[], put=[], corrections=[], facts=[], "
                        "navigation_queries=[]. No historical value is chosen. Do not switch topics."
                    ),
                    explicit=(
                        "If an owner is explicitly named, match the complete name before considering recency. "
                        "Choose only the requested object. An unrelated documentary question may still shift."
                    ),
                )
    value["output_schema"]["$defs"]["FormatFact"]["allOf"] = [
        {
            "anyOf": [
                {"properties": {"origin": {"properties": {"type": {"const": "current"}}}}},
                *[
                    {"properties": {key: {"const": fact[key]} for key in ("kind", "value", "origin")}}
                    for fact in value["history_fact_catalogue"]
                ],
            ]
        }
    ]
    value["effective_state_status"] = dict(
        authority="accepted_conversation_state_not_documentary_evidence",
        bindings=statuses,
        active_ids=[str(e.item.id) for e in payload.working_state if e.active],
        restoration_ids=[str(i) for i in candidates],
    )
    value["state_lifecycle_status_contract"] = (
        "Historical signals and original questions are audit records, not proof an old value is current. "
        "effective_state_status reports the latest accepted identity for each scoped key. "
        "INACTIVE_NOT_RESTORABLE may not be inherited, restored or withdrawn again; its old value is not a current constraint. "
        "A question about the outcome of a previous withdrawal is not a new withdrawal instruction. "
        "When both active_ids and restoration_ids are empty, state_uses MUST be []. "
        "For a self-contained documentary question or reporting the absence of an active override, use the complete current turn_task, dependency=none and no historical facts/source choices. "
        "Never import unavailable_historical_state_facts through references, ambiguities or another origin. "
        "Do not infer operational outcomes or execution approval from this contextual state. All existing guards still reject invalid declarations."
    )
    value["state_restoration_contract"] = CONTRACT
    value["state_action_contract"] += " " + CONTRACT
    value["state_write_contract"] += (
        " Offered retired settings require restore_value; never invent a replacement key in direct put."
    )
    value["state_use_roles"]["factual_restoration"] = ["restore_value"]
    value["memory_lifecycle_revision"] = REVISION
    lines = value["memory_lifecycle_contract"].splitlines()
    lines = ["5. " + CONTRACT if line.startswith("5. ") else line for line in lines]
    value["memory_lifecycle_contract"] = "\n".join(lines)
