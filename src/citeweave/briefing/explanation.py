"""Locate a proposal's own explanation in a verified document.

A numbered run is a structure hint. Only the author's connective tells
us why it belongs here, in which direction, and with which status.
"""

from __future__ import annotations

import re

from .contract import Rationale
from .extract import _PROPOSE
from .sources import Document, Unit

# Reuse the largest complete quotation that a subsequent source review can reopen.
MAX_QUOTE_BLOCKS = 12

# Only accept an explicit category, with a matching introductory paragraph
# on the far side of a backwards pointer. "See above" on its own is insufficient.
_GROUP = r"principles?|goals?|objectives?|requirements?|criteria|reasons?|原则|目标|要求|理由|原因"
_BACK = re.compile(
    rf"^(?:to (?:achieve|meet|satisfy|fulfil[l]?|address) |(?:based on|for) )(?:all (?:of )?)?(?:the )?"
    rf"(?:above|preceding|aforementioned) (?:design )?(?P<en>{_GROUP})\b|"
    rf"^(?:为了?|基于|根据)(?:满足|实现|达到)?(?:上述|前述|以上)(?:各项|全部|的|设计)*(?P<zh>{_GROUP})",
    re.I,
)
_INTRO = re.compile(
    rf"(?:\b(?:following|these|below)\b\s*(?:design\s+)?(?:{_GROUP})\b[^:.!?]{{0,64}}|"
    rf"(?:以下|下列|如下)(?:的|设计)?(?:{_GROUP})|(?:{_GROUP})(?:包括|如下))\s*[:：]$",
    re.I,
)
_FORWARD = re.compile(
    r"(?:\b(?:following|these)\s+(?P<en>benefits|advantages|reasons)|"
    r"(?:以下|下列)(?P<zh>优势|好处|优点|理由|原因)|(?P<end>优势|优点|好处|理由|原因)如下)\s*[:：]$",
    re.I,
)
_NEGATED = re.compile(
    r"\b(?:not|never|without|incorrect|no)\s+(?:necessarily |primarily |the |any )?"
    r"(?:because|due to|so that|for|following|in order|advantages?|benefits?|reasons?)\b"
    r"|\b(?:cannot|can['’]t|(?:does|do|did|would|will|could) not)\b[^.;]{0,72}\b(?:following|so that)\b"
    r"|(?:并非|不是|不具备|没有|并无|不会|不为|未能)(?:因为|基于|具有|具备|为了?|以下|下列)",
    re.I,
)
_INLINE = re.compile(
    r"\b(?:so that|thereby|in order to|with the (?:aim|goal) of|aims? to)\b"
    r"|\bsuch that\b[^.;]{1,96}\bcan be\b|从而|以便|目的是|旨在",
    re.I,
)
_CAUSE = re.compile(r"\b(?:because|due to|since this)\b|原因在于|因为|理由是", re.I)
_OTHER = re.compile(
    r"^(?:[\d.)、\s-]*)(?:(?:proposal|option|recommendation|observation|alternative|decision|agreement)\b"
    r"|提案|建议[一二三四五六七八九\d]|方案[一二三四五六七八九\dA-Z]|会议决定|观察[一二三四五六七八九\d])",
    re.I,
)


# A sentence may mention an older event or quote someone else's explanation.
# Only link an author's own action to an explicit cause in that same sentence.
_REASON_LINK = re.compile(r"\b(?:since|because|due to)\b|原因在于|因为|理由是", re.I)
_ACTION = re.compile(r"\b(?:propose[sd]?|recommend[s]?|suggest[s]?|should|must)\b|建议|提议|应当|需要", re.I)
_BOUNDARY = re.compile(
    r"[;；。!?！？“”\"「」\n]|\.(?=\s)|\b(?:but|however|whereas|although|if|unless)\b|但是|然而|如果|若",
    re.I,
)
_DENIED = re.compile(
    r"\b(?:not|never|no|cannot|without|reject\w*|withdraw\w*)\b|n['’]t\b|并非|没有|不(?:是|建议|应|为)|撤回|否决",
    re.I,
)
# For an ambiguous "since", require a subject followed by a present-tense
# predicate. A date, noun phrase, past event or perfect tense is insufficient.
_PRESENT = re.compile(
    r"^[^,;:.!?，。；：！？]*?[^,;:.!?，。；：！？\s]\s+(?:is|are|can(?:not)?|must|may|(?:do|does)\s+not)\s+\S",
    re.I,
)


