"""Anchor a meeting question on an actual heading, then compare bounded statements.

Only self-described reports with a unique chapter, source and edition qualify.
A mentioned meeting is not a technical search term. Keep a finding, its
alternatives and all qualifying notes together, or abstain on that finding.
"""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass

from .contract import Reading
from .focus import _SUMMARY, VOCABULARY, pattern
from .guide_scopes import Paper
from .guide_units import Guide, Paragraph, Pick, Rows, excerpt

_REPORT = re.compile(r"\b(?:reports?|minutes|proceedings)\b|会议纪要|会议记录|会议报告", re.I)
_EDITION = re.compile(r"#\s*(\d+[a-z]*)(?![\w.-])", re.I | re.ASCII)
# These dates are read from English report headers. The server locale is
# neither a source field nor part of the stored reader revision.
_MONTHS = "January February March April May June July August September October November December".split()
_MONTH_NAME = r"\b(" + "|".join(_MONTHS) + r")\b"
_DATE = re.compile(
    _MONTH_NAME + r"\s+(\d{1,2})(?:st|nd|rd|th)?"
    r"(?:\s*(?:to|[-~–—])\s*(\d{1,2})(?:st|nd|rd|th)?)?\s*,?\s+(\d{4})\b",
    re.I,
)
_MARK = re.compile(r"^(?:agreement|decision|resolution|共识|决议|决定)\s*[:：]?$", re.I)
_OPTION = re.compile(r"^(?:option|alternative|方案|选项)\s*[\w.-]{1,10}\s*[:：]\s*(.+)$", re.I)
_NOTE = re.compile(r"^(?:note|qualification|exception|注|例外)\s*\d*\s*[:：]", re.I)
_CHOICE = re.compile(
    r"\b(?:select(?:ed|ion|ing)?|cho(?:ose|sen)|short[- ]?list(?:ed)?)\b.+\b(?:options?|alternatives?|following)\b",
    re.I,
)
_FOLLOW = re.compile(
    r"(?:待定|待确认|待核实|还需|\b(?:depends? on|pending|needs? to be|requires?|subject to|to be confirmed|ffs)\b)",
    re.I,
)
_CONDITIONAL = re.compile(
    r"\b(?:clarify\w*|determine|assess\w*|identify\w*|evaluate|decide)\s+whether\b.+?\bif\b.+?\b(?:recommend\w*|select\w*|choose|adopt\w*)\b",
    re.I,
)
_NEGATED = re.compile(r"\b(?:not|never|no|cancelled|withdrawn|abandoned|rejected)\b|未同意|撤销|否决", re.I)
_EVENT = re.compile(r"\b[A-Za-z][A-Za-z0-9-]*\s*#\s*\d+[a-z]*\b", re.ASCII)
# Bind two endpoints to one literal dimension, not just a shared number.
_SPAN = re.compile(
    r"(?<![\d.-])(\d{1,8})\s*[-~–～]\s*(\d{1,8})\s+(?:([A-Z][A-Z0-9-]{1,14})\s+)?([a-z]{1,12})\b", re.ASCII
)
_CODE = re.compile(r"(?<![\w-])[A-Z][A-Z0-9-]{1,14}(?![\w-])", re.ASCII)
_SMALL = re.compile(r"(?:小|短|窄|较低|\b(?:smaller|shorter|small|short|low)\b)", re.I)
_LARGE = re.compile(r"(?:大|长|宽|较高|\b(?:larger|longer|large|long|high)\b)", re.I)
_BACK = re.compile(r"上次|上一次|上一场|上回|前一次|上个|previous|earlier", re.I)


@dataclass(frozen=True)
class Interval:
    name: str
    low: int
    high: int
    unit: str

    @property
    def label(self) -> str:
        return f"{self.low}–{self.high} {self.unit} 的 {self.name}"


def _interval(text: str) -> Interval | None:
    ranges = list(_SPAN.finditer(text))
    if len(ranges) != 1:
        return None
    m = ranges[0]
    prefix = text[: m.start()].rsplit(",", 1)[-1]
    matches = _CODE.findall(prefix)
    name = m[3] or (matches[-1] if matches else "")
    low, high = int(m[1]), int(m[2])
    if not name or high <= low:
        return None
    return Interval(name, low, high, m[4])


