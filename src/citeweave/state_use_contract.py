"""One declared role per active state; identity use never implies inheritance.

This versioned wire is decoded only when explicitly enabled. Old outputs are
never guessed into it. The unchanged state-action/replacement/core validators
remain responsible for source, scope, conflicts, reduction and Acceptance.
"""

import json
from typing import Literal
from uuid import UUID

from citeweave.conversation_contract import CoreConflict, DurableDTO, SourceRef
from citeweave.conversation_interpretation import _state_kind
from citeweave.interpretation_format import FormatFact, Mention, quote_span
from citeweave.state_actions import _unique_object
from citeweave.state_fact_writes import DeclaredFactWrite

REVISION = "exclusive-state-use-v1"
CONTRACT = """State-use contract exclusive-state-use-v1. Declare state_uses explicitly, including []. For each offered active StateItem ID choose at most ONE role:
- inherit_value: {item_id, use:"inherit_value", mention:{quote,occurrence}}. This selects the unchanged old value as contextual intent for this question. The application supplies its exact value/kind/source. Use dependency=required when actually relying on it; it may then appear in the conservative retrieval query.
- replace_target: {item_id, use:"replace_target", mention:{quote,occurrence}, replacement:{quote,occurrence}}. The old ID is ONLY the identity/precondition of the update. Its old value is NOT inherited. replacement must be the exact new setting from the CURRENT question. The existing kind/key are retained, a new current fact/write is proposed, and the old item becomes superseded only after normal Acceptance. Use dependency=none if no other still-valid fact is inherited.
- invalidate_target: {item_id, use:"invalidate_target", mention:{quote,occurrence}}. The old ID is ONLY a withdrawal target. It is not an inherited fact and there is no replacement write. Invalidation occurs only on Acceptance; later questions cannot treat the old value as current.
The roles are mutually exclusive, including across synonymous or translated mentions. Select each referenced item's actual introducing source in relevant_sources: selecting that source proves which item is being operated on; it does NOT require copying its old fact or dependency=required. Identity lookup is not factual inheritance. New persistence still requires the user's intent; do not store ordinary questions, examples, hypothetical settings or quoted requests.
Direct facts contains current-origin facts and independently legal historical facts only. Do NOT copy an active state's value into facts under a state or historical alias; use inherit_value for direct state inheritance. Reference/ambiguity candidates retain their original candidate semantics; they never turn a replaced value into valid inheritance. If the owner or value is unresolved, preserve the ambiguity and clarify, rather than choose a target. A replaced/invalidated value may not also appear as an inherited fact anywhere, even with a different origin or translated wording. The application rejects conflicts; it never drops a fact to rescue the reply.
There is no state_actions field in this wire. corrections must be [], and direct put.replaces must be empty. Do not duplicate a replace_target in facts or put. Direct put indices address only the model's original facts, never application-materialized facts. All mentions and replacements are exact current substrings. Current scope, source selection, active projection, reducer and immutable Acceptance remain authoritative. Schema is validated by the application, not assumed to be provider-enforced."""


class ExistingUse(DurableDTO):
    item_id: UUID
    use: Literal["inherit_value", "invalidate_target"]
    mention: Mention


class ReplacementUse(DurableDTO):
    item_id: UUID
    use: Literal["replace_target"]
    mention: Mention
    replacement: Mention


