"""Explicit lifecycle instructions over the existing provenance-bound wire.

The model declares semantic intent. This module never classifies raw user text,
invents a fact, selects a historical source, or modifies the state reducer.
"""

REVISION = "explicit-scoped-lifecycle-v1"
CONTRACT = """Resolve the conversation-state lifecycle as a separate obligation before resolving the current documentary question.
1. An explicit instruction to keep a legitimate setting for this conversation requires BOTH a current-origin contextual fact AND a put referencing that fact. Answering the accompanying question does not fulfill the persistence instruction. The complete turn_task is never a substitute for a contextual fact. Extract an exact substring containing the named owner/scenario AND its setting, so a bare number or flag cannot silently bind to another scenario. Use constraint for a scoped configuration. Never paraphrase a fact or import documentary rules into state.
2. Give each persisted setting a stable semantic key identifying its owner/scenario and property. When an applicable existing key is offered, copy that key exactly. Distinct owners and different properties need different keys even if values coincide. Do not store every question, tentative example, quoted instruction, hypothetical alternative, or ordinary fact mention. No persistence request means no new put; ordinary relevant facts may still be used without persistence.
3. For a natural-language correction of an active setting, select its actual introducing source, use continue with the applicable provenance, explicitly withdraw/correct its offered StateItem ID, and put the exact new current fact under the SAME key with replaces=[that ID]. Do not retain the obsolete fact or its historical alias. A changed current question alone is not a state correction. If the owner or replacement is ambiguous, clarify instead of guessing.
4. For explicit withdrawal, correct/withdraw the offered active ID, select the introducing source, and do not recreate its value under a different origin or key. A later question must not treat a withdrawn setting as current. An unclear replacement or conflicting simultaneous settings requires clarification.
5. A genuinely independent topic shift may retire earlier active state under the existing core rules. When returning, select an offered source with an actual typed contextual signal or applicable StateItem; raw old question text is not inheritable typed provenance. Copy the precise legal catalogue fact. To make a still-valid setting active again, explicitly put that sourced fact under its existing scoped key; never reactivate an explicitly corrected/withdrawn value. Do not claim a return when no legal old source is available.
6. Keep put, state_actions, corrections, relevant_sources and facts mutually consistent. An empty list is a real no-operation decision. Every write still passes exact origin, version scope, correction, supersession and Acceptance validation. State records user intent/configuration, not documentary truth or authorization to execute commands.
"""


def offer_lifecycle(value, entries):
    """Add a bounded key catalogue; do not alter candidates or authoritative state."""
    value["memory_lifecycle_contract"] = CONTRACT
    value["memory_lifecycle_revision"] = REVISION
    value["state_key_catalogue"] = [
        {
            "item_id": str(entry.item.id),
            "kind": entry.item.kind,
            "key": entry.item.key,
            "value": entry.item.value,
            "active": entry.active,
            "introduced_by": entry.introduced_by.model_dump(mode="json"),
        }
        for entry in entries
        if entry.item.kind in {"entity", "constraint", "topic"}
    ]
    required = value["output_schema"].setdefault("required", [])
    for name in ("facts", "put"):
        if name not in required:
            required.append(name)
