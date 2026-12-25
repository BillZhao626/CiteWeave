"""One complete local opening-hours section, never just the nearest clock.

Read every clause or decline. Timing and the thing that stops are separate.
Parse one daily window, optional closed days and anchored offsets. An
explicit day off is not evidence of a zero-minute window.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .arithmetic import _COUNT, _RANGE, _RANGE_DAY, _UNCERTAIN, _int, _time
from .contract import ScheduleAction
from .time_query import time_basis, weekday

HEADER = re.compile(r"(?:周末|日常|每周)?(?:开放|营业|接待|服务|办理|工作|开馆)(?:时间|时段|安排)(?:表)?")
_DATE = r"(?:(?:从|自)(?:[0-9]{4}年)?[0-9]{1,2}月[0-9]{1,2}日(?:起|开始)[，,]?)?"
_PREFIX = re.compile(rf"{_DATE}(?P<subject>[\u4e00-\u9fff]{{2,16}}?)?每?")
_CLOSED = re.compile(
    rf"(?:试点期间|每)?(?P<day>{_RANGE_DAY})(?:仍然|仍|正常)?(?:闭馆|闭园|闭店|休息|休馆|不开放|不营业|不提供服务)"
)
_ROLE: dict[str, ScheduleAction] = {
    "入场": "entry",
    "入馆": "entry",
    "入园": "entry",
    "售票": "tickets",
    "检票": "check",
    "取号": "queue",
}
_END = r"(?P<anchor>闭馆|闭园|闭店|关门|打烊|下班|营业结束|服务结束|结束营业|结束服务)"
_OFFSET = rf"{_END}前(?P<offset>半小时|{_COUNT}(?:分钟|小时))"
_STOP = r"停止(?:办理)?新?(?P<name>" + "|".join(_ROLE) + ")"
_RULES = (
    re.compile(rf"(?:(?:工作人员|管理员|服务台|窗口|售票处)?(?:在|于))?{_OFFSET}{_STOP}"),
    re.compile(rf"{_STOP}(?:的)?(?:时间)?(?:仍|仍然)?(?:是|为|在){_OFFSET}"),
)
_STAY = re.compile(
    rf"已(?:经)?(?:入[场馆园]|进[场馆园]|在[场馆园]内)(?:的)?(?:读者|观众|游客|访客|客人|人员)"
    rf"(?:可|可以|允许)(?:继续)?(?:阅读|停留|参观|留在[场馆园]内)(?:到|至){_END}"
)


@dataclass(frozen=True)
class Interval:
    index: int
    day: str
    subject: str
    kind: str
    start: int
    end: int


@dataclass
class Hours:
    window: Interval | None = None
    closed: dict[str, tuple[int, str]] = field(default_factory=dict)
    # One unambiguous rule per service, measured backwards from closing.
    rules: dict[ScheduleAction, tuple[int, int]] = field(default_factory=dict)


def _interval(clause: str, index: int) -> Interval | None:
    m = _RANGE.search(clause)
    if not m or m.end() != len(clause):
        return None
    prefix = _PREFIX.fullmatch(clause[: m.start()])
    if not prefix:
        return None
    subject = prefix["subject"] or ""
    if re.search(
        "仅|限|在|不|后|除|将|无|未|改|或|旧|原|另|前|按|至|上|下|假|若|如|拟|曾|才|周|星期|礼拜|临时|一般|至多",
        subject,
    ):
        return None
    link = (m["link"] or "").removesuffix("时间为")
    kind = m["action"] or link
    if (m["link"] or "").endswith("时间为") and time_basis(kind) != time_basis(link):
        return None
    if kind not in {"开放", "开馆", "营业", "工作", "提供服务", "服务", "上班"}:
        return None
    start, end = _time(m["first"]), _time(m["last"])
    if start >= end:
        return None
    return Interval(index, weekday(m["day"]), subject, kind, start, end)


def _accept(hours: Hours, line: str, idx: int) -> bool:
    if closed := _CLOSED.fullmatch(line):
        day = weekday(closed["day"])
        if day in hours.closed:
            return False
        hours.closed[day] = (idx, line)
        return True
    if interval := _interval(line, idx):
        if hours.window:
            return False
        hours.window = interval
        return True
    # Never carry a rule backward through a different subject.
    if not hours.window:
        return False
    key: ScheduleAction
    if rule := _STAY.fullmatch(line):
        key, offset = "stay", 0
    else:
        rule = next((m for regex in _RULES if (m := regex.fullmatch(line))), None)
        if not rule:
            return False
        key = _ROLE[rule["name"]]
        duration = rule["offset"]
        offset = (
            30 if duration == "半小时" else _int(duration[:-2]) * (60 if duration.endswith("小时") else 1)
        )
    if time_basis(rule["anchor"]) != time_basis(hours.window.kind):
        return False
    if key in hours.rules or offset >= hours.window.end - hours.window.start:
        return False
    hours.rules[key] = (idx, offset)
    return True


def section(title: str, bodies: tuple[str, ...]) -> Hours | None:
    if not HEADER.fullmatch("".join(title.split())) or not 1 <= len(bodies) <= 6:
        return None
    hours = Hours()
    for i, body in enumerate(bodies):
        if not body.strip() or len(body) > 820 or _UNCERTAIN.search("".join(body.split())):
            return None
        # A comma after an effective date belongs to that same clause.
        text = re.sub(r"(?<=日起)[，,]|(?<=日开始)[，,]", "", "".join(body.split()))
        lines = re.split(r"[，,。；;]", text.rstrip("。；;"))
        if any(not _accept(hours, line, i) for line in lines):
            return None
    if not hours.window or hours.window.day in hours.closed:
        return None
    if title.strip().startswith("周末") and hours.window.day not in {"周六", "周日"}:
        return None
    return hours