@dataclass(frozen=True)
class Report:
    page: Paper
    serial: str
    family: str
    date: tuple[int, int] | None
    when: Paragraph | None

    def section(self, term: str) -> Paragraph | None:
        matches = [r for r in self.page.rows if r.heading and r.clean.casefold() == term.casefold()]
        return matches[0] if len(matches) == 1 else None

    def cover(self, heading: Paragraph) -> tuple[Pick, ...]:
        result = [excerpt("题名与文件性质", self.page.head.title, kind="identity")]
        if self.when:
            result.append(excerpt("会议日期", self.when, kind="identity"))
        result.append(excerpt("所读章节", heading, kind="identity"))
        return tuple(result)

    @property
    def label(self) -> str:
        kind = "报告草案" if re.search(r"draft|草案|初稿", self.page.head.subject, re.I) else "会议材料"
        return f"#{self.serial} {kind}"


def _report(p: Paper) -> Report | None:
    title = p.head.subject
    serials = _EDITION.findall(title)
    if not _REPORT.search(title) or len(serials) != 1:
        return None
    family = _EDITION.sub("", re.sub(r"\s+v\d+(?:\.\d+)*\s*$", "", title, flags=re.I)).strip().casefold()
    covers = [r for r in p.rows if p.head.title.start < r.start < p.head.purpose.start]
    month_mentions = [r for r in covers for _ in re.finditer(_MONTH_NAME, r.clean, re.I)]
    date = None
    when = None
    if len(month_mentions) == 1 and (m := _DATE.search(month_mentions[0].clean)):
        year, month = int(m[4]), _MONTHS.index(m[1].title()) + 1
        if (
            year > 0
            and 1 <= int(m[2]) <= int(m[3] or m[2]) <= monthrange(year, month)[1]
            and len(re.findall(r"\b\d{4}\b", month_mentions[0].clean)) == 1
        ):
            when, date = month_mentions[0], (year, month)
    return Report(p, serials[0], family, date, when)


def _body(report: Report, section: Paragraph) -> Rows:
    return tuple(r for r in report.page.rows if r.section == section.start and not r.heading)


def _choices(rows: Rows):
    for i, r in enumerate(rows[:-1]):
        lead = rows[i + 1]
        if not (_MARK.fullmatch(r.clean) and lead.follows(r) and _CHOICE.search(lead.clean)):
            continue
        if _NEGATED.search(lead.clean):
            continue
        found = []
        notes = []
        previous = lead
        for next_row in rows[i + 2 :]:
            if not next_row.follows(previous):
                break
            if _NEGATED.search(next_row.clean) and (
                _OPTION.match(next_row.clean) or _NOTE.match(next_row.clean)
            ):
                notes.clear()
                break
            if _OPTION.match(next_row.clean) and not notes:
                found.append(next_row)
            elif _NOTE.match(next_row.clean):
                notes.append(next_row)
            else:
                break
            previous = next_row
        # An explicit note after the final option closes the list and carries
        # the unresolved dependency. A quotation cut off at an object is unsafe.
        if len(found) >= 2 and notes and any(_FOLLOW.search(n.clean) for n in notes):
            yield (r, lead, *found, *notes)


def _pending(rows: Rows) -> list[tuple[Paragraph, Interval]]:
    return [
        (r, params)
        for r in rows
        if _CONDITIONAL.search(r.clean) and not _NEGATED.search(r.clean) and (params := _interval(r.clean))
    ]


def _effect(r: Paragraph, b: Interval) -> str:
    at = _EVENT.findall(r.clean)
    due = f"{at[0]} 要" if len(at) == 1 else "还要"
    defects = re.search(
        r"\b(?:drawbacks?|limitations?|disadvantages?)\s+of\s+((?:[A-Z][A-Z0-9-]*\s+){1,3}(?:[a-z]+)?)\b",
        r.clean,
    )
    issue = (
        f"先核实 {defects[1].strip()} 的缺点是否有充分依据"
        if defects and re.search(r"\bjustifi\w+", r.clean, re.I)
        else "先确认文中列出的前提"
    )
    return f"对于 {b.label}，{due}{issue}。如果成立，再讨论推荐哪种方案。"


