"""Read authored topic blocks and their role headings, never a link target.

This layout has an independent minutes body. A navigation list before that
body is not the discussion, and a list number restarts under every role.
"""

from __future__ import annotations

import re
from typing import Literal

from .agenda import _END, _MEETING, _NOT_FINAL, Agenda, Entry, _date, _value, kind
from .contract import PROSE_FORMATS, Category
from .series import _integer
from .sources import Document, Unit

Field = Literal["outcomes", "actions"]
_RECORD = re.compile(
    r"(?:会议|讨论|例会)?(?:纪要|记录)(?:\s*[（(]\s*(?:minutes?(?: of (?:the )?meeting)?|meeting minutes?|meeting notes?|notes?)\s*[)）])?\s*[:：]?",
    re.I,
)
_ITEM = re.compile(
    r"^(?:议题|议程|专题|讨论主题|agenda item|topic)\s*([1-9][0-9]?|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])\s*[、.．:：)）-]\s*\S",
    re.I,
)
_LABELS: dict[Field, re.Pattern[str]] = {
    "outcomes": re.compile(
        r"(?:会议|讨论|评审|审议)?(?:结论|决定|决议|结果)|(?:meeting )?(?:decisions?|conclusions?|outcomes?)",
        re.I,
    ),
    "actions": re.compile(
        r"遗留(?:问题|事项)|(?:后续|跟进)(?:工作|安排|计划|任务|事项)|行动项|待办(?:事项|工作)?|action items?|follow[- ]up(?: items?)?",
        re.I,
    ),
}
_ATTRIBUTION = re.compile(
    r"^(?:汇报人|报告人|主讲人|分享人|介绍人|提案人|主持人|记录人|联系人|议题背景|材料|文档链接|参考资料|介绍材料|演示文档|speaker|presenter)\s*[:：]",
    re.I,
)
_NONFINAL = re.compile(
    r"模板|待审批|作废|草案|初稿|草稿|征求意见稿|(?:^|\s)(?:template|draft|cancelled|obsolete)\b", re.I
)
_COUNTER = re.compile(r"^([1-9]\d?)\s*(?:[、)）]|[.．](?!\d))\s*(?=\S)")
_MALFORMED = re.compile(r"^[（(]?\d+\s*[）).．、]")
_BULLET = re.compile(r"^([•*-])\s+\S")
_MEETING_TITLE = re.compile(r"例会|周会|讨论会|专题会|研讨会|协调会|\b(?:meeting|minutes)\b", re.I)


def display(text: str) -> str:
    """Normalize only a temporary label; always cite the untouched line."""
    raw = re.sub(r"^#{1,6}\s+", "", text.strip()).strip()
    for mark in ("**", "__"):
        if raw.startswith(mark) and raw.endswith(mark) and len(raw) > 4:
            return raw[2:-2].strip()
    return raw


def field(label: str) -> Field | None:
    core = display(label).strip(" :：")
    return next((key for key, rx in _LABELS.items() if rx.fullmatch(core)), None)


def heading(section: str, body: str) -> tuple[Category, str]:
    role = field(section)
    if role == "actions":
        return "mention", "会后跟进"
    if role != "outcomes":
        raise ValueError("reading_agenda_field_invalid")
    typ = kind(display(body))
    return typ, {
        "decision": "会议决定",
        "unapproved": "未获批准",
        "open": "仍待明确",
        "proposal": "建议",
    }.get(typ, "记录原文")


def _safe(u: Unit) -> bool:
    return bool(u.text.strip()) and u.eligible and not (u.boundary or u.table or u.verbatim_only)


_FORMS = re.compile(
    r"(?:以下|下列|如下|下述|以下所列)\s*([2-9]|10|[两二三四五六七八九十])\s*(?:种|项|个|套|条)"
)
_BROKEN = re.compile(r"https?://|www\.|[\w.+-]+@[\w.-]+", re.I)
_STANDALONE = re.compile(r"^(?:已经?|现已|正式|最终)?(?:批准|选定|否决|通过|采纳|不予|取消)")


