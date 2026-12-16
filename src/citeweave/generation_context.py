"""The exact intent/evidence projection sent to generation, without audit geometry."""

import json
from contextlib import contextmanager
from contextvars import ContextVar

_budget_sink = ContextVar("generation_budget_sink", default=None)


def repeated_measurements(messages):
    """Detect repeated labelled numeric records in the evidence JSON, never in the question."""
    import re

    if len(messages) != 2 or messages[-1].get("role") != "user":
        return False
    body = messages[-1]["content"]
    try:
        _, end = json.JSONDecoder().raw_decode(body)
        pack = json.loads(body[end:])
    except ValueError:
        return False
    if not isinstance(pack, dict) or not isinstance(pack.get("evidence"), list):
        return False
    records = pack["evidence"]
    if "layout" in pack:
        from citeweave.physical_context import EXAMPLE_LAYOUT, EXCERPT_LAYOUT

        if pack["layout"] not in (EXAMPLE_LAYOUT, EXCERPT_LAYOUT):
            return False
        try:
            records = [dict(text=t) for excerpt in records for _, t in excerpt["lines"]]
        except (ValueError, KeyError, TypeError):
            return False
    pairs = {}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("text"), str):
            return False
        row = record["text"].strip()
        head = re.match(r"([A-Za-z][A-Za-z ]{1,32}):?\s+\d", row)
        if head and len(re.findall(r"\b\d+", row)) >= 2:
            pairs.setdefault(head[1].strip().casefold(), set()).add(row)
    return sum(len(values) > 1 for values in pairs.values()) >= 2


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


def option_scope(question):
    """Prevent scope transfer across command options, without editing the source."""
    import re

    names = set(re.findall(r"(?<![\w-])--[a-zA-Z][\w-]*", question))
    if len(names) < 2:
        return None
    return (
        "For each option separately, cite the rule with its subject. "
        "Use group references only if their members are identified. "
        "Do not transfer a condition or a counting unit to another option. "
        "State missing premises as assumptions before applying them."
    )


def comparison_rule(question):
    """Limit Writer changes to questions requiring a comparison or an aggregate."""
    import re

    if not re.search(
        r"\b(?:compar(?:e|ing)|contrast|distinguish|versus|instead|(?:chang(?:e[ds]?|ing)|mov(?:e[ds]?|ing)|switch(?:es|ed|ing)?)\b[^.!?]*?\b(?:when|where|whether)|how many|count|total|sum|longest|shortest|fastest|slowest|maximum|minimum)\b|比较|对比|合计|总共|多少|区分|最长|最短",
        question,
        re.I,
    ):
        return None
    return (
        "Give one final answer to each requested comparison, in the question's order. "
        "Before writing, check the direction of each condition against the source and keep each alternative attached to its own effect. "
        "For counts, use the individual entries and reconcile subtotals with the full set. "
        "For extrema, compare every value in the relevant column before assigning a label. "
        "Keep the original units and cite the records beside the result. "
        "Omit unrequested conclusions, duplicate summaries and intermediate guesses."
    )


def inherited_constraint_scope(intent):
    """Describe already validated active references without introducing state or document claims."""
    if "changes_this_turn" in intent or "withdrawn_settings" in intent:
        return None
    references = []
    for i, fact in enumerate(intent["interpretation"]["facts"]):
        if fact["kind"] != "constraint" or not fact["state_item_id"] or not fact["source"]:
            continue
        related = [s for s in intent["working_state"] if s["item"]["id"] == fact["state_item_id"]]
        if len(related) != 1:
            continue
        state = related[0]
        if (
            state["active"]
            and state["item"]["kind"] == fact["kind"]
            and state["item"]["value"] == fact["value"]
            and state["introduced_by"] == fact["source"]
            and any(m["source"] == fact["source"] for m in intent["history"])
        ):
            references.append(i)
    if not references:
        return None
    return dict(
        fact_indices_zero_based=references,
        scope="Saved user constraints for this conversation only. These references are inherited, not new operations.",
        meaning=(
            "Distinguish what the user chose from what the documentation permits. "
            "A local choice not to use an available feature is compatible with its availability. "
            "Only call it a conflict if an actual documented requirement rules out the choice. "
            "Treat a hypothetical as temporary. Answer the question under its stated assumptions "
            "without presenting them as changes to the saved plan or citing the user's choices as evidence."
        ),
    )


