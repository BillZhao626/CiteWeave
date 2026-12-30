"""Review an already cited condition. No guessed topic, search, or normative verdict."""

from __future__ import annotations

import re
from datetime import datetime
from uuid import UUID

from .contract import (
    ConditionLine,
    ConditionPassages,
    DecisionReview,
    DecisionSignal,
    Reading,
    ReadingFocus,
    ReadRequest,
    SourceBrief,
    condition_digest,
)
from .focus import PENDING, route
from .guide_decisions import _CONDITIONAL, _MARK, _NEGATED, _OPTION

# The normal router must agree this is an open-issues request. A second,
# positive boundary excludes additional nouns, quantities and operators
# that the router didn't understand. In particular, unknown text is NOT
# an instruction to silently carry a numeric condition into a new subject.
_DEICTIC = re.compile(
    r"[\s，。？！、,!?.]|哪些|哪几项|什么|事项|问题|部分|内容|地方|还有|是否|仍然|现在|这里|其中|"
    r"这个|这些|这项|这组|这条|这次|条件|范围|上面|上述|刚才|请问|下来|确定|决定|明确|定|"
    r"[那这它还仍有的呢吗了下]|"
    r"\b(?:what(?:'s)?|which|is|are|the|there|still|any|items?|questions?|issues?|here|then|those|these|else|remains?)\b",
    re.I,
)


def intent(request: ReadRequest, parent: Reading, turn: UUID) -> ReadingFocus | None:
    proof = parent.condition_passages
    if (
        not proof
        or proof.method != "quantity-context-v2"
        or parent.id != request.context_id
        or parent.thread_id != request.thread_id
        or parent.request.version_ids != request.version_ids
        or parent.effective_ids != request.version_ids
        or parent.focus.origin != "explicit"
        or parent.focus.turn_id != parent.id
        or request.header_checks
        or request.revision_columns
        or request.study
    ):
        return None
    focus, issue = route(request, turn, parent, linked=True)
    if (
        issue
        or focus.purpose != "status"
        or focus.category != "open"
        or _DEICTIC.sub("", PENDING.sub(" ", request.question))
        or focus.origin not in {"explicit", "continued"}
        # Generic English question nouns may be parsed as a literal topic.
        or (focus.origin == "explicit" and _DEICTIC.sub("", focus.topic))
    ):
        return None
    return ReadingFocus(
        topic=parent.focus.topic,
        terms=parent.focus.terms,
        origin="continued",
        turn_id=parent.id,
        purpose="status",
        category="open",
    )


# Literal cues, not a topical vocabulary. Keep the entire group including
# adjacent agreement, alternatives and notes. Options alone never imply
# that a decision is outstanding. Absence of a cue is not a closed issue.
_CONFIRM = re.compile(
    r"\b(?:needs?|remains?|has|have)\s+to be (?:confirmed|verified|determined)\b"
    r"|(?:有待|仍需|还需|尚需|须另行)(?:进一步|另行)?(?:确认|核实|确定)",
    re.I,
)
_OPEN = re.compile(
    r"(?:^|[,;:，；：]\s*|\b(?:is|are)\s+)(?:TBD|FFS)(?=[:：.,\s]|$)"
    r"|\b(?:not yet (?:agreed|decided)|remains? (?:open|unresolved|undecided))\b"
    r"|待定|待议|尚未决定|另行讨论",
    re.I,
)
_DIVIDED = re.compile(
    r"^(?:there is no (?:consensus|agreement)\b|no (?:consensus|agreement) (?:on|to)\b)"
    r"|尚未达成共识|未形成共识",
    re.I,
)
_SUPPORT = re.compile(r"\b(?:is|are) supported[.。]?$", re.I)
# A sentence can quote an earlier state, contrast two predicates, or
# question a claim. In these cases leave the original available without a
# categorical label. Test polarity OUTSIDE the cue (e.g. "not yet").
_MIXED = re.compile(
    r"[?？;；]|[。!！]\s*\S|\.\s+\S|"
    r"\b(?:but|however|instead|was|were|formerly|previously|neither|nor|none|withdrawn|rejected)\b"
    r"|曾经|当时|此前|原稿|已(?:经|确定|决定|撤回|取消|否决)|但|不再|无需|不需|并非|没有必要",
    re.I,
)
_QUALIFIED = re.compile(
    r"\b(?:if|unless|whether|would|might|may|except|when|provided that)\b|如果|是否|除非|假如", re.I
)


