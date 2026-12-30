"""Evidence from a comparison belongs to the pair, not its first number.

This path only navigates original paragraphs. It never uses a saved answer as
authority for a measurement, performs unit conversions or assumes that two
occurrences of a symbol describe an interchangeable quantity.
"""

from __future__ import annotations

import re
from collections import Counter
from uuid import UUID

from .choice import _SWITCH
from .contract import Reading, ReadingFocus, ReadRequest
from .focus import _QUANTITY, _REFER, _REPLACEMENT, _wanted, route
from .guide_comparison import _anchors, local
from .guide_relations import _CONFLICT
from .guide_units import Guide, Paragraph, Pick, Rows, excerpt, paragraphs, sentences
from .quantity import _locations, asked_value
from .sources import Document, matches_unit

# A request for an unnamed alternative lacks an object. It does not
# identify a different member, metric, trial or source by itself.
_ALTERNATIVE = re.compile(r"另(?:一|外)|其[他它余]|\b(?:other|another|different)\b", re.I)


def _eligible(docs: tuple[Document, ...], request: ReadRequest, prior: Reading) -> bool:
    q = request.question
    return (
        local(docs, request, prior)
        and not prior.choice
        and not prior.request.reply_to
        and prior.request.version_ids == request.version_ids
        and _REFER.search(q) is not None
        and not _SWITCH.search(q)
        and _wanted(q) == q
        and not _REPLACEMENT.search(q)
        and not _CONFLICT.search(q)
    )


def uncertainty(request: ReadRequest, prior: Reading | None, turn: UUID, focus: ReadingFocus) -> str:
    """Reject lossy changes before the ordinary locator can reuse a number."""
    if (
        prior is None
        or prior.guide_revision not in ("within-document-v1", "comparison-context-v1")
        or prior.request.version_ids != request.version_ids
        or request.thread_id != prior.thread_id
        or request.expected_head != prior.id
        or request.reply_to
        or request.header_checks
        or request.study
        or request.revision_columns
        or focus.origin in ("cleared", "returned")
        or not any(_QUANTITY.fullmatch(t) for t in prior.focus.terms)
    ):
        return ""
    q = request.question
    # The discovery regex can match inside a signed value, range or ratio.
    # Require a second, lossless parse of each proposed measurement.
    spans = {span for _, span in _locations(q)}
    if any(match.span() not in spans for match in _QUANTITY.finditer(q)):
        return "不能把含符号、范围或复合单位的读数按单个正数查找。未沿用之前的数值，请回原文核对完整写法。"
    if focus.origin != "continued":
        return ""
    if _CONFLICT.search(q):
        return "新条件还没有原文依据。请给出要核对的实际测量项，上轮数据不作为这个条件下的结果。"
    if _ALTERNATIVE.search(q):
        fresh, issue = route(request, turn, None, linked=True)
        if issue or not fresh.terms:
            return "还不确定要换到哪个对象。请给出名称或一项读数，也可以从历史里打开对应的对照。"
    if _SWITCH.search(q) or _REPLACEMENT.search(q) or _wanted(q) != q:
        fresh, issue = route(request, turn, None, linked=True)
        if issue or not fresh.terms:
            return "已停止沿用上次的对照。请写出更正后的对象或读数，之前的回答仍可回看。"
    return ""


def independent_reading(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    focus: ReadingFocus,
) -> ReadingFocus | None:
    """Stop an isolated unit left over from a measurement acting as a topic."""
    if (
        prior is None
        or focus.origin != "continued"
        or focus.purpose != "find"
        or len(focus.terms) != 1
        or focus.terms != prior.focus.terms
        or prior.focus.origin != "explicit"
        or prior.focus.category
        or not _eligible(docs, request, prior)
    ):
        return None
    old = prior.request.question
    unit = focus.terms[0]
    new = asked_value(request.question)
    if not new:
        return None
    if prior.guide_revision == "within-document-v1":
        # An explicitly named member belongs to the original comparison.
        if new.location(old) is not None:
            return None
    else:
        spans = [span for value, span in _locations(old) if value.unit == unit]
        if (
            prior.focus.target
            or new.unit == unit
            or not spans
            or not all(
                any(lo <= match.start() < hi for lo, hi in spans)
                for match in re.finditer(re.escape(unit), old)
            )
        ):
            return None
    fresh, issue = route(request, turn, None, linked=True)
    names, values = _anchors(request.question)
    if not issue and not names and len(values) == 1 and fresh.terms == values and fresh.purpose == "find":
        return fresh
    return None


