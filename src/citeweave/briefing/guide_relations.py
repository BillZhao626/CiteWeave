"""Choose a relation in the original text before labeling a follow-up.

A modal verb alone does not assign work. A nearby paragraph alone does
not explain a proposal. This reader quotes the source and keeps the type
of the relationship visible.
"""

from __future__ import annotations

import re

from .explanation import _DENIED, _NEGATED
from .guide_units import Paragraph, Rows, sentences, words

# A meeting act needs a requested action or an identifiable work product.
# Keep technical imperatives ("the server must respond") out of this view.
_ACT = re.compile(
    r"\b(?:please|it would be good to|let['’]s|we (?:will|plan to|should)|"
    r"would (?:you|the authors?)|(?:we|I|chairs?|authors?) (?:request|suggest|propose)(?:ed|d|s)?)\b"
    r"|请(?!勿)|希望|建议|计划|我们将",
    re.I,
)
_WORK = re.compile(
    r"\b(?:clarif(?:y|ication)|feedback|follow[ -]?up|comments?|review|"
    r"revise|circulate|submit|publish|share|schedule|send out|update)\b"
    r"|澄清|补充|征求|收集|修订|起草|提交|安排|发出|反馈",
    re.I,
)
_DELIVERABLE = re.compile(
    r"\b(?:document|draft|report|editors?|authors?|minutes|proposal|meeting|"
    r"revision|slides?|plan|appendix|paper|agenda|mailing list)\b|文档|稿|报告|纪要|议程|提案|作者|会议",
    re.I,
)
_NEXT = re.compile(
    r"(?:\b(?:action(?: item)?|todo|next steps?)\s*[:：]\s*(\w+ )?to \w+|"
    r"\b(?:move (?:it )?forward|proceed|advance)\s+(?:to\s+(?:(?:the|a) )?(?:next |last |final )?"
    r"(?:review|call|vote)|after (?:adoption|approval|review))\b|"
    r"行动项\s*[:：]|待办\s*[:：]|通过后提交|转交审议)",
    re.I,
)
_CLOSED = re.compile(
    r"\b(?:not|never|cannot|already|cancelled|canceled|denied|completed|withdrawn|rejected|"
    r"no (?:further|more|need|action|plans?)|won['’]t|don['’]t)\b|请勿|已完成|不再|无需|不必|拒绝|取消|撤回",
    re.I,
)


def meeting_request(text: str) -> bool:
    # Never combine an unrelated verb in one sentence with a document named
    # in a different one. The full speaker turn is still quoted for context.
    if _CLOSED.search(text):
        return False
    for _, _, sentence in sentences(text):
        if sentence.endswith(("?", "？")):
            continue
        if _NEXT.search(sentence) or (
            _ACT.search(sentence) and _WORK.search(sentence) and _DELIVERABLE.search(sentence)
        ):
            return True
    return False


_JUDGMENT = re.compile(
    r"\b(?:we (?:find|conclude|believe|observe)|our (?:findings|analysis|measurements|results) "
    r"(?:show|indicate|suggest))\b|我们(?:认为|观察到|发现)|实验(?:显示|表明)",
    re.I,
)
_CONFLICT = re.compile(
    r"\b(?:if|unless|instead|assume\w*|hypothetical|withdrew|retracted|rejected|cancelled)\b"
    r"|如果|仅当|假若|假设|撤销|改为",
    re.I,
)
# Match a stated value, including the unit. Do not resolve approximations,
# unit conversions, ranges or inequalities here.
_VALUE = (
    r"\s*(?:(?:is|of|equals?)\s+|为\s*)?"
    r"(?P<value>\d+(?:\.\d+)?(?:\s*(?!(?:is|are|alone|would|will|was|may|should|can)\b)"
    r"[a-zA-Zµμ%]+)?)(?![a-zA-Zµμ%\d_+–/-]|\.\d)"
)


# Requiring a positive predicate immediately after the bound measure is
# safer than trying to enumerate ways an author might reject a proposal.
_SUPPORT = re.compile(
    r"^\s+(?:alone\s+)?(?:(?:is|was)\s+(?:suitable|adequate|sufficient|enough)|"
    r"works|suffices|will suffice)\b",
    re.I,
)


def section_observation(row: Paragraph, rows: Rows) -> tuple[Paragraph, Paragraph] | None:
    """An independent author conclusion about a parameter in this very section.

    This is NOT an inferred causal link across missing paragraphs. The
    heading, observation and proposal are three separate original quotes.
    """
    if row.section is None or _DENIED.search(row.clean) or _NEGATED.search(row.clean):
        return None
    heading = next((h for h in rows if h.start == row.section and h.heading), None)
    if not heading or not 2 <= len(words(heading.clean)) <= 6 or len(heading.clean) > 90:
        return None
    pat = re.compile(r"(?<!\w)" + re.escape(heading.clean) + _VALUE, re.I)
    values = pat.findall(row.clean)
    if len(values) != 1:
        return None
    other_words = words(row.clean) - words(heading.clean + " " + values[0])
    matches = []
    for p in rows:
        if (
            p.section != row.section
            or p.heading
            or p.start >= row.start
            or len(p.text) > 1500
            or _CONFLICT.search(p.clean)
            or _DENIED.search(p.clean)
            or _NEGATED.search(p.clean)
        ):
            continue
        for _, _, clause in sentences(p.clean):
            hits = tuple(pat.finditer(clause))
            if len(hits) != 1 or hits[0]["value"] != values[0]:
                continue
            hit = hits[0]
            if not _JUDGMENT.search(clause[: hit.start()]) or not _SUPPORT.match(clause[hit.end() :]):
                continue
            if len(other_words & words(clause)) < 2:
                continue
            matches.append(p)
    return (heading, matches[0]) if len(matches) == 1 else None