def _signal(text: str, label: str, *, declared: bool) -> DecisionSignal | None:
    if _MIXED.search(text):
        return None
    if _OPTION.match(text):
        return DecisionSignal(label=label, kind="option")
    if _CONDITIONAL.search(text) and not _NEGATED.search(text):
        return DecisionSignal(label=label, kind="conditional")

    # Precise cues express different things. In particular "no consensus
    # on whether..." is itself a complete assertion, not an endorsement.
    cue = _DIVIDED.search(text)
    if cue:
        if not _NEGATED.search(text[: cue.start()] + " " + text[cue.end() :]):
            return DecisionSignal(label=label, kind="consensus-gap")
        return None
    if _QUALIFIED.search(text):
        return None
    if marker := _OPEN.search(text):
        if not _NEGATED.search(text[: marker.start()] + " " + text[marker.end() :]):
            return DecisionSignal(label=label, kind="open")
        return None
    if _NEGATED.search(text):
        return None
    if _CONFIRM.search(text):
        return DecisionSignal(label=label, kind="confirmation")
    if declared and _SUPPORT.search(text):
        return DecisionSignal(label=label, kind="support")
    return None


def signals(
    proof: ConditionPassages,
    lines: tuple[ConditionLine, ...],
) -> tuple[DecisionSignal, ...]:
    source = {line.label: line for line in lines}
    result: list[DecisionSignal] = []
    for group in proof.groups:
        declaration = False
        for ref in group.references:
            line = source[ref.label]
            # Use the same representation as the reader. Keep a hard boundary
            # at math scripts, rather than flattening them into the sentence.
            text = (
                "".join(p.value if p.kind in {"text", "symbol"} else "□" for p in line.notation)
                if line.notation
                else line.text
            ).strip()
            if _MARK.fullmatch(text):
                declaration = True
                continue
            if signal := _signal(text, line.label, declared=declaration and ref.ordinal == group.anchor):
                result.append(signal)
    return tuple(result)


def build(
    parent: Reading,
    request: ReadRequest,
    turn: UUID,
    created_at: datetime,
    focus: ReadingFocus,
    lines: tuple[ConditionLine, ...],
) -> Reading:
    original = parent.condition_passages
    if not original or original.method != "quantity-context-v2":
        raise ValueError("condition_review_parent")
    # A new answer has its own question, identity and evidence seal. Only
    # locators are reused. Parent claims are not an answer to this request.
    review = DecisionReview(
        parent=parent.id, parent_sha256=original.view_sha256, signals=signals(original, lines)
    )
    documents = tuple(
        SourceBrief(
            source=doc.source.model_copy(
                update={
                    "matched": sum(
                        g.references[0].version_id == doc.source.version_id for g in original.groups
                    ),
                    "identity": None,
                }
            ),
            points=(),
        )
        for doc in parent.documents
    )
    found = any(s.kind in {"consensus-gap", "open", "confirmation"} for s in review.signals)
    guidance = (
        "只核对沿用条件下的原文。备选项不能单独证明采纳，草案中的表述也不能代替正式规范。"
        if found
        else "这些段落没有识别出明确的未决标记。不能据此认定已经决定。"
    )
    value = Reading(
        id=turn,
        thread_id=parent.thread_id,
        kb_id=parent.kb_id,
        created_at=created_at,
        request=request,
        focus=focus,
        title=f"{focus.topic} · {original.expression}",
        guidance=guidance,
        claims=(),
        documents=documents,
        references=(),
        suggestions=("取消主题限定，概括全文",),
    )
    proof = ConditionPassages(
        method="pending-context-v1",
        expression=original.expression,
        groups=original.groups,
        review=review,
        view_sha256=condition_digest(original.expression, original.groups, lines, value, review=review),
    )
    return value.model_copy(update={"condition_passages": proof})