def option_count(text: str) -> int:
    """Require an explicit cardinality. Never infer a list from adjacency."""
    if kind(text) != "proposal":
        return 0
    counts = _FORMS.findall(text)
    return _integer(counts[0].replace("两", "二")) if len(counts) == 1 else 0


def closed_options(text: str, children: tuple[str, ...]) -> bool:
    if not children or option_count(text) != len(children):
        return False
    for i, row in enumerate(children, 1):
        raw = display(row)
        m = _COUNTER.match(raw)
        if (
            not m
            or int(m[1]) != i
            or _BROKEN.search(raw)
            or _STANDALONE.match(raw[m.end() :])
            or kind(raw) in ("decision", "unapproved")
            or raw.endswith(("：", ":"))
            or _FORMS.search(raw)
        ):
            return False
    return True


def recorded_agenda(doc: Document, *, grouped: bool = True) -> Agenda | None:
    if doc.source.kind != "UNCLASSIFIED" or doc.source.format not in PROSE_FORMATS or not doc.units:
        return None
    first = doc.units[0]
    title = display(first.text)
    if not _safe(first) or len(title) > 160 or _NOT_FINAL.search(title) or _NONFINAL.search(title):
        return None
    if not (_MEETING.search(title) or _date(title) or _MEETING_TITLE.search(title)):
        return None
    starts = [u for u in doc.units if _safe(u) and _RECORD.fullmatch(display(u.text))]
    if len(starts) != 1:
        return None
    start = starts[0]
    if any(_NONFINAL.search(_value(u)) for u in doc.units[1 : start.pos] if len(u.text) <= 160):
        return None
    entries: list[Entry] = []
    head = None
    label = None
    current = 0
    number = 0
    marker = None
    seen: set[Field] = set()
    body = False
    end_of_group = -1
    for unit in doc.units[start.pos + 1 :]:
        if unit.pos <= end_of_group:
            continue
        if not unit.text.strip() and not unit.boundary and not unit.table:
            continue
        if not _safe(unit) or len(unit.text) > 820:
            return None
        text = display(unit.text)
        if _END.fullmatch(text):
            break
        if m := _ITEM.match(text):
            if (head and not body) or _integer(m[1]) != current + 1 or len(text) > 180:
                return None
            head = unit
            current += 1
            seen = set()
            label = None
            body = False
            continue
        if not head:
            return None
        if role := field(text):
            if role in seen or (label and not body):
                return None
            label = unit
            seen.add(role)
            number = 0
            marker = None
            body = False
            continue
        if _ATTRIBUTION.match(text):
            if label:
                return None
            continue
        if not label or unit.level or _BROKEN.search(text):
            return None
        if grouped and field(label.text) == "outcomes" and (size := option_count(text)):
            if body or _COUNTER.match(text) or _BULLET.match(text):
                return None
            parts = doc.units[unit.pos + 1 : unit.pos + 1 + size]
            if any(
                not _safe(p) or p.level or p.section != unit.section or len(p.text) > 820 for p in parts
            ) or not closed_options(text, tuple(p.text for p in parts)):
                return None
            entries.append(Entry(head, label, unit, options=parts))
            end_of_group = parts[-1].pos
            body = True
            continue
        if text.endswith(("：", ":")):
            return None
        if counter := _COUNTER.match(text):
            if (body and not number) or int(counter[1]) != number + 1:
                return None
            number += 1
        elif bullet := _BULLET.match(text):
            if body and bullet[1] != marker:
                return None
            marker = bullet[1]
        elif body or _MALFORMED.match(text):
            # Don't reinterpret a broken counter as an unnumbered item.
            return None
        if text in ("无", "无。", "暂无", "无遗留问题", "N/A", "-"):
            body = True
            continue
        entries.append(Entry(head, label, unit))
        body = True
    if not entries or not body or len({r.head.pos for r in entries}) != current:
        return None
    return Agenda(first, tuple(entries))