def generation_user_content(context):
    from citeweave.conversation_interpretation import LexicalInterpretationResult
    from citeweave.independent_question import IndependentDocument, document_question
    from citeweave.settings import settings

    question = document_question(context)
    independent = isinstance(context.interpretation, IndependentDocument)
    intent = dict(
        authority="contextual_intent_not_evidence",
        original_question=question,
        validated_query=context.retrieval_query,
        interpretation=dict(
            # The Writer receives only the independent original question.
            # The actual interpretation and delta stay on the internal trace.
            mode="USE_ORIGINAL" if independent else context.interpretation.mode,
            topic_relation="shift" if independent else context.interpretation.topic_relation,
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
    if getattr(context, "turn_changes", ()):
        intent["changes_this_turn"] = dict(
            authority="validated_context_only_not_document_evidence",
            scope="current conversation only; effective on delivery, no further user action",
            operations=context.turn_changes,
            meaning=(
                "The product releases this answer only after these changes commit with it. "
                "Report their current effect in plain language. There is no user confirmation step. "
                "Withdraw removes the named setting even when the remaining working state is empty. "
                "Never claim an external action or cite a document for a user's setting."
            ),
        )
    if settings().turn_memory == "lifecycle-v4":
        if getattr(context, "withdrawn_settings", ()):
            intent["withdrawn_settings"] = dict(
                keys=context.withdrawn_settings,
                meaning="These conversation preferences were removed and have NO active value. If asked, say that directly in the user’s terms without displaying internal keys. This says nothing about external systems. Do not infer or restore an old value.",
            )
            from citeweave.withdrawal_binding import restore_request

            if settings().turn_note_attribution and restore_request(context.original_question):
                intent["withdrawn_settings"]["meaning"] += (
                    " If asked to restore a withdrawn setting, explain it is no longer active. "
                    "Ask for a fresh value to set it again. No change has been made to that setting."
                )
        if getattr(context, "turn_changes", ()):
            intent["changes_this_turn"]["meaning"] = (
                "Acknowledge the requested chat change in a short natural sentence. "
                "Use the user's object name. Omit internal keys and delivery mechanics. "
                "Withdraw means this setting is now removed. Nothing else is required. "
                "Never claim external action. A preference concerns the user's plan only. "
                "It cannot disable a documented feature or change how a flag works. "
                "Answer the technical question independently with local citations."
            )
        if settings().turn_first_mention and getattr(context, "first_named", None):
            intent["first_mention"] = dict(
                name=context.first_named,
                scope="current accepted conversation only",
                meaning=(
                    "This name first appears in the present question. No earlier accepted user message "
                    "names this object and there is no active saved setting. Answer the personal question "
                    "directly in that limited scope. Do not infer from similar names or cite the manual "
                    "for conversation history. Use document evidence for the technical question."
                ),
            )
        if settings().turn_constraint_scope and (scope := inherited_constraint_scope(intent)):
            intent["inherited_constraints"] = scope
    if (
        settings().generation_answerability
        and not intent.get("changes_this_turn")
        and not intent.get("withdrawn_settings")
        and not intent["working_state"]
        and not intent["interpretation"]["facts"]
    ):
        intent["documentary_answer_rule"] = (
            "Check each requested fact against the excerpts before writing. "
            "A related feature name, an unrelated number or a heading does not supply the requested detail. "
            "If no part is supported, return only 证据不足，无法回答。 with no explanation or labels. "
            "Otherwise answer supported parts with adjacent bracketed labels like [E1], never bare identifiers. "
            "Limit any gap to the remaining part, without claiming the entire document lacks it."
        )
    if settings().generation_local_claims:
        intent["documentary_claim_rule"] = (
            "Answer only the requested parts. Keep conversation changes separate from documentation. "
            "For each technical statement, place the specific supporting evidence labels next to it. "
            "Include the subject, trigger and exception or version line where needed. "
            "Consecutive labels need not be consecutive source lines. "
            "Do not connect fragments of different rules. "
            "Omit unrelated comparisons and unsupported extras. If only part is missing, identify that gap."
        )
    if settings().generation_consistency and (rule := comparison_rule(question)):
        intent["comparison_rule"] = rule
    if settings().generation_option_scope and (scope := option_scope(question)):
        intent["option_scope"] = scope
    if settings().generation_physical_links:
        from citeweave.physical_context import line_links

        if locations := line_links(context.evidence):
            intent["source_order"] = locations
    if settings().generation_arithmetic_witnesses:
        from citeweave.source_arithmetic import source_arithmetic_witnesses

        witnesses = source_arithmetic_witnesses(
            question, context.evidence.pack.prompt_json, context.evidence.citations
        )
        if witnesses:
            intent["verified_arithmetic"] = witnesses
    encoded = context.evidence.pack.prompt_json
    if settings().generation_pdf_excerpts:
        from citeweave.physical_context import excerpt_text

        examples = settings().generation_pdf_excerpts == "examples"
        if examples:
            intent["example_handling"] = (
                "For documented examples, keep each program with its own input and output. "
                "Use the exact variable names and signs as printed. Explain with the given values, "
                "omitting extra symbolic rewrites. Cite the relevant lines like [E1]."
            )
        encoded = excerpt_text(context.evidence, examples=examples)
    return json.dumps(intent, ensure_ascii=False, separators=(",", ":")) + "\n" + encoded
