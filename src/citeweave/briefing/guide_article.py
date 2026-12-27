"""Prefer the author's own scope, findings, rules and exceptions over topic counts."""

from __future__ import annotations

import re

from .focus import pattern
from .guide_units import Guide, Pick, Rows, excerpt, sentences

_RESULT = re.compile(r"\b(?:findings?|conclusions?|results?)\b|结论|研究结果|研究发现", re.I)
_ABSTRACT = re.compile(r"\babstract\b|^摘要", re.I)
_MOTIVE = re.compile(r"\b(?:rationale|motivation|justification|benefits?|advantages?)\b|理由|动机|优势", re.I)
# Require a comparative predicate in the same sentence as both arguments.
_RELATION = re.compile(
    r"\b(?:than|outperform\w*|versus|compared (?:with|to)|in contrast (?:with|to)|"
    r"evolv\w* (?:to|towards?)|transition\w* (?:to|from)|instead of|in comparison with)\b"
    r"|相较|相比|优于|不同于|低于|高于|演变为|发展为",
    re.I,
)
_HEADLINE = re.compile(r"^(?:(?:in |to )?(?:summary|overall|conclusion|conclude)|综上|总之|总结)", re.I)
_AIM = re.compile(
    r"\b(?:this (?:paper|article|review|study)|we (?:review|study|investigate|report|evaluate|examine)|"
    r"in this (?:paper|article|study))\b|本文|本研究",
    re.I,
)
_SCOPE = re.compile(
    r"\b(?:policy|guideline|rule|requirement)s? appl(?:y|ies) to\b|(?:政策|规则|规定)适用于", re.I
)
_EXCEPTION = re.compile(
    r"\b(?:grant(?:ed|s)?|allow(?:ed|s)?|make|approve)\s+(?:an? )?exceptions?\b|例外情形|可.{0,10}豁免", re.I
)
_RULE = re.compile(r"\b(?:must|shall|prohibit\w*|mandatory|required to)\b|不得|必须|应当", re.I)
_DIVIDER = re.compile(r"[=~_.*#-]{2,}")


def _study(rows: Rows, names: tuple[str, ...]) -> tuple[Pick, Pick] | None:
    """One audience-facing takeaway and its immediate scope, in source order on ties."""
    headings = {r.start: r for r in rows if r.heading and _RESULT.search(r.text)}
    patterns = tuple(pattern((name,)) for name in names)
    choices = []
    for r in rows:
        if r.heading or r.section not in headings:
            continue
        h = headings[r.section]
        for first, last, clause in sentences(r.text):
            if not _RELATION.search(clause) or not all(p.search(clause) for p in patterns):
                continue
            # Prefer an explicit author summary to our own choice. A sentence
            # contrasting the two items is stronger than co-occurrence.
            score = (_HEADLINE.search(clause.strip()) is not None, len(clause) <= 440)
            choices.append((score, h, r, first, last))
    if not choices:
        return None
    _, title, row, first, last = max(choices, key=lambda t: t[0])
    return excerpt("原文章节", title), excerpt("作者的比较", row, first, last, "finding")


def _scope(rows: Rows) -> Pick | None:
    # An abstract sometimes precedes the first styled heading.
    first = next((r.start for r in rows if r.heading), -1)
    allowed = {r.start for r in rows if r.heading and (_ABSTRACT.search(r.text) or _RESULT.search(r.text))}
    for r in rows:
        if r.heading or not (r.start < first or r.section in allowed):
            continue
        parts = list(sentences(r.text))
        for i, (start, end, sentence) in enumerate(parts):
            if not _AIM.search(sentence):
                continue
            # Keep the immediate method or qualification, not a detached subject.
            for _, stop, detail in parts[i + 1 : i + 3]:
                if stop - start > 630 or not re.match(
                    r"(?:more specifically|in particular|for this purpose|we use|additionally|including|具体|为此)",
                    detail,
                    re.I,
                ):
                    break
                end = stop
            return excerpt("作者研究了什么", r, start, end)
    return None


def _rule(rows: Rows, question: str) -> Guide | None:
    scopes = [r for r in rows if not r.heading and _SCOPE.search(r.text)]
    if not scopes:
        return None
    if re.search(r"例外|豁免|exception|exempt", question, re.I):
        exception = next((r for r in rows if not r.heading and _EXCEPTION.search(r.clean)), None)
        if not exception:
            return None
        return Guide(
            "谁可以批准例外",
            "是否适用要同时核对批准人和例外情形。",
            ((excerpt("权限与限制", exception),),),
            "find",
        )
    main = next(
        (r for r in rows if r.start > scopes[0].start and not r.heading and _RULE.search(r.clean)), None
    )
    if not main:
        return None
    return Guide(
        "政策约束了谁，通常怎么做",
        "先看适用范围，再看正文的强制要求。条款后列举的对象可在原文中展开。",
        ((excerpt("适用范围", scopes[0]), excerpt("一般要求", main)),),
        suggestions=("有哪些例外？",) if any(_EXCEPTION.search(r.clean) for r in rows) else (),
    )