# Require a literal repeated spelling with the same final word and case of
# the symbol, not a guessed long form. A matching symbol alone is ambiguous.
_SYMBOL = re.compile(r"(?P<word>[^\W\d_]+)\s*[(（](?P<tag>[A-Za-z][A-Za-z0-9]*)[)）]")
_ASSIGNED = re.compile(r"(?<!\w)([A-Za-z][A-Za-z0-9]*)\s*=\s*[+-]?\d")


def _symbols(line: str):
    for match in _SYMBOL.finditer(line):
        yield match["word"].casefold(), match["tag"]


def _related(selected: Rows, rows: Rows) -> tuple[Pick, ...]:
    """Use only notation the author actually assigned in the quoted result."""
    wanted = set()
    for row in selected:
        assignments = Counter(_ASSIGNED.findall(row.text))
        wanted.update(pair for pair in _symbols(row.text) if assignments[pair[1]] > 1)
    if not wanted:
        return ()
    used = {p.start for p in selected}
    result = []
    for row in rows:
        if row.heading or row.start in used:
            continue
        found = sorted(wanted.intersection(_symbols(row.text)))
        if not found:
            continue
        labels = "、".join(tag for _, tag in found)
        # The displayed interval is an exact sentence, not a paraphrase.
        # Include every matching sentence, without stitching fragments.
        spans = [
            (start, stop) for start, stop, text in sentences(row.text) if wanted.intersection(_symbols(text))
        ]
        if spans:
            result.append(excerpt(labels, row, spans[0][0], spans[-1][1], "mention"))
    return tuple(result)


def _passage(row: Paragraph, values: tuple[str, ...], role: str) -> Pick:
    """Focus on the readings but keep the paragraph as the unit of citation."""
    hits = [m.span() for m in _QUANTITY.finditer(row.text) if m[1] + m[2] in values]
    if not hits:
        return Pick(role, (row,))
    lines = list(sentences(row.text))
    at = [i for i, (a, b, _) in enumerate(lines) if a < hits[-1][1] and b > hits[0][0]]
    if not at:
        return Pick(role, (row,))
    # One complete sentence on either side keeps the immediate comparison
    # and its qualifications in view. All source spans remain available.
    return excerpt(role, row, lines[max(0, at[0] - 1)][0], lines[min(len(lines) - 1, at[-1] + 1)][1])


def continued(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> Guide | None:
    if prior is None or prior.guide_revision != "within-document-v1" or not _eligible(docs, request, prior):
        return None
    focus, issue = route(request, turn, prior, linked=True)
    if (
        issue
        or focus.origin != "continued"
        or focus.purpose != "find"
        or focus.category
        or uncertainty(request, prior, turn, focus)
    ):
        return None
    names, values = _anchors(prior.request.question)
    if names or len(values) != 2 or prior.focus.terms != values[:1]:
        return None
    query = request.question
    asked, member = _anchors(query)
    if (
        asked
        or len(member) > 1
        or not set(member) <= set(values)
        or re.search(r"\d", _QUANTITY.sub("", query))
        or (member and not asked_value(query))
    ):
        return None
    if not all(matches_unit(docs[0], ref) for ref in prior.references):
        return None
    rows = paragraphs(docs[0])
    whole = {row.at: row for row in rows if not row.heading}
    refs = {ref.label: ref.ordinal for ref in prior.references}
    selected = []
    for point in prior.documents[0].points:
        paragraph = whole.get(tuple(refs.get(label, -1) for label in point.labels))
        if paragraph is None or not set(values) <= {m[1] + m[2] for m in _QUANTITY.finditer(paragraph.text)}:
            return None
        selected.append(paragraph)
    if not selected:
        return None

    # Show a compact complete comparison first. Keep all other contexts
    # separately available; a shorter passage isn't stronger evidence.
    def compact(row: Paragraph) -> tuple[int, int]:
        together = any(
            set(values) <= {m[1] + m[2] for m in _QUANTITY.finditer(line)}
            for _, _, line in sentences(row.text)
        )
        return int(not together), len(row.text)

    selected.sort(key=compact)
    picks = tuple(
        _passage(row, values, "上轮读数" if i == 0 else "上轮其他原段") for i, row in enumerate(selected)
    )
    links = _related(tuple(selected), rows)
    note = (
        "沿用上轮的两项读数。下方列出同篇出现这些指标的原句，口径请对照原文。"
        if links
        else "按上轮两项读数定位。请核对原文中的比较对象和实验条件。"
    )
    pair = "、".join(values)
    return Guide(f"接着核对 · {pair}", note, (picks + links,), "find", terms=values, continued=True)
