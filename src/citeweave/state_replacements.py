"""Opt-in explicit replacements of offered active state, using current literals.

One model operation proposes the existing correction and same-key fact write.
It is never inferred from prose or applied directly to state. All original
origin, scope, source-selection, ambiguity, reducer and Acceptance guards run.
"""

import json
from typing import Literal
from uuid import UUID

from citeweave.conversation_contract import CoreConflict, DurableDTO, SourceRef
from citeweave.interpretation_format import Mention, quote_span
from citeweave.state_actions import _unique_object
from citeweave.state_fact_writes import DeclaredFactWrite

REVISION = "explicit-grounded-state-replacement-v2"
CONTRACT = (
    "State action interface explicit-grounded-state-replacement-v2: state_actions is an explicit array, "
    "including [] for no action. Each offered active StateItem ID may appear at most once. "
    "retain/withdraw have only item_id, action, mention. To replace an existing setting, emit one "
    '{"item_id":"offered active ID","action":"replace",'
    '"mention":{"quote":"exact current correction instruction","occurrence":0},'
    '"replacement":{"quote":"exact current new setting substring","occurrence":0}}. '
    "The application derives the old kind/key and proposes a current-origin fact, withdrawal and "
    "same-key write replacing this ID. Never emit that replacement again in facts or put. "
    "corrections must be []; raw put.replaces must be empty. put remains for new explicitly requested "
    "settings or legally sourced restoration, with original fact indices. Keep independently needed "
    "facts/references/ambiguities unchanged. Select the target's actual introducing source in "
    "relevant_sources; the application never adds it. Do not inherit or retain the replaced value or "
    "its historical alias. Use retain for an unchanged setting. If the target owner, new setting or "
    "persistence intent is uncertain, clarify or make no write, rather than guess. An ordinary mention "
    "is not a replacement instruction. The exact target ID binds the new literal to its existing "
    "owner/property key; never invent a new owner or key. Both quotes must occur literally in the "
    "current question. For correction identity only, use dependency=none with the complete current "
    "turn_task; required is for actual still-valid inherited intent. All source/scope/semantic guards "
    "and atomic publication remain authoritative. This schema is application-validated, not a promise "
    "of provider-enforced structured output."
)


class ReplacementAction(DurableDTO):
    item_id: UUID
    action: Literal["replace"]
    mention: Mention
    replacement: Mention


def require_profile():
    from citeweave.settings import settings

    cfg = settings()
    if not (
        cfg.interpretation_contract == "relevance-v10"
        and cfg.interpretation_state_writes
        and cfg.interpretation_state_actions
        and cfg.interpretation_memory_lifecycle
    ):
        raise CoreConflict("state_replacements_requires_lifecycle_interfaces")


def offer_replacements(value, *, context=None, payload=None):
    require_profile()
    schema = value["output_schema"]["properties"]
    replacement = ReplacementAction.model_json_schema()
    replacement.pop("$defs", None)  # Reuse the unchanged shared Mention definition.
    ids = schema["state_actions"]["items"]["properties"]["item_id"].get("enum", [])
    if ids:
        replacement["properties"]["item_id"]["enum"] = ids
    schema["state_actions"]["items"] = {"oneOf": [schema["state_actions"]["items"], replacement]}
    schema["corrections"]["maxItems"] = 0
    required = value["output_schema"].setdefault("required", [])
    if "corrections" not in required:
        required.append("corrections")
    schema["put"]["items"]["properties"]["replaces"]["maxItems"] = 0
    value["state_action_contract"] = CONTRACT
    value["state_write_contract"] += (
        " In explicit-grounded-state-replacement-v2, the preceding put interface is only for direct "
        "writes; an existing-item replacement is declared entirely in one state_actions replace "
        "operation, without a duplicate replacement fact or put."
    )
    # Replace only the conflicting old instruction; do not append contradictory
    # instructions describing two replacement interfaces to the same model.
    lines = value["memory_lifecycle_contract"].splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("3. "))
    lines[index] = (
        "3. For a natural-language correction of an active setting, use exactly one state_actions "
        "replace operation with its offered ID, a literal current correction mention and literal "
        "new setting. Select its actual introducing source and continue with applicable provenance. "
        "The application derives the original key and proposed replacement fact/write. Do not also "
        "emit a correction, replacement fact or replacement put. If owner or replacement is unclear, "
        "clarify. A changed current question alone is not a correction."
    )
    value["memory_lifecycle_contract"] = "\n".join(lines)
    value["memory_lifecycle_revision"] = REVISION
    from citeweave.settings import settings

    if settings().interpretation_state_use_profile != "legacy-v1":
        from citeweave.state_use_contract import offer

        offer(value)
        if settings().interpretation_state_use_profile == "exclusive-return-v2":
            from citeweave.state_restoration import offer as offer_restoration

            if context is None or payload is None:
                raise CoreConflict("state_restoration_context_required")
            offer_restoration(value, context, payload)