def _choice_text_v4(choices: Rows) -> str:
    """A value cannot be displayed as an attribute of the wrong thing.

    Omit shorthand if the selected quantity, applicability or scheduled
    decision is missing. The full source including its options is always shown.
    """
    text = choices[1].clean
    events = _EVENT.findall(text)
    values = [m[1] for n in choices[2:] if (m := _OPTION.fullmatch(n.clean))]
    subject = re.search(
        r"\bfor\s+([A-Z][A-Z0-9-]+)\s+with\s+([a-z]+(?: [a-z]+){0,3}?)\s+(?:larger|higher|greater|more)\s+than\b",
        text,
    )
    study = re.match(r"For the study of ([A-Za-z0-9-]+(?: [A-Za-z0-9-]+){0,4}) for\b", text)
    bound = re.findall(r"\b(?:larger|greater|higher|more) than\s+(\d+)\s*([a-zA-Z]{1,12})\b", text)
    attribute = re.search(
        r",\s+the ([a-zA-Z-]+(?: [a-zA-Z-]+){0,6})\s+(?:is|will be)\s+(?:down[- ]?)?selected from\b", text
    )
    if (
        subject
        and attribute
        and len(bound) == len(events) == 1
        and all(re.fullmatch(r"\d{1,10}", z) for z in values)
        and any(re.search(r"\bneeds? to be confirmed\b", z.clean, re.I) for z in choices[2:])
    ):
        number, unit = bound[0]
        context = f"关于 {study[1]}，" if study else ""
        dependency = any(
            re.search(r"\bnecessity of\b.+\bneeds? to be confirmed by other\b", z.clean, re.I)
            for z in choices[2:]
        )
        caution = "这项需求还要由其他方面确认。" if dependency else "附注中还有待确认的条件。"
        return (
            context + f"{subject[1]} 的 {subject[2]} 超过 {number} {unit} 时，"
            f"{events[0]} 将从 {'、'.join(values)} 中选择 {attribute[1]}。" + caution
        )
    return "材料列出了一组选项。具体适用条件和保留意见见原文。"


# Numeric shorthand is a lossy projection. Parse a whole proposition before
# moving a degree, a deadline or a value into its own slot. In particular,
# "only after", an extra limit and a second owner must not fit these slots.
_GREATER = r"(?:greater|higher|larger|more) than "
_SCHEDULED = re.compile(
    r"[Ff]or (?:the (?:study of (?P<study>[\w-]+(?: [\w-]+){0,4})|choice) for )?"
    r"(?P<subject>[A-Z][A-Z0-9-]+) with (?P<field>[a-z]+(?: [a-z]+){0,3}) "
    + _GREATER
    + r"(?:(?P<gloss>[A-Z][\w-]* range) \(i\.e\., "
    + _GREATER
    + r")?(?P<value>\d{1,10}) *(?P<unit>[a-zA-Z]{1,12})(?(gloss)\)), "
    r"the (?P<attribute>[a-z-]+(?: [a-z-]+){0,6}) (?:is|will be) (?:down[- ]?)?"
    r"selected from the following (?:options|alternatives) (?:in|at) "
    r"(?P<event>" + _EVENT.pattern + r")\.?",
    re.ASCII,
)
_CONFIRMATION = re.compile(
    r"Note: The (?:need for|necessity of) (?P<requirement>[\w-]+(?: [\w-]+){0,11}) needs to be confirmed"
    r"(?: separately| independently| by (?P<reviewer>[\w-]+(?: [\w-]+){0,4}(?:\(s\))?))?\.?",
    re.ASCII,
)
_QUALIFIER = re.compile(
    r"\b(?:and|or|except|if|unless|without|excluding|only|after|before|pending|until|but|instead)\b",
    re.I,
)


def numeric_options(choices: Rows) -> tuple[re.Match[str], re.Match[str], tuple[str, ...]] | None:
    """Parse a closed group from _choices, with no implicit unit or deadline."""
    lead = _SCHEDULED.fullmatch(choices[1].clean)
    note = _CONFIRMATION.fullmatch(choices[-1].clean)
    if (
        not lead
        or not note
        or _QUALIFIER.search(lead[0])
        or _QUALIFIER.search(note[0])
        or "for" in lead["attribute"].split()
    ):
        return None
    values = []
    labels = set()
    for row in choices[2:-1]:
        option = re.fullmatch(r"(?:Option|Alternative) (\w{1,10}): (\d{1,10})", row.clean, re.ASCII)
        if not option or option[1].casefold() in labels:
            return None
        labels.add(option[1].casefold())
        values.append(option[2])
    if len(values) < 2 or len(set(map(int, values))) != len(values):
        return None
    return lead, note, tuple(values)


