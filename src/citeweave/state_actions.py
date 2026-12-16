"""Explicit, opt-in selection or withdrawal of existing conversation-state IDs.

This is a wire representation, not an intent resolver or a state transition.
The original reply remains the audit authority. All resolved facts/corrections
must still pass relevance, provenance, scope, ambiguity and core state guards.
"""

import json
from typing import Literal
from uuid import UUID

from citeweave.conversation_contract import CoreConflict, DurableDTO, WorkingState
from citeweave.conversation_history import project_state, within
from citeweave.interpretation_format import FormatAmbiguity, FormatCorrection, FormatFact, Mention, quote_span

REVISION = "existing-state-actions-v1"
CONTRACT = (
    "Existing-state action interface existing-state-actions-v1: state_actions is an explicit array, "
    "including [] when no action is needed. Each offered active StateItem ID may appear at most once: "
    '{"item_id":"offered StateItem ID","action":"retain" or "withdraw",'
    '"mention":{"quote":"exact current question substring","occurrence":0}}. '
    "retain selects this exact existing contextual fact; withdraw proposes its explicit current "
    "correction. The application derives kind, value and introducing source from that identity. "
    "Never supply those fields in an action. Existing legal state-origin facts remain valid; retain "
    "may name the same exact fact, and unchanged core identity validation and deduplication still run. "
    "For a withdrawal use withdraw. An identical legacy correction of the same ID and exact mention "
    "is validated and applied once with a separate application receipt; other overlaps are rejected. Do not "
    "retain a withdrawn fact in facts, reference candidates or ambiguity candidates, including "
    "history-origin or current-origin aliases. Conflicting declarations are rejected, never removed. "
    "facts still contains legal current facts and independently verified historical typed signals; "
    "a historical constraint without a StateItem ID must not be invented as an action. references "
    "and ambiguities keep their actual candidate sets; [] does not select a candidate, retire "
    "ambiguity, or change return. Keep topic_relation, dependency, relevant_sources, turn_task and "
    "navigation explicit under their original rules. Select every source genuinely used by facts "
    "or corrections; the application never adds a source choice. An action is not evidence or "
    "permission to bypass those rules. put.fact_index indexes only this reply's original facts, "
    "never a fact subsequently materialized from retain."
)


class StateAction(DurableDTO):
    item_id: UUID
    action: Literal["retain", "withdraw"]
    mention: Mention


def offer_state_actions(value):
    """Call only for the explicit feature; legacy schema/messages stay untouched."""
    entries = value["candidate_history"]["working_state"]
    ids = [
        entry["item"]["id"]
        for entry in entries
        if entry["active"] and entry["item"]["kind"] in {"topic", "entity", "constraint"}
    ]
    schema = StateAction.model_json_schema()
    # Mention already belongs to the shared wire definitions. Do not embed a
    # second local $defs whose references resolve against the wrong root.
    schema.pop("$defs", None)
    if ids:
        schema["properties"]["item_id"]["enum"] = ids
    value["output_schema"]["properties"]["state_actions"] = dict(
        type="array", items=schema, maxItems=len(ids)
    )
    value["output_schema"].setdefault("required", []).append("state_actions")
    value["state_action_contract"] = CONTRACT


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise CoreConflict("interpretation_state_actions_duplicate_key")
        value[key] = item
    return value


def _all_facts(value):
    facts = [FormatFact.model_validate(f) for f in value.get("facts", [])]
    for field in ("references", "ambiguities"):
        entries = value.get(field, [])
        if not isinstance(entries, list):
            raise CoreConflict("interpretation_state_actions_schema")
        for entry in entries:
            facts.extend(FormatFact.model_validate(f) for f in entry.get("candidates", []))
    return facts


def _binding_conflicts(fact, entry):
    origin = fact.origin
    kind = fact.kind if fact.kind in {"topic", "entity"} else "constraint"
    if origin.type == "state" and origin.state_item_id == entry.item.id:
        return True
    if (kind, fact.value) != (entry.item.kind, entry.item.value):
        return False
    # A current declaration cannot resurrect the very same withdrawn value.
    # Other history sources remain independent; the unchanged core decides
    # whether they are legally usable. No string or entity NLP is performed.
    return origin.type == "current" or origin.source == entry.introduced_by


