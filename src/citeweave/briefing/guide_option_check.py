"""Check an alleged approved count against a single, still-open option list.

The verb and counter in a Chinese question constrain the attribute. A matching
digit, another section's setting, or a previous file is never sufficient.
"""

from __future__ import annotations

import re

from .guide_decisions import _MARK, _NEGATED, _NOTE, _OPTION, _body, _choices, _report, numeric_options
from .guide_scopes import Paper
from .guide_units import Guide, Pick
from .series import _NUMBER, _integer

# Counted actions, not document or subject names. Keep counts, limits and time
# intervals distinct. An exact English phrase can also be used without a gloss.
_ACTIONS = {
    "重试": ("retry",),
    "重发": ("resend", "retransmission", "retry"),
    "重传": ("retransmission", "retry"),
    "尝试": ("attempt",),
    "重复": ("repetition", "repeat"),
    "抽样": ("sample", "sampling"),
    "采样": ("sample", "sampling"),
    "扫描": ("scan",),
    "复测": ("retest",),
}
_TITLE = re.compile(r"^(?:draft )?(?:minutes|report|proceedings) of\b", re.I)
_QUESTION = re.compile(
    r"(?:请问\s*)?(?:(?:这次|本次)?(?:会上|会议上?|例会上?))?\s*"
    r"(?:是否|是不是)?(?:已(?:经)?)?(?:批准|同意|通过|决定|确定)(?:了)?\s*"
    r"(?:(?P<action>[\u4e00-\u9fff]{2})\s*|(?:将|把)\s*(?P<attribute>[a-z-]+(?: [a-z-]+){0,6})\s*(?:定为|设为))"
    rf"\s*(?P<value>0|零|两|{_NUMBER})\s*(?P<counter>次)?(?:了)?(?:吗|么|没有)?[?？]?"
)
_CHANGE = re.compile(
    r"\b(?:approv\w*|decided|adopt\w*|revis\w*|supersed\w*|correct\w*|instead|except|unless|"
    r"update\w*|errat\w*|amend\w*|overrid\w*|rescinded|retract\w*|revok\w*|withdrew|withdraw\w*|finali[sz]\w*|was selected|has been selected)\b"
    r"|已同意|已通过|批准|改为|改成|取代|更正|作废|修订|最终|另有|例外|撤销|撤回",
    re.I,
)


def count_question(question: str) -> tuple[tuple[str, ...], str] | None:
    m = _QUESTION.fullmatch(question.strip())
    if not m or not re.search(r"是否|是不是|[?？吗么]$|没有$", question.strip()):
        return None
    if action := m["action"]:
        if not m["counter"] or action not in _ACTIONS:
            return None
        attributes = tuple(f"{noun} {field}" for noun in _ACTIONS[action] for field in ("count", "limit"))
    else:
        attr = m["attribute"]
        if not attr.endswith((" count", " limit")) or m["counter"]:
            return None
        attributes = (attr,)
    raw = m["value"]
    value = "0" if raw == "零" else "2" if raw == "两" else str(_integer(raw))
    return attributes, value


def listed_count(page: Paper, attributes: tuple[str, ...], value: str) -> Guide | None:
    report = _report(page)
    if (
        not report
        or not _TITLE.match(page.head.subject)
        or not all(u.eligible and not (u.table or u.boundary or u.verbatim_only) for u in page.units)
    ):
        return None
    # Only answer a single identifiable decision. A malformed second one must
    # not resolve ambiguity by simply falling out of the set of parsed lists.
    marks = [row for row in page.rows if _MARK.fullmatch(row.clean)]
    if len(marks) != 1:
        return None
    chapter = next((row for row in page.rows if row.heading and row.start == marks[0].section), None)
    if not chapter or len(chapter.clean) > 100 or report.section(chapter.clean) is None:
        return None
    rows = _body(report, chapter)
    group = next(_choices(rows), None)
    if not group or not (parsed := numeric_options(group)):
        return None
    lead, note, values = parsed
    # A second subject can have a fixed value with the same numeral. A
    # different value does not authorize transferring that subject's rule.
    competing = re.compile(rf"\b(?:{'|'.join(map(re.escape, attributes))})\b", re.I)
    occurrence = re.compile(rf"(?<![\w.]){value}(?!\w|\.\d)")
    if (
        lead["attribute"] not in attributes
        or value not in values
        or " will be selected " not in lead[0]
        or any(_NEGATED.search(r.clean) or _CHANGE.search(r.clean) for r in page.rows)
        or any(
            r not in group
            and (
                _OPTION.match(r.clean)
                or _NOTE.match(r.clean)
                or (competing.search(r.clean) and occurrence.search(r.clean))
            )
            for r in page.rows
        )
    ):
        return None
    scope = f"关于 {lead['study']}，" if lead["study"] else ""
    subject = f"{lead['subject']} 的 {lead['field']} 超过 {lead['value']} {lead['unit']} 时"
    owner = f"由 {note['reviewer']} " if note["reviewer"] else ""
    return Guide(
        f"{report.label} · {chapter.clean}",
        f"这段记录不能证明已同意。{scope}{subject}，{value} 只是 {lead['attribute']} 的候选值。"
        f"按原文安排，{lead['event']} 将从 {'、'.join(values)} 中选择。是否需要「{note['requirement']}」还要{owner}确认。",
        ((Pick("待选数值、适用条件与附注", group, "decision"), *report.cover(chapter)),),
        "status",
        terms=(lead["attribute"],),
    )