def _change(rows: Rows, why: bool) -> Guide | None:
    heading = {r.start: r.clean for r in rows if r.heading}
    lead = next(
        (
            r
            for r in rows
            if not r.heading
            and _ABSTRACT.search(heading.get(r.section, ""))
            and re.search(r"\b(?:change[ds]?|propos\w*|replac\w*)\b|提议|变更", r.text, re.I)
        ),
        None,
    )
    if not lead:
        return None
    benefits = [
        r
        for r in rows
        if not r.heading and _MOTIVE.search(heading.get(r.section, "")) and not _DIVIDER.fullmatch(r.clean)
    ]
    if not why:
        return Guide(
            "提案要改变什么",
            "以下是作者在摘要中提出的安排。实际执行情况需另查。",
            ((excerpt("提议与适用范围", lead, kind="proposal"),),),
            suggestions=("作者给出的理由是什么？",) if benefits else (),
        )
    if not benefits:
        return None
    first = benefits[0]
    items = [excerpt("对应提议", lead, kind="proposal"), excerpt("作者的理由", first)]
    if first.clean.endswith((":", "：")):
        for r in benefits[1:4]:
            if not r.follows(items[-1].rows[-1]) or not re.match(r"[-*•]\s+", r.clean):
                break
            items.append(excerpt("预期作用", r))
        if len(items) == 2:
            return None
    return Guide(
        "作者为什么建议这样改",
        "这里列出原文中的动机和预期收益，是否实现还需要运行或实施数据。",
        (tuple(items),),
        "find",
        continued=True,
    )


def _same_finding(rows: Rows, positions: tuple[tuple[int, ...], ...]) -> Guide | None:
    if len(positions) != 2:
        return None
    by_at = {r.at: r for r in rows}
    h, r = (by_at.get(positions[i]) for i in range(2))
    if h is None or r is None or r.section != h.start or not h.heading or r.heading:
        return None
    found = next(((a, b) for a, b, s in sentences(r.text) if _RELATION.search(s)), None)
    if not found:
        return None
    # Keep the entire paragraph where several results could be confused.
    return Guide(
        "这项比较适用于什么条件",
        "沿用上一答的章节和结果段。比较范围以标题、场景和正文中的限制为准。",
        ((excerpt("条件所在小节", h), excerpt("结论及上下文", r, kind="finding")),),
        "find",
        continued=True,
    )


def article(
    rows: Rows,
    question: str,
    names: tuple[str, ...],
    *,
    overview: bool,
    why: bool,
    selected: tuple[tuple[int, ...], ...],
) -> Guide | None:
    if not rows:
        return None
    if selected and not names and re.search(r"条件|什么情况|适用范围|under what|conditions?", question, re.I):
        return _same_finding(rows, selected)
    if len(names) == 2 and re.search(
        r"比较|对比|区别|变化|差别|差异|不同|差距|compare|differ|versus|\bvs\b", question, re.I
    ):
        pair = _study(rows, names)
        if not pair:
            return None
        warning = (
            "这段支持一项变化，无法据此给所有变化排出唯一第一。"
            if re.search(r"最|best|top|most", question, re.I)
            else "只比较这一段中的对象和条件，不能推及所有情形。"
        )
        return Guide("同一文档中的比较", warning, (pair,), "compare", ("这个结论有哪些适用条件？",), names)
    if not names and (overview or re.search(r"例外|豁免|exception|exempt", question, re.I)):
        if out := _rule(rows, question):
            return out
    if not names and (
        overview
        or why
        or re.search(r"(?:改成|改为|调整为|什么变化)|what (?:is )?(?:changed|proposed)", question, re.I)
    ):
        if out := _change(rows, why):
            return out
    if not overview or why or len(names) > 1:
        return None
    scope = _scope(rows)
    finding = _study(rows, ())
    if (
        not scope
        or not finding
        or any(not pattern((name,)).search(rows[0].text + " " + scope.rows[0].text) for name in names)
    ):
        return None
    return Guide(
        "研究问题和一项主要发现",
        "按论文的研究范围和结果章节选读。作者的比较或预测只适用于文中的条件。",
        ((scope, *finding),),
        suggestions=("这一结论适用于什么条件？",),
        terms=names,
    )