def expand_replacements(raw, *, context, payload, original_raw, audit):
    require_profile()
    try:
        json.loads(original_raw, object_pairs_hook=_unique_object)
        from citeweave.settings import settings

        exclusive = settings().interpretation_state_use_profile != "legacy-v1"
        if exclusive:
            from citeweave.state_use_contract import decode

            raw = decode(raw, context=context, payload=payload, audit=audit)
        value = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(value, dict):
            raise CoreConflict("state_replacements_schema")
        actions = value.get("state_actions")
        # Without a new operation, preserve the exact old wire and all old
        # admission rules, including its narrow independent-empty fallback.
        if not isinstance(actions, list) or not any(
            isinstance(a, dict) and a.get("action") == "replace" for a in actions
        ):
            return raw
        if value.get("corrections") != []:
            raise CoreConflict("state_replacements_exclusive_correction_interface")
        facts, writes, actions = (value.get(k) for k in ("facts", "put", "state_actions"))
        if not all(isinstance(v, list) for v in (facts, writes, actions)):
            raise CoreConflict("state_replacements_explicit_controls")
        for write in writes:
            parsed = DeclaredFactWrite.model_validate(write)
            if parsed.replaces or parsed.fact_index >= len(facts):
                raise CoreConflict("state_replacements_original_write_namespace")
        # Identity uniqueness includes retain/withdraw. The existing decoder
        # validates their complete schemas and authoritative projection next.
        ids = [UUID(a["item_id"]) for a in actions]
        if len(ids) != len(set(ids)):
            raise CoreConflict("state_replacements_duplicate_identity")
        entries = {entry.item.id: entry for entry in payload.working_state}
        chosen = {SourceRef.model_validate(s) for s in value["relevant_sources"]}
        converted = []
        for action in actions:
            if action.get("action") != "replace":
                converted.append(action)
                continue
            selected = ReplacementAction.model_validate(action)
            entry = entries.get(selected.item_id)
            if entry is None or not entry.active or entry.item.kind not in {"entity", "topic", "constraint"}:
                raise CoreConflict("state_replacements_unavailable_target")
            if entry.introduced_by not in chosen:
                raise CoreConflict("state_replacements_source_not_selected")
            quote_span(context.request.question, selected.mention.quote, selected.mention.occurrence)
            quote_span(context.request.question, selected.replacement.quote, selected.replacement.occurrence)
            index = len(facts)
            facts.append(
                dict(
                    kind=entry.item.kind,
                    value=selected.replacement.quote,
                    origin=dict(type="current", occurrence=selected.replacement.occurrence),
                )
            )
            writes.append(dict(fact_index=index, key=entry.item.key, replaces=[str(entry.item.id)]))
            converted.append(
                dict(item_id=str(selected.item_id), action="withdraw", mention=selected.mention.model_dump())
            )
            audit.append(
                dict(
                    kind=REVISION,
                    operation=selected.model_dump(mode="json"),
                    derived_key=entry.item.key,
                    derived_kind=entry.item.kind,
                    introducing_source=entry.introduced_by.model_dump(mode="json"),
                    derived_fact_index=index,
                    effect="draft_only_original_core_and_acceptance_still_required",
                    original_model_reply_preserved=True,
                )
            )
        value["state_actions"] = converted
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except CoreConflict:
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CoreConflict("state_replacements_schema") from exc