def offer(value):
    properties = value["output_schema"]["properties"]
    old = properties.pop("state_actions")
    ids = [
        entry["item"]["id"]
        for entry in value["candidate_history"]["working_state"]
        if entry["active"] and entry["item"]["kind"] in {"topic", "entity", "constraint"}
    ]
    choices = []
    for model in (ExistingUse, ReplacementUse):
        schema = model.model_json_schema()
        schema.pop("$defs", None)
        if ids:
            schema["properties"]["item_id"]["enum"] = ids
        choices.append(schema)
    properties["state_uses"] = dict(type="array", items=dict(oneOf=choices), maxItems=old["maxItems"])
    properties["facts"]["items"] = {
        "allOf": [
            properties["facts"]["items"],
            {"properties": {"origin": {"properties": {"type": {"enum": ["current", "history"]}}}}},
        ]
    }
    required = value["output_schema"]["required"]
    required[required.index("state_actions")] = "state_uses"
    value["state_action_contract"] = CONTRACT
    value["state_write_contract"] = (
        "Direct put writes reference the original facts array and keep the existing declaration/origin rules. "
        "For active state inheritance or changes use only state_uses. An identity target is not a contextual "
        "fact. Application-materialized state-use facts never authorize an extra model fact index."
    )
    lines = value["memory_lifecycle_contract"].splitlines()
    for n, line in enumerate(lines):
        if line.startswith("3. "):
            lines[n] = (
                "3. Correct an active setting with one state_uses replace_target and exact new current literal. Select its introducing source as identity proof; do not inherit its old value. If no other still-valid intent is inherited, dependency=none. No duplicate correction, fact or replacement put."
            )
        elif line.startswith("4. "):
            lines[n] = (
                "4. Withdraw an active setting with one state_uses invalidate_target. Select the introducing source as identity proof and never inherit/recreate the invalidated value. Ambiguous ownership or conflicting settings requires clarification."
            )
        elif line.startswith("6. "):
            lines[n] = (
                "6. State-target identity, factual inheritance and new current settings have distinct authority. Use inherit_value only for actual inheritance; replace_target/invalidate_target do not confer it. Never combine these roles for one ID. Source/scope/current-literal/ambiguity/reducer/Acceptance checks remain unchanged."
            )
    value["memory_lifecycle_contract"] = "\n".join(lines)
    value["memory_lifecycle_revision"] = REVISION
    value["state_use_roles"] = dict(
        identity_only=["replace_target", "invalidate_target"],
        factual_inheritance=["inherit_value"],
        transition_precondition="offered active ID in this scope, with its explicitly selected introducing source",
        state_change_authority="successful normal Acceptance only",
    )


