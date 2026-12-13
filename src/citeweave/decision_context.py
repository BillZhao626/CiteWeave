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

DECISION_INSTRUCTIONS = """Decision order for the same unchanged interpretation contract:
1. Read the complete current question and task_contract. Resolve the requested object and scope before choosing a topic relation.
2. Compare that task with effective_state_status and the exact eligible identities. ACTIVE, RETIRED_RESTORABLE and INACTIVE_NOT_RESTORABLE are different capabilities, not relevance scores. An audit statement about an old value is not a current constraint. Eligibility alone never selects a fact.
3. Decide whether a valid prior value is needed, only an identity is needed for a change, or the question is independent. For an actual return, bind the needed value, its actual source and the native operation together under the supplied contracts. Do not choose shift merely because the technical question has new wording. Preserve unresolved ownership/conflicts rather than guessing.
4. Emit the original output_schema. Check topic_relation, dependency, relevant_sources and state_uses together. Do not infer an operation or an execution outcome from missing information. This ordering adds no source, state authority, mutation permission or documentary evidence.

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
        {**messages[0], "content": DECISION_INSTRUCTIONS + messages[0]["content"]},
        {**messages[1], "content": json.dumps(ordered, ensure_ascii=False, separators=(",", ":"))},
    ]