def cause_start(text: str) -> int | None:
    """Start of the supported suffix in the unchanged paragraph, in code points."""
    body = text.rstrip()
    if not body:
        return None
    core = body[:-1] if body.endswith((".", "。")) else body
    link = _REASON_LINK.search(core)
    if not link or _REASON_LINK.search(core, link.end()) or _BOUNDARY.search(core):
        return None
    action = core[: link.start()].strip()
    basis = core[link.end() :].strip()
    if not _ACTION.search(action) or _DENIED.search(action) or not basis:
        return None
    if link[0].lower() == "since" and not _PRESENT.match(basis):
        return None
    return link.start()


def _clear(u: Unit, anchor: Unit) -> bool:
    return bool(
        u.eligible
        and not (u.boundary or u.table or u.level or u.cell or u.verbatim_only)
        and u.section == anchor.section
        and u.text.strip()
    )


def _run(doc: Document, anchor: Unit, step: int) -> tuple[Unit, ...]:
    """Read an entire flat list. Do not silently clip an oversized or nested list."""
    at = anchor.pos + step
    items: list[Unit] = []
    while 0 <= at < len(doc.units) and (u := doc.units[at]).numbering:
        if (
            not _clear(u, anchor)
            or (items and items[0].numbering != u.numbering)
            or u.marker
            or _OTHER.match(u.text.strip())
            or len(items) >= MAX_QUOTE_BLOCKS - 1
        ):
            return ()
        items.append(u)
        at += step
    # A broken/segmented unit inside an otherwise contiguous list cannot
    # serve as the end of the proof.
    if 0 <= at < len(doc.units):
        edge = doc.units[at]
        if edge.boundary or not edge.eligible or edge.table:
            return ()
    return tuple(items if step > 0 else reversed(items))


def declared_action(doc: Document, anchor: Unit) -> str | None:
    """Only a direct first-person declaration tied to the preceding list.

    Return the actual action so a topic mentioned only in the lead or in
    the cited requirements cannot nominate this proposal.
    """
    s = anchor.text.strip()
    back = _BACK.match(s)
    if not back or anchor.numbering or anchor.marker or not _clear(anchor, anchor):
        return None
    sentence = s[back.end() :].lstrip(" ,，")
    speaker = _PROPOSE.match(sentence)
    if not speaker:
        return None
    action = sentence[speaker.end() :].strip()
    if (
        len(action) < 4
        or not action.endswith((".", "。"))
        or any(c in action[:-1] for c in "。？！；;!?")
        or re.search(r"\.\s+[A-Z]", action[:-1])
        or _OTHER.match(action)
        or explanation(doc, anchor)[0] not in {"criteria_before", "reasons_before"}
    ):
        return None
    return action


def explanation(doc: Document, anchor: Unit, *, scoped: bool = False) -> tuple[Rationale, tuple[Unit, ...]]:
    """Return a physical-order quotation including the original statement."""
    s = anchor.text.strip()
    missing: tuple[Rationale, tuple[Unit, ...]] = ("unlinked", (anchor,))
    if not _clear(anchor, anchor) or _NEGATED.search(s):
        return missing
    back, forward = _BACK.match(s), _FORWARD.search(s)
    if back and forward:
        return missing
    if back:
        items = _run(doc, anchor, -1)
        if not items or not items[0].pos or len(items) + 2 > MAX_QUOTE_BLOCKS:
            return missing
        lead = doc.units[items[0].pos - 1]
        intro = lead.text.strip()
        key = (back["en"] or back["zh"]).casefold()
        start = _INTRO.search(intro)
        if (
            not _clear(lead, anchor)
            or lead.numbering
            or not start
            or key not in start[0].casefold()
            or _NEGATED.search(intro)
        ):
            return missing
        if key in {"reasons", "reason", "原因", "理由"}:
            return "reasons_before", (lead, *items, anchor)
        return "criteria_before", (lead, *items, anchor)
    if forward:
        items = _run(doc, anchor, 1)
        if not items:
            return missing
        if (forward["en"] or forward["zh"] or forward["end"]).casefold() in {"reasons", "原因", "理由"}:
            return "reasons_after", (anchor, *items)
        return "benefits_after", (anchor, *items)
    if scoped and _REASON_LINK.search(s):
        return ("cause", (anchor,)) if cause_start(anchor.text) is not None else missing
    if not scoped and _CAUSE.search(s):
        return "cause", (anchor,)
    if _INLINE.search(s):
        return "purpose", (anchor,)
    return missing