def _choice_text(choices: Rows) -> str:
    match = numeric_options(choices)
    if not match:
        return "材料列出了一组选项。具体适用条件和保留意见见原文。"
    lead, note, values = match
    context = f"关于 {lead['study']}，" if lead["study"] else ""
    external = (note["reviewer"] or "").startswith("other ")
    caution = "这项需求还要由其他方面确认。" if external else "附注中还有待确认的条件。"
    return (
        context + f"{lead['subject']} 的 {lead['field']} 超过 {lead['value']} {lead['unit']} 时，"
        f"{lead['event']} 将从 {'、'.join(values)} 中选择 {lead['attribute']}。" + caution
    )


def _overview(r: Report, q: str, names: tuple[str, ...], *, legacy_choices: bool) -> Guide | None:
    if not _SUMMARY.search(q):
        return None
    series = {
        v.casefold()
        for n in r.page.rows[:12]
        for v in _EVENT.findall(n.clean)
        if _EDITION.findall(v) == [r.serial]
    }
    # Strip a designation only if this document attests it with the same
    # suffix. A neighbouring edition, product or unknown acronym is not scope.
    requested = {k: v for k, v in VOCABULARY.items() if pattern(v).search(q)}
    topics = {term.casefold(): name for name, terms in requested.items() for term in terms}
    # Also accept a heading in the reader's own language without a dictionary.
    chapters = [
        row
        for row in r.page.rows
        if row.heading
        and row.clean
        and len(row.clean) <= 100
        and (row.clean.casefold() in topics or pattern((row.clean,)).search(q))
    ]
    if len(chapters) != 1 or len(requested) > 1:
        return None
    chapter = chapters[0]
    caption = topics.get(chapter.clean.casefold(), chapter.clean)
    if requested and caption not in requested:
        return None
    labels = tuple(s for s in names if not pattern((s,)).search(chapter.clean))
    if labels:
        mention = "".join(labels).replace("#", "").casefold()
        if mention != r.serial.casefold() and not any(re.sub(r"[#\s]", "", v) == mention for v in series):
            return None
    # Explicit meeting numbers have to match, even when the numeral was
    # interpreted as a quantity instead of a search term.
    editions = re.findall(r"(?:#\s*|第\s*)(\d+[a-z]*)(?![a-z0-9])", q, re.I | re.ASCII)
    if any(e.casefold() != r.serial.casefold() for e in editions):
        return None
    rows = _body(r, chapter)
    describe = _choice_text_v4 if legacy_choices else _choice_text
    issues = [
        (parts[0].start, Pick("选项和适用前提", parts, "decision"), describe(parts))
        for parts in _choices(rows)
    ]
    issues.extend(
        (row.start, excerpt("有条件的后续安排", row, kind="open"), _effect(row, limits))
        for row, limits in _pending(rows)
    )
    if not issues:
        return None
    # Do not require a document to contain a predefined pair of outcomes.
    # Keep whole claims in source order, within the shared guide budget.
    issues.sort(key=lambda t: t[0])
    selected = tuple(item[1] for item in issues)
    return Guide(
        f"{r.label} · {caption}",
        "".join(item[2] for item in issues) + "以上是这份材料中附带条件的安排，不能作为规范要求。",
        ((*selected, *r.cover(chapter)),),
        "overview",
        terms=(chapter.clean,),
    )


def _prior(original: Report, prior: Reading) -> tuple[Paragraph, Paragraph, Interval] | None:
    if len(prior.effective_ids) != 1 or not prior.focus.terms:
        return None
    chapter = original.section(prior.focus.terms[0])
    if not chapter or chapter.start not in original.page.cited:
        return None
    pending = [
        (row, x) for row, x in _pending(_body(original, chapter)) if set(row.at) <= original.page.cited
    ]
    if len(pending) != 1:
        return None
    row, x = pending[0]
    return chapter, row, x