def materialize_state_actions(
    raw, *, context, payload, enabled=False, original_raw=None, audit=None, bind_reads=False
):
    """Resolve offered identities before declared-fact writes and core decoding.

    Run after optional fact-ID expansion so legacy alias conflicts are visible.
    This helper appends facts; it never removes facts, reference/ambiguity
    candidates, corrections or selected sources to make an invalid reply pass.
    A disabled call returns the exact input without parsing or extra guards.
    """
    if not enabled:
        return raw
    try:
        # The optional preceding fact-ID decoder reserializes JSON. Inspect the
        # original reply too, so that this cannot erase duplicate-key evidence.
        if original_raw is not None:
            json.loads(original_raw, object_pairs_hook=_unique_object)
        value = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(value, dict):
            raise CoreConflict("interpretation_state_actions_schema")
        if "state_actions" not in value:
            # The legacy wire has no action container. Admit that omission only
            # for an explicit independent shift with the complete current intent
            # and every fact/action control explicitly empty. Candidate-free
            # ambiguities may remain: the unchanged core must still clarify
            # them. Never infer an identity or resolve a contextual choice here.
            if not (
                value.get("topic_relation") == "shift"
                and value.get("dependency") == "none"
                and all(
                    value.get(field) == []
                    for field in (
                        "relevant_sources",
                        "facts",
                        "references",
                        "put",
                        "corrections",
                    )
                )
            ):
                raise CoreConflict("interpretation_state_actions_schema")
            if not isinstance(value.get("ambiguities"), list):
                raise CoreConflict("interpretation_state_actions_schema")
            ambiguities = tuple(FormatAmbiguity.model_validate(a) for a in value["ambiguities"])
            if any(a.candidates for a in ambiguities):
                raise CoreConflict("interpretation_state_actions_schema")
            task = FormatFact.model_validate(value.get("turn_task"))
            if (
                task.kind != "task"
                or task.value != context.request.question
                or task.origin.type != "current"
                or task.origin.occurrence != 0
            ):
                raise CoreConflict("interpretation_state_actions_schema")
            value["state_actions"] = []
            if audit is not None:
                audit.append(
                    dict(
                        kind=(
                            "candidate_free_empty_state_actions"
                            if ambiguities
                            else "independent_empty_state_actions"
                        ),
                        effect="no_action_identity_or_fact_added",
                        explicit_controls_empty=True,
                        complete_current_intent_preserved=True,
                        **(dict(ambiguities_preserved=len(ambiguities)) if ambiguities else {}),
                    )
                )
        if not isinstance(value["state_actions"], list):
            raise CoreConflict("interpretation_state_actions_schema")
        actions = tuple(StateAction.model_validate(a) for a in value["state_actions"])
        if len({a.item_id for a in actions}) != len(actions):
            raise CoreConflict("interpretation_state_actions_duplicate_identity")
        facts = value.get("facts", [])
        if not isinstance(facts, list):
            raise CoreConflict("interpretation_state_actions_schema")
        original = [FormatFact.model_validate(f) for f in facts]
        bindings = _all_facts(value)
        corrections = tuple(FormatCorrection.model_validate(c) for c in value.get("corrections", []))
        correction_ids = {c.item_id for c in corrections}
        if len(correction_ids) != len(corrections):
            raise CoreConflict("interpretation_state_actions_duplicate_correction")
        correction_by_id = {c.item_id: c for c in corrections}
        identical_withdrawals = set()
        for action in actions:
            previous = correction_by_id.get(action.item_id)
            if previous is None:
                continue
            if action.action != "withdraw" or previous.mention != action.mention:
                raise CoreConflict("interpretation_state_actions_legacy_correction_conflict")
            identical_withdrawals.add(action.item_id)
            if audit is not None:
                audit.append(
                    dict(
                        kind="identical_withdrawal_representations",
                        item_id=str(action.item_id),
                        mention=action.mention.model_dump(mode="json"),
                        original_correction_preserved=True,
                        effect="existing_correction_applied_once",
                    )
                )
        # Append-only expansion must not legalize an index that was outside the
        # model's original facts. UUID StateValue writes are left for their own
        # contract, when that independent legacy interface is enabled.
        for write in value.get("put", []):
            if isinstance(write, dict) and "fact_index" in write:
                index = write["fact_index"]
                if type(index) is not int or not 0 <= index < len(original):
                    raise CoreConflict("interpretation_state_actions_put_index")
        if not actions:
            del value["state_actions"]
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if (
            context.previous is None
            or not isinstance(context.previous.state, WorkingState)
            or payload.working_state != context.history.state_projection
            or project_state(context.previous.state, context.request.scope) != payload.working_state
        ):
            raise CoreConflict("interpretation_state_actions_projection")
        entries = {e.item.id: e for e in payload.working_state}
        if len(entries) != len(payload.working_state):
            raise CoreConflict("interpretation_state_actions_projection")
        sources = {s.source for g in payload.groups for s in g.sources}
        spans = []
        for action in actions:
            entry = entries.get(action.item_id)
            if (
                entry is None
                or not entry.active
                or entry.item.kind not in {"topic", "entity", "constraint"}
                or entry.introduced_by not in sources
                or not within(entry.scope, context.request.scope)
            ):
                raise CoreConflict("interpretation_state_actions_unavailable")
            spans.append(
                quote_span(context.request.question, action.mention.quote, action.mention.occurrence)
            )
        withdrawn = correction_ids | {a.item_id for a in actions if a.action == "withdraw"}
        if any(
            _binding_conflicts(fact, entries[item_id])
            for fact in bindings
            for item_id in withdrawn & entries.keys()
        ):
            raise CoreConflict("interpretation_state_actions_withdrawn_binding")
        retained = []
        materialized_corrections = list(value.get("corrections", []))
        for action in actions:
            entry = entries[action.item_id]
            if action.action == "withdraw":
                if action.item_id not in identical_withdrawals:
                    materialized_corrections.append(
                        FormatCorrection(item_id=entry.item.id, mention=action.mention).model_dump(
                            mode="json"
                        )
                    )
            else:
                retained.append(
                    dict(
                        kind=entry.item.kind,
                        value=entry.item.value,
                        origin=dict(
                            type="state",
                            source=entry.introduced_by.model_dump(mode="json"),
                            state_item_id=str(entry.item.id),
                        ),
                    )
                )
        if (
            bind_reads
            and len(actions) == len(retained)
            and value.get("topic_relation") == "continue"
            and value.get("dependency") == "required"
            and all(value.get(k) == [] for k in ("facts", "references", "put", "corrections", "ambiguities"))
        ):
            # Preserve the proven current mentions through decode_format.
            # The same unambiguous facts are consumed once, in declaration order.
            spans.sort(key=lambda m: m.start)
            if all(a.end <= b.start for a, b in zip(spans, spans[1:])):
                value["references"] = [
                    dict(mention=a.mention.model_dump(mode="json"), candidates=[f])
                    for a, f in zip(actions, retained, strict=True)
                ]
                retained = []
        value["facts"] = [*facts, *retained]
        value["corrections"] = materialized_corrections
        del value["state_actions"]
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except CoreConflict:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise CoreConflict("interpretation_state_actions_schema") from exc
