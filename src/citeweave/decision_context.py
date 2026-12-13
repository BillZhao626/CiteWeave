"""Default-off input organization; neither state selection nor output repair.

The exact same JSON values, source choices, conflicts and schema survive. Only
their top-level order changes. Eligibility remains distinct from relevance.
"""

import json

from citeweave.conversation_contract import CoreConflict

DECISION_ORDER = (
    "authority",
    "question",
    "task_contract",
    "scope",
    "required",
    "effective_state_status",
    "state_restoration_catalogue",
    "state_use_roles",
    "state_lifecycle_status_contract",
    "state_restoration_contract",
    "state_action_contract",
    "state_write_contract",
    "memory_lifecycle_contract",
    "memory_lifecycle_revision",
    "state_key_catalogue",
    "identity_namespaces",
    "history_fact_catalogue",
    "unavailable_historical_state_facts",
    "candidate_history",
    "published_outline",
)

DECISION_INSTRUCTIONS = """Final decision check under the unchanged interpretation contract:
1. Resolve the object and scope named by the COMPLETE current question. Before deciding independence, ask whether this question asks for the consequence of, a return to, or a change to an already agreed setting for that object. The user need not repeat a valid remembered value. A False, zero or disabled setting is a real value, not absence of memory. A new technical subquestion does not by itself mean a new object.
2. For that object, read effective_state_status before interpreting old audit statements. ACTIVE permits inherit_value when its value is needed. RETIRED_RESTORABLE permits restore_value when the user returns to the still-valid setting: choose its exact item_id AND its actual introducing source, topic_relation=return and dependency=required. Use the ORIGINAL key through the supplied operation, with no duplicate facts or put. Do not answer as if the setting were unknown merely because it is not repeated in this turn. These choices are made by you from the question, never by catalogue membership alone.
3. A replacement or withdrawal needs the offered ACTIVE target's identity, not its old value. Use only replace_target or invalidate_target, its introducing source and the exact current mention; dependency=none if no independent valid value is inherited. INACTIVE_NOT_RESTORABLE never permits reuse, a fallback to an older alias, restoration or another withdrawal. If ownership, value or scope is unresolved, preserve ambiguity and clarify. A genuinely independent question uses no unrelated state.
4. Emit the original output_schema and check topic_relation, dependency, relevant_sources and state_uses as ONE consistent decision. Select sources actually needed for the chosen operation, not every historical occurrence of the object. Use only identifiers and navigation aliases actually offered in this input; an empty navigation catalogue requires navigation_queries=[]. Do not infer an execution result or permission from missing data. Memory supplies accepted conversational premises; current authorized documents must still support technical claims. No source, state authority, guard, mutation permission or documentary evidence is added by this check.

"""


def decision_first_messages(messages):
    """Reorder an already validated, fully constructed exclusive-return-v2 input."""
    if len(messages) != 2 or [m["role"] for m in messages] != ["system", "user"]:
        raise CoreConflict("decision_context_message_shape")
    value = json.loads(messages[1]["content"])
    if (
        not {"question", "effective_state_status", "state_restoration_catalogue", "output_schema"}
        <= value.keys()
    ):
        raise CoreConflict("decision_context_requires_lifecycle_input")
    ordered = {key: value[key] for key in DECISION_ORDER if key in value}
    # Preserve future/optional fields as well; no projection or token truncation.
    ordered.update(
        {key: item for key, item in value.items() if key not in ordered and key != "output_schema"}
    )
    ordered["output_schema"] = value["output_schema"]
    return [
        {**messages[0], "content": messages[0]["content"] + "\n\n" + DECISION_INSTRUCTIONS},
        {**messages[1], "content": json.dumps(ordered, ensure_ascii=False, separators=(",", ":"))},
    ]