def decode(raw, *, payload, audit, context=None):
    from citeweave.settings import settings

    restoration = settings().interpretation_state_use_profile == "exclusive-return-v2"
    restorables = {}
    withheld = []
    if restoration:
        from citeweave.state_restoration import RestorationUse, restoration_candidates

        if context is None:
            raise CoreConflict("state_restoration_context_required")
        restorables = restoration_candidates(context, payload, withheld=withheld)
    value = json.loads(raw, object_pairs_hook=_unique_object)
    if withheld and (
        not isinstance(value, dict)
        or value.get("dependency") != "unresolved"
        or not value.get("ambiguities")
        or any(
            value.get(k)
            for k in ("facts", "put", "state_uses", "references", "relevant_sources", "corrections")
        )
    ):
        raise CoreConflict("state_return_unproven_revision")
    if restoration and (settings().turn_memory != "off" or settings().turn_empty_roles):
        from citeweave.turn_memory import independent_empty

        independent_empty(value, context, payload, audit, allow_writes=settings().turn_memory != "off")
        if settings().turn_memory == "lifecycle-v4" and isinstance(value, dict):
            from citeweave.turn_memory import disambiguate_owners

            disambiguate_owners(value, context, payload, audit)
    if (
        not isinstance(value, dict)
        or "state_actions" in value
        or not isinstance(value.get("state_uses"), list)
    ):
        raise CoreConflict("state_use_explicit_versioned_interface")
    if restoration:
        from citeweave.state_restoration import reject_obsolete_aliases

        reject_obsolete_aliases(value, context)
    uses = []
    for proposed in value["state_uses"]:
        if not isinstance(proposed, dict):
            raise CoreConflict("state_use_schema")
        model = (
            RestorationUse
            if restoration and proposed.get("use") == "restore_value"
            else ReplacementUse
            if proposed.get("use") == "replace_target"
            else ExistingUse
        )
        uses.append(model.model_validate(proposed))
    if len({u.item_id for u in uses}) != len(uses):
        raise CoreConflict("state_use_conflicting_roles")
    if value.get("corrections") != []:
        raise CoreConflict("state_use_exclusive_correction_interface")
    entries = {entry.item.id: entry for entry in payload.working_state if entry.active}
    sources = {SourceRef.model_validate(source) for source in value["relevant_sources"]}
    for use in uses:
        entry = (
            restorables.get(use.item_id, (None, None))[0]
            if use.use == "restore_value"
            else entries.get(use.item_id)
        )
        if entry is None or entry.item.kind not in {"topic", "entity", "constraint"}:
            raise CoreConflict("state_use_unavailable_target")
        if entry.introduced_by not in sources:
            raise CoreConflict("state_use_source_not_selected")
    facts = value.get("facts")
    writes = value.get("put")
    if not isinstance(facts, list) or not isinstance(writes, list):
        raise CoreConflict("state_use_explicit_fact_write_controls")
    for raw_write in writes:
        write = DeclaredFactWrite.model_validate(raw_write)
        if write.replaces or write.fact_index >= len(facts):
            raise CoreConflict("state_use_direct_write_namespace")
        if restoration and any(facts[write.fact_index] == fact for _, fact in restorables.values()):
            raise CoreConflict("state_restoration_explicit_identity_required")
    for proposed in facts:
        fact = FormatFact.model_validate(proposed)
        if fact.origin.type == "state" or (
            fact.origin.type == "history"
            and any(
                (entry.item.kind, entry.item.value, entry.introduced_by)
                == (_state_kind(fact.kind), fact.value, fact.origin.source)
                for entry in entries.values()
            )
        ):
            raise CoreConflict("state_use_direct_state_fact_forbidden")
    if restoration and settings().turn_replacement_binding and any(u.use == "replace_target" for u in uses):
        from citeweave.replacement_binding import bind

        uses = bind(value, uses, context, payload, entries, audit)
    if restoration and settings().turn_memory != "off":
        from citeweave.turn_memory import link_existing

        link_existing(
            value,
            uses,
            context,
            payload,
            audit,
            same_mention=settings().turn_memory == "lifecycle-v4",
            correction_link=settings().turn_recent_correction,
            same_predicate=settings().turn_same_predicate and settings().turn_memory == "lifecycle-v4",
            binary=settings().turn_binary_reference and settings().turn_memory == "lifecycle-v4",
        )
    if restoration and settings().turn_memory == "lifecycle-v4":
        from citeweave.turn_memory import withdraw_and_switch

        withdraw_and_switch(value, uses, context, payload, audit)
    actions = []
    for use in uses:
        if use.use == "restore_value":
            if value.get("topic_relation") != "return" or value.get("dependency") != "required":
                raise CoreConflict("state_restoration_requires_declared_return")
            entry, fact = restorables[use.item_id]
            quote_span(context.request.question, use.mention.quote, use.mention.occurrence)
            if fact in facts:
                raise CoreConflict("state_restoration_duplicate_fact")
            index = len(facts)
            facts.append(fact)
            writes.append(dict(fact_index=index, key=entry.item.key, replaces=[]))
            audit.append(
                dict(
                    kind="explicit-source-key-restoration-v1",
                    operation=use.model_dump(mode="json"),
                    original_key=entry.item.key,
                    fact=fact,
                    effect="draft_only_original_core_and_acceptance_still_required",
                )
            )
            continue
        action = use.model_dump(mode="json", exclude={"use"})
        action["action"] = {
            "inherit_value": "retain",
            "replace_target": "replace",
            "invalidate_target": "withdraw",
        }[use.use]
        actions.append(action)
    # This is a declared new wire, not a repair of a legacy response. Existing
    # facts, source choices and dependency are never removed or changed. Only
    # an explicit restore operation appends its proved historical fact/write.
    del value["state_uses"]
    value["state_actions"] = actions
    if uses:
        audit.append(
            dict(
                kind=REVISION,
                declared_state_uses=[u.model_dump(mode="json") for u in uses],
                effect="explicit_role_decode_not_fact_removal",
                facts_unchanged=not any(u.use == "restore_value" for u in uses),
                sources_unchanged=True,
                dependency_unchanged=True,
            )
        )
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
