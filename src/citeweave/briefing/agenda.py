"""Recover agenda hierarchy from explicit, repeated authored structure.

Attach a statement to one agenda item or decline the shortcut. An item's
presence proves discussion scope only. A presenter is not an assignee.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .contract import PROSE_FORMATS, Category
from .series import _AMBIGUOUS as _NOT_FINAL
from .sources import Document, Unit

_START = re.compile(r"^(?:会议|主要|本次|讨论)?(?:议题|议程)(?:列表|安排|清单)?\s*[:：]?$")
_NUMBER = re.compile(
    r"^(?P<explicit>议题|议程|专题)?\s*(?P<n>[1-9][0-9]?|[一二三四五六七八九十]+)\s*(?P<sep>[、.．:：)）])\s*(?P<title>\S.*)$"
)
_SPEAKER = re.compile(r"(?:\s*-{2,}|——|[（(](?:报告|汇报|介绍|主讲)人[：:])\s*[^，。；！？\n]{1,64}$")
_SUBJECT = re.compile(
    r"^(?:[一二三四五六七八九十百]+[、.．]|[（(](?:\d+|[一二三四五六七八九十]+)[)）])\s*[^。！？；]{1,124}$"
)
_NOTES = re.compile(r"^(?:(?:会议|讨论)?纪要|讨论结果|会议记录|小结|讨论|结论|决议|记录|决定)\s*[:：]?\s*$")
_END = re.compile(r"^(?:会议结束|散会|参会名单|附件|附录|会议签到|下次会议安排)\s*[:：]?$")
_DATE = re.compile(
    r"^(?:(?:date\s*)?(?:日期|会议日期|时间|会议时间|date)\s*[:：]\s*)?(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})(?:日|$|\s)",
    re.I,
)
_MEETING = re.compile(
    r"会议纪要|会议记录|例会纪要|议事记录|会议主持|会议时间|会议日期|参会人员|参会人|与会人员"
)
_OPEN = re.compile(
    r"未定|待定|尚未|仍需|尚需|暂缓|留待|暂不确定|未达成|继续(?:讨论|研究)|重新(?:讨论|研究|评估)|征求.{0,12}意见|(?:需要|有待|还需|仍要|待)(?:进一步)?(?:审视|确认|讨论|评估|明确|研究|细化|完善|决定|确定|调研)|讨论后(?:确定|再议)|再议|后续再"
)
_ACCEPT = re.compile(
    r"^(?:会议|经讨论|讨论|全体|双方|与会者)?(?:一致)?(?:同意|决定|决议|批准|确认|达成共识)|^(?:表决|投票|审议|经审议)通过|^(?:会议|讨论|全体|与会者)?一致认为"
)
_REJECT = re.compile(r"^(?:会议|经讨论|本次)?(?:不予批准|否决|未获批准|未通过|未批准|不予通过)")
_PROPOSAL = re.compile(r"建议|提议|推荐|拟(?:采用|引入|使用|新增|启动|实施)|供讨论")


def _value(unit: Unit) -> str:
    return re.sub(r"^#{1,6}\s+", "", unit.text.strip()).strip()


def kind(text: str) -> Category:
    text = re.sub(
        r"^(?:[•*\-]\s+|\d+\s*[、.．)]\s*|(?:会议)?(?:纪要|结论|记录|讨论结果)\s*[:：]\s*)+", "", text.strip()
    )
    # A question or a hypothetical may name an outcome without asserting it.
    if re.search(
        r"[？?]|是否|尚待表决|如获批准|只是设想|假设|拟议|反对意见|撤回(?:了)?(?:建议|原决定|提议|该决定)",
        text,
    ):
        return "mention"
    if _REJECT.match(text):
        return "unapproved"
    if _OPEN.search(text) and not re.search(
        r"(?:无需|不用|不必|已经?|无需再|不再|不需要).{0,4}(?:征求|审视|讨论|细化|评估|研究|明确)|征求.{0,10}意见后.{0,3}(?:已|决定|通过)",
        text,
    ):
        return "open"
    if _PROPOSAL.search(text):
        return "proposal"
    if _ACCEPT.match(text) and not re.search(r"尚待|未能|考虑|再决定|讨论一下|待批准|并未通过|未通过", text):
        return "decision"
    return "mention"


@dataclass(frozen=True, slots=True)
class Entry:
    head: Unit
    section: Unit | None
    text: Unit
    incomplete: bool = False
    options: tuple[Unit, ...] = ()

    @property
    def role(self) -> Category:
        return "mention" if self.text is self.head else kind(self.text.text)

    def group(self) -> tuple[int, ...]:
        return tuple(dict.fromkeys(u.pos for u in (self.head, self.section, self.text, *self.options) if u))


@dataclass(frozen=True, slots=True)
class Agenda:
    identity: Unit
    entries: tuple[Entry, ...]


def _heads(lines: list[Unit]) -> set[int]:
    from .series import _integer

    # An explicit topic prefix, signed sequence or authored heading can
    # distinguish the top list when child lists use the same numbering.
    forms: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for u in lines:
        name = _value(u)
        if len(name) > 180 or not (m := _NUMBER.match(name)):
            continue
        n = m["n"]
        if not n.isdecimal() and not re.fullmatch(
            "[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九]", n
        ):
            continue
        marker = ("digit" if n.isdecimal() else "han") + m["sep"]
        pair = (u.pos, _integer(n))
        if m["explicit"]:
            forms.setdefault(("explicit", marker), []).append(pair)
        if _SPEAKER.search(name):
            forms.setdefault(("speaker", marker), []).append(pair)
        if u.level:
            forms.setdefault(("heading", marker), []).append(pair)
        forms.setdefault(("plain", marker), []).append(pair)
    for signal in ("explicit", "speaker", "heading", "plain"):
        eligible = [
            (form, v) for (key, form), v in forms.items() if key == signal and v[0][0] == lines[0].pos
        ]
        if not eligible:
            continue
        selected, group = eligible[0]
        if len(group) < 2 or any(n != i for i, (_, n) in enumerate(group, 1)):
            return set()
        heads = {a for a, _ in group}
        if signal != "plain":
            # An unsigned entry may be a child list, but only if it starts
            # its own sequence. A missing presenter must not silently move
            # the discussion into the previous item.
            child = 0
            by_pos = dict(forms["plain", selected])
            for unit in lines:
                if unit.pos in heads:
                    child = 0
                elif _SUBJECT.match(_value(unit)):
                    child = 0
                elif (n := by_pos.get(unit.pos)) is not None:
                    if n != 1 and n != child + 1:
                        return set()
                    child = n
        return heads
    return set()


def _date(text: str) -> bool:
    match = _DATE.match(text)
    if not match:
        return False
    try:
        date(*map(int, match.groups()))
    except ValueError:
        return False
    return True


def agenda(doc: Document) -> Agenda | None:
    if doc.source.kind != "UNCLASSIFIED" or doc.source.format not in PROSE_FORMATS or not doc.units:
        return None
    opening = doc.units[:24]
    first = doc.units[0]
    if (
        not first.eligible
        or first.table
        or first.boundary
        or len(first.text) > 128
        or _NOT_FINAL.search(_value(first))
    ):
        return None
    fence = next(
        (
            u.pos
            for u in opening
            if u.eligible and not u.table and not u.boundary and _START.fullmatch(_value(u))
        ),
        None,
    )
    if not fence or not any(
        _MEETING.search(_value(u)) for u in opening[:fence] if u.eligible and not u.boundary and not u.table
    ):
        return None
    if not _date(_value(first)) and not _MEETING.search(_value(first)):
        return None
    if any(
        re.search(r"草案|草稿|拟稿|模板|作废|预告|征求意见稿|\b(?:draft|template)\b", _value(u), re.I)
        for u in opening[1:fence]
        if len(u.text) <= 144
    ):
        return None
    lines = []
    for u in doc.units[fence + 1 :]:
        if u.verbatim_only and not u.text and doc.source.format in ("MARKDOWN", "TEXT"):
            lines.append(u)
            continue
        if not u.eligible or u.table or u.boundary or len(u.text) > 820:
            return None
        if _END.fullmatch(_value(u)):
            break
        if u.text.strip():
            lines.append(u)
    if not lines or not (heads := _heads(lines)):
        return None
    rows: list[Entry] = []
    starts = [i for i, u in enumerate(lines) if u.pos in heads]
    for start, end in zip(starts, starts[1:] + [len(lines)], strict=True):
        head = lines[start]
        body = lines[start + 1 : end]
        # Preserve the next verified heading. Within an incomplete item
        # even an intact line could have acquired a conflicting qualifier.
        if any(u.verbatim_only for u in body):
            rows.append(Entry(head, None, head, incomplete=True))
            continue
        section = None
        before = len(rows)
        for i, u in enumerate(body):
            label = _value(u)
            if _NOTES.fullmatch(label):
                continue
            if (
                _SUBJECT.match(label)
                and i + 1 < len(body)
                and (
                    label.endswith((":", "："))
                    or re.match(r"^(?:1\s*[、.．)]|[（(]1[)）])", _value(body[i + 1]))
                )
            ):
                section = u
                continue
            rows.append(Entry(head, section, u))
        if len(rows) == before:
            rows.append(Entry(head, None, head))
    return Agenda(first, tuple(rows)) if rows else None
