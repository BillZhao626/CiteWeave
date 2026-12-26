"""Bring a separately authored qualification next to the passage it qualifies.

Never splice an exception into a quotation or transfer it between editions.
Only a unique, complete sibling section may supply an additional passage.
"""

from __future__ import annotations

import re

from citeweave.retrieval import tokenize

from .contract import PROSE_FORMATS, ReadingFocus
from .outline import authored
from .sources import Document, Unit

RELATED = "另列条款"
_HEADING = re.compile(
    r"(?:适用)?例外(?:情况|情形|条款|规定)?|特殊(?:情况|情形|规定)|豁免(?:情形|条款)?|补充条件|exceptions?",
    re.I,
)
_MODIFIER = re.compile(r"仅|不|限|必须|不得|禁止|需|可以|只|须|允许|可凭|应当|严禁|不可|每人|例外|除外")
_NEXT = re.compile(r"^(?:上述|此时|此类|但|还须|并须|同时|申请时|办理时|前述|若未|如未)")


def _split_boundary(text: str, word: str) -> bool:
    """The overlap starts inside an earlier token, e.g. the last
    character of a pronoun followed by an intact verb. Shrinking a whole
    noun just because its suffix occurs somewhere else is not allowed.
    """
    tokens = tokenize(text)
    return any(
        len(left) > 1 and left.endswith(word[0]) and right == word[1:] and left + right in text
        for left, right in zip(tokens, tokens[1:])
    )


def _same(term: str, question: str, first: str, other: str) -> bool:
    if term in other:
        return True
    # Avoid loading the segmenter on the hot path. Both the question and
    # first paragraph must support *the same* word boundary repair.
    return (
        len(term) >= 3
        and term in question
        and term[1:] in other
        and _split_boundary(question, term)
        and _split_boundary(first, term)
        and term[1:] in tokenize(other)
    )


def companion(doc: Document, focus: ReadingFocus, question: str, main: Unit) -> tuple[Unit, ...]:
    if (
        doc.source.kind != "UNCLASSIFIED"
        or doc.source.format not in PROSE_FORMATS
        or doc.source.gaps
        or focus.target != "passage"
        or focus.purpose not in ("find", "compare")
        or focus.category
        or focus.aspects
        or focus.refinements
        or len(focus.terms) != 1
        or main.section is None
        or main.boundary
        or not _MODIFIER.search(main.text)
    ):
        return ()
    term = focus.terms[0]
    if not 2 <= len(term) <= 36 or term not in main.text:
        return ()
    sections = authored(doc)
    parent = next((s for s in sections if s.heading.pos == main.section), None)
    if not parent or not parent.unique or _HEADING.fullmatch(parent.heading.text.strip()):
        return ()
    linked = []
    for area in sections:
        h = area.heading
        if (
            not area.unique
            or area.parent != parent.parent
            or h.level != parent.heading.level
            or not _HEADING.fullmatch(h.text.strip())
            or not 1 <= area.body <= 4
        ):
            continue
        parts = doc.units[h.pos : area.end]
        if (
            len(parts) != area.body + 1
            or any(
                not u.eligible or u.table or u.boundary or len(u.text) > 820 or not u.text.strip()
                for u in parts
            )
            or any(u.level or u.section != h.pos for u in parts[1:])
            or not _same(term, question, main.text, parts[1].text)
            or any(term not in row.text and not _NEXT.match(row.text.strip()) for row in parts[2:])
        ):
            continue
        linked.append(parts)
    return linked[0] if len(linked) == 1 else ()
