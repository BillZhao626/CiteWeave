"""Resolve only the weekday and action of an immediately preceding scoped question.

Times in a user's scenario are never schedule evidence or persistent facts.
Unknown subjects, qualifications, multiple times and uncertain meridiems
stay on the ordinary source-reading path.
"""

from __future__ import annotations

import re
from uuid import UUID

from .arithmetic import _RANGE_DAY, _int
from .contract import Reading, ReadRequest, ScheduleAction, ScheduleBasis, ScheduleQuery

_ACTIONS: dict[str, ScheduleAction] = {
    "入场": "entry",
    "入园": "entry",
    "入馆": "entry",
    "进场": "entry",
    "进馆": "entry",
    "进园": "entry",
    "进去": "entry",
    "进": "entry",
    "进入": "entry",
    "买票": "tickets",
    "售票": "tickets",
    "购票": "tickets",
    "取号": "queue",
    "检票": "check",
}
_NUM = r"(?:[0-9]{1,2}|零[一二三四五六七八九]|[二三四五]?十[一二三四五六七八九]?|[一二三四五六七八九两])"
_TIME = re.compile(
    rf"(?P<part>上午|下午|早上|晚上)?(?P<h>{_NUM})(?:[:：](?P<m>[0-9]{{2}})|[点时](?:(?P<half>半)|(?P<min>{_NUM})分?)?)"
)
_STOP = re.compile(
    r"(?:最晚|最后|到)?(?:什么时候|几点|何时|多晚)?(?:停止|结束|截止|不再)?(?:办理)?(?:新)?"
    r"(?:还)?(?:可以|能|可)?(?P<service>" + "|".join(_ACTIONS) + r")"
    r"(?:的)?(?:截止|停止|最晚|最后)?(?:时间|时刻)?(?:是|在|到)?(?:什么时候|几点|何时|多晚)?"
)

_DIRECT: dict[ScheduleAction, str] = {
    "start": r"开门|开馆|开园|开店|开始开放|开始营业|开始服务|开始上班",
    "end": r"关门|闭馆|闭园|闭店|打烊|下班|停止营业|结束营业|结束服务|结束开放",
}


def time_basis(text: str) -> ScheduleBasis:
    if re.search("上班|下班|工作", text):
        return "staff"
    if "服务" in text:
        return "service"
    return "public"


def weekday(raw: str) -> str:
    return "周" + raw[-1].replace("天", "日")


def _value(s: str) -> int:
    return _int(s.removeprefix("零") or "0")


def _minute(m: re.Match[str]) -> int | None:
    h = _value(m["h"])
    n = 30 if m["half"] else _value(m["m"] or m["min"] or "0")
    if h >= 24 or n >= 60:
        return None
    if m["part"]:
        if h < 1 or h > 11:
            return None
        if m["part"] in {"下午", "晚上"}:
            h += 12
    elif h < 12 and (not m["m"] or len(m["h"]) != 2 or not m["h"].isdigit()):
        return None
    return h * 60 + n


def _action(s: str, at: int | None) -> ScheduleAction | None:
    if at is None:
        if re.fullmatch(
            r"(?:(?:已经|已)(?:在里[面边]|在[馆场园]内|入[馆场园])(?:的(?:人|读者|观众|访客))?)?"
            r"(?:最晚)?(?:还)?(?:可以|能|可)?(?:待|留|读|看书|阅读)(?:到|至)(?:什么时候|几点|何时|多晚)",
            s,
        ):
            return "stay"
        for action, pattern in _DIRECT.items():
            if re.fullmatch(
                rf"(?:(?:什么时候|几点|何时)(?:{pattern})|(?:{pattern})(?:时间)?(?:是|在)?(?:什么时候|几点|何时)?)",
                s,
            ):
                return action
    match = _STOP.fullmatch(s)
    if not match:
        return None
    # A request for the earliest admission is not a closing question.
    if at is None and not re.search("停|结束|最后|最晚|截止|不再|多晚", s):
        return None
    return _ACTIONS[match["service"]]


def parse(
    question: str, parent: UUID | None = None, previous: ScheduleQuery | None = None
) -> ScheduleQuery | None:
    if re.search(r"[0-9]\s*[，,。！？?!]\s*[0-9]", question):
        return None
    s = re.sub(r"[\s，,。！？?!]", "", question)
    if not 1 < len(s) <= 62:
        return None
    s = re.sub(r"^(?:那(?:么)?|请问|想问一下|如果|要是)?(?:我)?", "", s)
    s = re.sub(r"(?:呢|吗|啊|么|吧)$", "", s)
    match = re.match(_RANGE_DAY, s)
    day = weekday(match[0]) if match else None
    if match:
        s = s[match.end() :]
    s = re.sub(r"^(?:如果|要是)?(?:我)?", "", s)
    moment = _TIME.match(s)
    at = None
    if moment:
        at = _minute(moment)
        if at is None:
            return None
        s = re.sub(r"^(?:才)?(?:到达|到场|到|来)(?:的话)?", "", s[moment.end() :])
    compare = re.search(r"(?:相差|差)(?:多长时间|多久|多少分钟|多少)$", s)
    if compare:
        s = s[: compare.start()]
    action = _action(s, at)
    if not action and (s or compare or (not day and at is None)):
        return None
    # Public opening times were the original, implicit basis. Omit
    # this default to preserve the typed value in earlier receipts.
    basis = time_basis(s) if action in ("start", "end") else None
    if basis == "public":
        basis = None
    inherited = not day or not action
    if inherited:
        if not previous or not parent:
            return None
        day = day or previous.weekday
        if not action:
            action = previous.action
            basis = previous.basis
    if not action or not day or (at is not None and action in {"start", "end", "stay"}):
        return None
    return ScheduleQuery(
        weekday=day, action=action, arrival=at, basis=basis, inherited_from=parent if inherited else None
    )


def interpret(request: ReadRequest, prior: Reading | None) -> ScheduleQuery | None:
    if (
        prior
        and prior.schedule
        and request.version_ids == prior.effective_ids
        and request.expected_head == prior.id
        and request.thread_id == prior.thread_id
    ):
        return parse(request.question, prior.id, prior.schedule.query)
    return parse(request.question)