def _narrow(
    original: Report,
    chapter: Paragraph,
    row: Paragraph,
    x: Interval,
    q: str,
    names: tuple[str, ...],
    *,
    after_check: bool,
) -> Guide | None:
    # A short/small reference has to agree with a literal size description
    # in the same section, and with the exact interval in the prior answer.
    if not _SMALL.search(q) or _LARGE.search(q) or _BACK.search(q):
        return None
    if any(name != x.name for name in names) or re.search(r"\d", q):
        return None
    parallel = [
        terms
        for terms in VOCABULARY.values()
        if pattern(terms).search(q) and chapter.clean.casefold() not in {w.casefold() for w in terms}
    ]
    if (not names or parallel) and (
        len(parallel) != 1
        or not any(
            len(parts := re.findall(r"[a-z]+", s)) >= 2
            and x.name.endswith("".join(a[0] for a in parts).upper())
            for s in parallel[0]
        )
    ):
        return None
    others = [
        (n, limits)
        for n in _body(original, chapter)
        if _SMALL.search(n.clean) and (limits := _interval(n.clean))
    ]
    if {z for _, z in others} != {x}:
        return None
    small = others[0][0]
    if after_check:
        intro = (
            "回到核对文件信息之前的议题。"
            if names
            else f"这里的短长度对象按核对文件信息前讨论的 {x.name} 来理解。"
        )
    else:
        intro = "沿用上条回答中的范围。" if names else f"这里把问题中的短长度对象理解为上一答里的 {x.name}。"
    return Guide(
        f"{x.label} 在这段记录里还没有定案",
        intro + _effect(row, x) + "下方例子用于核对范围，不代表已被选中。",
        (
            (
                excerpt("报告给出的判断条件", row, kind="open"),
                excerpt("同一章中标作短长度的例子", small, kind="mention"),
                *original.cover(chapter),
            ),
        ),
        "status",
        terms=(chapter.clean, x.name),
        continued=True,
    )


def _compare(
    reports: tuple[Report, ...], current: Report, chapter: Paragraph, row: Paragraph, x: Interval
) -> Guide | None:
    other = next(p for p in reports if p is not current)
    # Never infer a meeting date from a filesystem timestamp or the order
    # in which the reader checked the files.
    if (
        current.page.head.name != other.page.head.name
        or current.family != other.family
        or not current.date
        or not other.date
        or current.date <= other.date
        or current.serial.casefold() == other.serial.casefold()
    ):
        return None
    anchor = other.section(chapter.clean)
    if not anchor:
        return None
    prev = _body(other, anchor)
    candidates = []
    for i, lead in enumerate(prev):
        if not i or not _MARK.fullmatch(prev[i - 1].clean) or not lead.follows(prev[i - 1]):
            continue
        if (
            _interval(lead.clean) != x
            or not re.search(r"\bevalua\w*|评估", lead.clean, re.I)
            or _NEGATED.search(lead.clean)
        ):
            continue
        units = [prev[i - 1], lead]
        for extra in prev[i + 1 :]:
            if not extra.follows(units[-1]) or _MARK.fullmatch(extra.clean):
                break
            units.append(extra)
        if len(units) > 2:
            candidates.append(Pick("先前记录 · 评估条件", tuple(units), "decision"))
    if len(candidates) != 1:
        return None
    left = (candidates[0], *other.cover(anchor))
    right = (excerpt("本次记录 · 下一步如何决定", row, kind="open"), *current.cover(chapter))
    return Guide(
        f"两次记录都谈到了 {x.label}",
        f"{other.label}列出评估条件。{current.label}给出下一步的判断依据。"
        + _effect(row, x)
        + "这两份报告不能单独证明最终采纳。",
        tuple(left if p is other else right for p in reports),
        "compare",
        terms=(chapter.clean, x.name),
        continued=True,
    )


def decisions(
    pages: tuple[Paper, ...],
    q: str,
    names: tuple[str, ...],
    prior: Reading | None,
    *,
    legacy_choices: bool = False,
    after_check: bool = False,
) -> Guide | None:
    reports = tuple(r for p in pages if (r := _report(p)))
    if len(reports) != len(pages):
        return None
    if len(reports) == 1 and _SUMMARY.search(q):
        return _overview(reports[0], q, names, legacy_choices=legacy_choices)
    if not prior:
        return None
    current = next((r for r in reports if r.page.cited), None)
    if not current or not (binding := _prior(current, prior)):
        return None
    chapter, row, x = binding
    if len(reports) == 1:
        return _narrow(current, chapter, row, x, q, names, after_check=after_check)
    if (
        prior.focus.terms != (chapter.clean, x.name)
        or not _BACK.search(q)
        or not re.search(
            r"(?:这|那|同一|该)(?:个|件|项|类)?(?:问题|议题|事|项|内容|点)|\b(?:this|same)\b", q, re.I
        )
        or names
        or any(pattern(t).search(q) for t in VOCABULARY.values())
    ):
        return None
    return _compare(reports, current, chapter, row, x)
