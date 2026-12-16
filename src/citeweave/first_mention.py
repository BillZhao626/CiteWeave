"""Prove a newly named object is a first mention, without sending previous text to generation."""

import re
from unicodedata import normalize

from citeweave.conversation_contract import WorkingState

NEW_OBJECT = re.compile(
    r"(?i:^\s*(?:i\s+am|we\s+are|i'm|we're)\s+(?:now\s+)?(?:designing|creating|adding|planning|starting)"
    r"\s+a\s+new\s+[a-z]+(?:\s+[a-z]+)?\s+(?:called|named)\s+)"
    r"([A-Z][a-zA-Z0-9_-]{2,63})\.\s+"
    r"(?i:have\s+(?:i|we)\s+(?:already\s+)?(?:provided|given|supplied|saved|recorded)"
    r"\s+(?:a|an|any)\s+[a-z]+(?:\s+[a-z]+)?\s+for\s+)\1\?\s+"
    r"(?i:(?:what|how|which|can|does|is)\s+)[^!?\n]+\?\s*$"
)


def normalized(text):
    return "".join(c for c in normalize("NFKC", text).casefold() if c.isalnum())


def first_mention(context, decision):
    """Return an identifier in the current text only. No inference from an empty shortlist."""
    req = context.request
    m = NEW_OBJECT.fullmatch(req.question)
    if not m:
        return None
    word = normalized(m[1])
    h = context.history
    previous = context.previous
    if (
        len(word) < 3
        or normalized(req.question).count(word) != 2
        or decision.mode != "USE_ORIGINAL"
        or decision.scope != req.scope
        or len(req.scope.version_ids) != 1
        or decision.delta.topic_relation != "shift"
        or decision.delta.put
        or decision.sources
        or decision.ambiguities
        or decision.bindings
        or h.state_projection
        or h.search_incomplete
        or h.failure
        or h.cutoff
        or not previous
        or previous.id != req.expected_head
        or previous.conversation_id != context.conversation_id
        or not isinstance(previous.state, WorkingState)
        or previous.state.scope != req.scope
        or req.expected_head != h.head
    ):
        return None
    chain = {}
    for group in h.candidates:
        for source in group.sources:
            accepted = source.acceptance
            state = accepted.state
            if (
                accepted.conversation_id != context.conversation_id
                or source.request.scope != req.scope
                or not isinstance(state, WorkingState)
                or state.scope != req.scope
                or state.source != source.ref
                or state.delta.previous_snapshot_id != source.request.expected_head
                or state.delta.source_turn_id != accepted.turn_id
                or accepted.id in chain
                or word in normalized(source.request.question)
                or any(word in normalized(e.item.key + " " + e.item.value) for e in state.entries)
            ):
                return None
            if accepted.id == previous.id and state != previous.state:
                return None
            chain[accepted.id] = source.request.expected_head
    cursor = h.head
    while cursor is not None:
        if cursor not in chain:
            return None
        cursor = chain.pop(cursor)
    return None if chain else m[1]
