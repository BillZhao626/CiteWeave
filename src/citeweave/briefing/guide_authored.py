"""Find the comparison the author labelled, without assuming what it proves.

The question can name just the subject. Only this file's own prose supplies
the options. Multiple competing passages leave the original gap in place.
"""

from __future__ import annotations

import re
from uuid import UUID

from .contract import Reading, ReadRequest
from .focus import _QUANTITY, NEED_PAIR, _terms, _wanted, pattern, route
from .guide_comparison import _anchors, _shows, local
from .guide_units import Guide, Paragraph, Pick, Rows, paragraphs
from .sources import Document

# This tests the *source*, not the user's intent. An arbitrary difference,
# change or use of the word "previous" does not name a comparison.
_COMPARISON = re.compile(r"\b(?:compare[ds]?|comparing|comparisons?|versus|vs)\b|比较|对比", re.I)
_PAIR = re.compile(r"(?:\d+(?:\.\d+)*\.?\s+)?([^\W\d_][\w-]*)\s+(?:versus|vs\.?)\s+([^\W\d_][\w-]*)", re.I)


def _prose(row: Paragraph) -> bool:
    # An unstyled title or a table caption can be a text paragraph too.
    # Require a closed sentence before offering even a lookup lead.
    return not row.heading and row.text.rstrip().endswith((".", "。", "!", "！", "?", "？"))


def _section(rows: Rows, title: Paragraph, body: Paragraph, anchor: re.Pattern[str]) -> tuple[Pick, ...]:
    if (
        not title.heading
        or not _COMPARISON.search(title.text)
        or not _prose(body)
        or body.section != title.section
        or title.section is None
        or not body.follows(title)
    ):
        return ()
    point = Pick("作者的对比小节 · 标题和首段", (title, body))
    pair = _PAIR.fullmatch(title.clean)
    if pair and pair[1].casefold() != pair[2].casefold():
        # The result section can omit both definitions. Require both names
        # again in the author's discussion, then look for the first section
        # introducing them together with the subject. Skip cover material.
        sides = tuple(pattern((name,)) for name in pair.groups())
        if not _shows(body.text, sides):
            return ()
        for row in rows:
            if row.start >= title.start:
                break
            if _prose(row) and row.section is not None and _shows(row.text, (anchor, *sides)):
                return Pick("前文同时提到两者的段落", (row,)), point
    return (point,) if anchor.search(body.text) else ()


def _locate(rows: Rows, anchor: re.Pattern[str], measured: bool, continued: bool) -> tuple[Pick, ...]:
    if measured:
        # Search for this exact coordinate, even if adjacent paragraphs
        # appear related. A repeated value is not a unique address.
        matches = [p for p in rows if _shows(p.text, (anchor,))]
        if len(matches) != 1 or not _prose(matches[0]):
            return ()
        return (Pick("含所问数值的正文", (matches[0],)),)

    # Avoid guessing between competing pairs or scanning back once per heading.
    if sum(1 for p in rows if p.heading and _PAIR.fullmatch(p.clean)) > 1:
        return ()
    chosen: tuple[Pick, ...] = ()
    for title, body in zip(rows, rows[1:], strict=False):
        found = _section(rows, title, body, anchor)
        if found:
            if chosen:
                return ()
            chosen = found
    if chosen or continued:
        return chosen

    matches = [p for p in rows if _prose(p) and anchor.search(p.text) and _COMPARISON.search(p.text)]
    return (Pick("文中提到对比的段落", (matches[0],)),) if len(matches) == 1 else ()


def authored(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> Guide | None:
    if not local(docs, request, prior):
        return None
    view, issue = route(request, turn, prior, linked=True)
    q = request.question
    if issue != NEED_PAIR or view.category or _wanted(q) != q or not view.terms:
        return None
    topics, values = _anchors(q)
    continued = view.origin == "continued"
    if continued:
        if (
            not prior
            or not prior.references
            or prior.focus.origin != "explicit"
            or len(view.terms) != 1
            or _QUANTITY.fullmatch(view.terms[0])
            or topics
            or values
            or re.search("[a-zA-Z0-9]", q)
        ):
            return None
        anchor = pattern(view.terms)
    elif view.origin == "explicit" and len(topics) + len(values) == 1:
        topic = (topics or values)[0]
        if values and len(_QUANTITY.findall(q)) != 1:
            return None
        if len(topic) > 64 or not pattern(view.terms).fullmatch(topic):
            return None
        anchor = re.compile(pattern((topic,)).pattern) if values else pattern(_terms(topic))
    else:
        return None
    picks = _locate(paragraphs(docs[0]), anchor, bool(values), continued)
    if not picks:
        return None
    return Guide(
        view.topic + " · 文内对照",
        "以下是本篇原文。请核对比较对象和试验条件，不能由此认定两组结果可直接比较。",
        (picks,),
        "compare",
        terms=view.terms,
        continued=continued,
    )
