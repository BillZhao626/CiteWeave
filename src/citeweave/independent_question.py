"""An explicitly limited document task alongside an unresolved conversation change.

This does not resolve an ambiguity, inherit a fact or grant a state operation.
Both the request projection and the notice are recomputed at publication.
"""

import re
from typing import Literal

from citeweave.catalog import fingerprint
from citeweave.conversation_contract import CoreConflict, ProducedResult, SourceRef
from citeweave.conversation_interpretation import InterpretationResult, InterpretationTurnDraft, TextSpan

# Request-local anchors only. A symbol must also occur in the current cited source.
_SYMBOL = re.compile(
    r"(?<![\w.-])(?:--[a-z][a-z0-9-]*|[a-zA-Z]\w*(?:\.\w+)+|[a-zA-Z]\w*_\w+|"
    r"[a-zA-Z]\w*[a-z][A-Z]\w*)(?![\w.-])"
)
_INTERROGATIVE = re.compile(
    r"(?i)^(?:how|what|which|when|why|where|can|could|should|shall|will|would|does|do|did|"
    r"is|are|has|have|must|may)\b"
)
_DEPENDENT = re.compile(
    r"(?i)\b(?:it|its|itself|they|them|their|theirs|he|she|his|her|him|this|that|these|those|"
    r"my|our|we|mine|same|other|such|former|latter|previous|above|earlier|instead|there|also|"
    r"either|both|again|save|remember|recall|forget|restore|reinstate|withdraw|undo|you|your)\b"
)
_BOUNDARY = re.compile(r"(?:[?!;]|\.(?=\s))\s+")
_NOTICE = (
    "That setting was withdrawn from this conversation. I haven’t restored it. "
    "Please give the value you want to use now."
)


class IndependentDocument(InterpretationResult):
    """One delivery with the original state delta and one literal technical question."""

    revision_of_split: Literal["independent-document-v1"] = "independent-document-v1"
    interpreted_sha256: str
    original_source: SourceRef
    removal_source: SourceRef
    document_span: TextSpan
    symbols: tuple[str, ...]


def single_question(tail, *, require_independent=True):
    """Restrict a second task without changing the text supplied to retrieval."""
    return not (
        not tail.endswith("?")
        or not _INTERROGATIVE.match(tail)
        or (require_independent and _DEPENDENT.search(tail))
        or re.search(r'["“”<>;?!\n\r]', tail[:-1])
        or re.search(r"\b(?:and|or|then|if|unless|assuming|provided)\b", tail, re.I)
    )


def independent_tail(question: str, unresolved_end: int):
    """Recognize a separate final interrogative. Leave dependent or multi-edit requests alone."""
    if not question.endswith("?") or not 0 < unresolved_end < len(question):
        return None
    separators = list(_BOUNDARY.finditer(question))
    if not any(s.start() <= unresolved_end <= s.end() for s in separators):
        return None
    start = separators[-1].end()
    if start < unresolved_end:
        return None
    # The interpreter can include a follow-up asking for the missing referent,
    # or mark just the original command. No other command may be dropped.
    if len(separators) > 2:
        return None
    if len(separators) == 2:
        middle = question[separators[0].end() : separators[-1].start()]
        if not re.fullmatch(r"(?i)(?:who|what|which)\s+(?:is|was|are|were)\s+(?:it|they|that|those)", middle):
            return None
    tail = question[start:]
    if not single_question(tail):
        return None
    symbols = tuple(dict.fromkeys(_SYMBOL.findall(tail)))
    if not symbols or any(s.casefold() in question[:start].casefold() for s in symbols):
        return None
    return TextSpan(start=start, end=len(question)), symbols


def independent_document(context, draft, decision, withdrawals):
    """Restrict an unbound restoration request to its independent document task."""
    from citeweave.turn_memory import restore_boundary

    if (
        len(withdrawals) != 1
        or not isinstance(draft, InterpretationTurnDraft)
        or draft.facts
        or draft.put
        or draft.corrections
        or draft.rewrite is not None
        or draft.references
        or context.history.selected
        or context.required
        or getattr(draft, "lexical_hint", "")
        or getattr(getattr(draft, "navigation", None), "routes", ())
        or decision.sources
        or decision.bindings
        or decision.facts
        or decision.delta.deactivate
        or decision.delta.relations
        or (
            decision.mode == "CLARIFY"
            and (len(decision.delta.put) != 1 or decision.delta.put[0].kind != "ambiguity")
        )
        or (decision.mode == "USE_ORIGINAL" and draft.dependency != "none")
    ):
        return None
    boundary = restore_boundary(context, decision)
    if not boundary:
        return None
    original = context.request.question
    separate = independent_tail(original, boundary)
    if not separate:
        return None
    span, symbols = separate
    proof = withdrawals[0]
    tail = original[span.start : span.end]
    # Never include the withdrawn object or use the old setting in a document query.
    from citeweave.withdrawal_binding import pieces

    if pieces(proof.key) & pieces(tail):
        return None
    data = decision.model_dump(mode="json")
    fields = {name: data[name] for name in InterpretationResult.model_fields}
    fields.update(
        mode="CLARIFY_AND_ANSWER",
        selected_query=tail,
        control_result=ProducedResult(kind="clarification", text=_NOTICE),
    )
    return IndependentDocument(
        **fields,
        document_span=span,
        symbols=symbols,
        original_source=proof.origin.ref,
        removal_source=proof.removal.ref,
        interpreted_sha256=fingerprint(data),
    )


def plan_delivery(context, draft, decision, withdrawals):
    from citeweave.settings import settings
    from citeweave.turn_memory import clarification_delivery

    cfg = settings()
    if cfg.turn_independent_question and cfg.turn_note_attribution and withdrawals:
        mixed = independent_document(context, draft, decision, withdrawals)
        if mixed:
            return mixed
    return clarification_delivery(decision, withdrawals)


def document_question(context):
    """Same task for generation, document identity and optional review."""
    if not isinstance(context.interpretation, IndependentDocument):
        return context.original_question
    span = context.interpretation.document_span
    question = context.original_question[span.start : span.end]
    if (
        question != context.retrieval_query
        or question != context.interpretation.selected_query
        or context.history
        or context.working_state
        or context.interpretation.facts
        or getattr(context, "turn_changes", ())
        or getattr(context, "withdrawn_settings", ())
        or getattr(context, "first_named", None)
    ):
        raise CoreConflict("independent_document_projection")
    return question


def grounded_symbols(decision, citations):
    if not isinstance(decision, IndependentDocument):
        return True
    text = "\n".join(c.span.quote for c in citations)
    return all(re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", text) for s in decision.symbols)


def notice(decision, citations):
    if not isinstance(decision, IndependentDocument):
        return None
    if citations and not grounded_symbols(decision, citations):
        raise CoreConflict("independent_document_symbol_missing")
    return decision.control_result.text
