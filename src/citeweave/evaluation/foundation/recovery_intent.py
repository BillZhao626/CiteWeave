"""Reuse a proven independent intent under the existing core revalidation seam."""

import hashlib
import json

from citeweave.conversation_contract import Scope
from citeweave.conversation_interpretation import IntentFact, InterpretationTurnDraft
from citeweave.evaluation.foundation.contracts import digest
from citeweave.history_relevance import RelevanceTurnDraft
from citeweave.interpretation_format import quote_span


def reuse_single_intent(baseline, generation_request, interpretation_raw, question, scope):
    turns = baseline.get("turns", [])
    if not baseline.get("accepted") or len(turns) != 1 or baseline["input"]["model_input"]["history"]:
        raise ValueError("reuse_actual_single_accepted_required")
    turn = turns[0]
    prior_scope = Scope.model_validate(turn["readback"]["turn"]["request"]["scope"])
    current_scope = Scope.model_validate(scope)
    if prior_scope.kb_id != current_scope.kb_id or set(prior_scope.version_ids) != set(
        current_scope.version_ids
    ):
        raise ValueError("reuse_scope_identity")
    if turn.get("expected_head") is not None or turn["readback"]["turn"]["request"]["question"] != question:
        raise ValueError("reuse_question_or_head_identity")
    intent = json.loads(generation_request["messages"][1]["content"].split("\n", 1)[0])
    wire = RelevanceTurnDraft.model_validate_json(interpretation_raw)
    if (
        intent["original_question"] != question
        or intent["validated_query"] != question
        or intent["history"]
        or intent["working_state"]
        or intent["interpretation"]["mode"] != "USE_ORIGINAL"
        or wire.dependency != "none"
        or wire.relevant_sources
        or wire.references
        or wire.ambiguities
        or wire.put
        or wire.corrections
        or wire.topic_relation != intent["interpretation"]["topic_relation"]
        or wire.turn_task.kind != "task"
        or wire.turn_task.value != question
        or wire.turn_task.origin.type != "current"
        or wire.turn_task.origin.occurrence != 0
        or any(f.origin.type != "current" for f in wire.facts)
    ):
        raise ValueError("reuse_independent_intent_required")
    facts = tuple(
        IntentFact(kind=f.kind, value=f.value, span=quote_span(question, f.value, f.origin.occurrence))
        for f in wire.facts
    )
    if [f.model_dump(mode="json") for f in facts] != intent["interpretation"]["facts"]:
        raise ValueError("reuse_validated_fact_identity")
    draft = InterpretationTurnDraft(
        topic_relation=wire.topic_relation,
        dependency="none",
        facts=facts,
        turn_task=IntentFact(kind="task", value=question, span=quote_span(question, question, 0)),
    )
    return draft, dict(
        revision="validated-independent-intent-reuse-v2",
        source_actual_execution_sha256=digest(baseline),
        source_generation_request_sha256=digest(generation_request),
        source_interpretation_raw_sha256=hashlib.sha256(interpretation_raw.encode("utf8")).hexdigest(),
        exact_scope=current_scope.model_dump(mode="json"),
        intent=intent,
        draft=draft.model_dump(mode="json"),
        gold_used=False,
        human_reviewed=False,
        new_interpretation_provider_calls=0,
        revalidation="existing Conversation Runtime interpret() before retrieval",
        latency_comparison="not fresh Interpreter Provider E2E",
    )
