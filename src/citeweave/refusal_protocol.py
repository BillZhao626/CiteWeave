"""Enumerated protocol recognition; never repair or rewrite provider text."""

from citeweave.generation_context import record_context_budget
from citeweave.settings import settings

REFUSAL_TEXT = "证据不足，无法回答。"


def recognized_refusal(text):
    if settings().refusal_protocol == "exact-v1":
        return text.strip() == REFUSAL_TEXT
    matched = text.strip() in {REFUSAL_TEXT, "证据不足，无法回答"}
    record_context_budget(
        stage="refusal_protocol",
        protocol="terminal-optional-v2",
        recognized=matched,
        original_text_preserved=True,
        terminal_full_stop_present=text.strip() == REFUSAL_TEXT,
    )
    return matched
