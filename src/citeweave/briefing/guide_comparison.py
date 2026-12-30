"""Recover explicit comparisons in one authorized source, after normal lookup.

A measurement requires a co-occurring paragraph. A labelled list belongs to
its introduction, not to every item sharing the same heading. Neither proves
agreement with another source or makes measurements interchangeable.
"""

from __future__ import annotations

import re
from uuid import UUID

from . import extract
from .contract import Reading, ReadingFocus, ReadRequest
from .focus import (
    _QUANTITY,
    _QUOTED,
    _UNSUPPORTED,
    NEED_PAIR,
    VOCABULARY,
    _names,
    _terms,
    pattern,
    returning,
    route,
)
from .guide_scopes import _OTHER
from .guide_units import Guide, Paragraph, Pick, paragraphs
from .sources import Document

LOCAL_GAP = (
    "当前只读这份资料，还没找到能一起核对的原文。可以给出文中的名称或数值。要比较不同文件，请再选一份。"
)
_OTHER_SOURCE = re.compile(
    r"上(?:一)?[轮次场]|前一次|之前|以往|(?:另|其[他它]|其余|第[二三四2-4]|[两二三四几多2-4])一?(?:[份篇]|个(?:文件|来源|文档|报告|版本))|"
    r"(?:原|旧|新|前|后|另)一?(?:文件|材料|文档|报告|版本|草案)|[跨两多]文档|"
    r"\b(?:previous|earlier|other|another|across|files|papers|versions|documents|reports)\b",
    re.I,
)


def local(docs: tuple[Document, ...], request: ReadRequest, prior: Reading | None) -> bool:
    """Only the last, unresolved single-file question can reach this fallback."""
    q = request.question
    return (
        len(docs) == 1
        and docs[0].source.kind == "UNCLASSIFIED"
        and docs[0].source.format == "DOCX"
        and request.version_ids == (docs[0].source.version_id,)
        and not (request.header_checks or request.study or request.revision_columns or request.reply_to)
        and (
            prior is None
            and request.expected_head is None
            or prior is not None
            and request.expected_head == prior.id
            and request.thread_id == prior.thread_id
            and prior.effective_ids == request.version_ids
            and not prior.request.header_checks
        )
        and not any(rx.search(q) for rx in (_OTHER_SOURCE, _OTHER, _UNSUPPORTED, _QUOTED))
        and not returning(q)
    )


def _anchors(question: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    # Share the reader's measurement syntax and navigation vocabulary. Never
    # erase an unbound extra coordinate and answer an easier question.
    amounts = tuple(_QUANTITY.finditer(question))
    if any(question[: a.start()].rstrip().endswith(("+", "-", "−", "±")) for a in amounts):
        return (), ()
    clean = _QUANTITY.sub(" ", question)
    if re.search(r"(?<![A-Za-z0-9])\d+(?![A-Za-z0-9])", clean):
        return (), ()
    names = dict.fromkeys(_names(clean))
    known = {k: v for k, v in VOCABULARY.items() if pattern(v).search(clean)}
    topics = tuple(k for k in names if not any(pattern(v).fullmatch(k) for v in known.values()))
    values = tuple(dict.fromkeys(a[1] + a[2] for a in amounts))
    return (*topics, *known), values


def _shows(text: str, needed: tuple[re.Pattern[str], ...]) -> bool:
    # Do not rebind an unsigned quantity inside a larger, signed or prefixed one.
    for rx in needed:
        for hit in rx.finditer(text):
            if not hit[0][0].isdigit():
                break
            before = hit.start() - 1
            while before >= 0 and text[before].isspace():
                before -= 1
            if before < 0 or text[before] not in "+-−±":
                break
        else:
            return False
    return True


def _lists(doc: Document, focus: ReadingFocus, needed: tuple[re.Pattern[str], ...]) -> tuple[Pick, ...]:
    if not focus.terms:
        return ()
    items, _ = extract.candidates(doc, focus)
    chosen = []
    for initial in items:
        if not initial.direct or not initial.signal:
            continue
        item = extract._details(doc, initial)
        if not item.details or "清单未完整解析" in item.qualifiers:
            continue
        evidence = (item.body, *item.details)
        text = "\n".join(u.text for u in evidence)
        if not _shows(text, needed):
            continue
        # Preserve the original label and every subordinate item. A detached
        # title, even a perfect keyword hit, cannot supply missing conditions.
        units = (*[u for u in item.anchors if not u.level], *evidence)
        if any(not x.eligible or x.table or x.boundary for x in units):
            continue
        if any(b.pos != a.pos + 1 for a, b in zip(units, units[1:], strict=False)):
            continue
        rows = tuple(Paragraph((u.pos,), u.text, False, u.section) for u in units)
        chosen.append(Pick("原文清单与附带条件", rows))
    return tuple(chosen)


def within(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> Guide | None:
    if not local(docs, request, prior):
        return None
    view, issue = route(request, turn, prior, linked=True)
    if issue != NEED_PAIR or view.category or view.origin in ("cleared", "returned"):
        return None
    topics, values = _anchors(request.question)
    if view.origin == "continued" and not any(pattern(view.terms).fullmatch(t) for t in topics):
        return None
    if not 2 <= len(topics) + len(values) <= 6 or any(len(t) > 64 for t in (*topics, *values)):
        return None
    # Keep unit case. The older case-insensitive discovery regex would also
    # retrieve e.g. a megahertz reading for a millihertz query.
    needed = tuple(pattern(_terms(t)) for t in topics) + tuple(
        re.compile(pattern((q,)).pattern) for q in values
    )
    if len(values) >= 2:
        picks = tuple(
            Pick("同段出现的数值", (row,))
            for row in paragraphs(docs[0])
            if not row.heading and _shows(row.text, needed)
        )
        note = "以下原段同时提到这些数值。请核对各自的对象和条件，不能仅凭数值判断可比。"
    else:
        # A subject can introduce the list while the metric only occurs
        # in its children. Discover by either, require both on the same list.
        terms = tuple(t for name in topics for t in _terms(name))
        discovery = view.model_copy(update={"purpose": "find", "terms": terms})
        picks = _lists(docs[0], discovery, needed)
        note = "以下清单同时提到这些词。请留意研究范围、附加条件和未定事项。"
    if not picks:
        return None
    return Guide("、".join((*topics, *values)) + " · 文内对照", note, (picks,), "compare", terms=view.terms)
