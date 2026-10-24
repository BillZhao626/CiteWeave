"""The exact intent/evidence projection sent to generation, without audit geometry."""

import json
from contextlib import contextmanager
from contextvars import ContextVar

_budget_sink = ContextVar("generation_budget_sink", default=None)


@contextmanager
def observe_context_budget(rows):
    token = _budget_sink.set(rows)
    try:
        yield
    finally:
        _budget_sink.reset(token)


def record_context_budget(**counts):
    sink = _budget_sink.get()
    if sink is not None:
        sink.append(counts)


def context_diagnostics_active():
    return _budget_sink.get() is not None


def generation_user_content(context):
    from citeweave.conversation_interpretation import LexicalInterpretationResult
    from citeweave.settings import settings

    intent = dict(
        authority="contextual_intent_not_evidence",
        original_question=context.original_question,
        validated_query=context.retrieval_query,
        interpretation=dict(
            mode=context.interpretation.mode,
            topic_relation=context.interpretation.topic_relation,
            facts=[f.model_dump(mode="json") for f in context.interpretation.facts],
        ),
        history=[h.model_dump(mode="json") for h in context.history],
        working_state=[s.model_dump(mode="json") for s in context.working_state],
    )
    if (
        isinstance(context.interpretation, LexicalInterpretationResult)
        and context.retrieval_query != context.interpretation.selected_query
    ):
        intent["validated_query"] = context.interpretation.selected_query
        intent["actual_retrieval_query"] = context.retrieval_query
        intent["retrieval_query_role"] = "advisory_search_vocabulary_not_user_intent_or_evidence"
    if settings().generation_arithmetic_witnesses:
        from citeweave.source_arithmetic import source_arithmetic_witnesses

        witnesses = source_arithmetic_witnesses(
            context.original_question, context.evidence.pack.prompt_json, context.evidence.citations
        )
        if witnesses:
            intent["verified_arithmetic"] = witnesses
    return (
        json.dumps(intent, ensure_ascii=False, separators=(",", ":"))
        + "\n"
        + context.evidence.pack.prompt_json
    )
