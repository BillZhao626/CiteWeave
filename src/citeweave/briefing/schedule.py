"""Cited opening hours and service cutoffs in the local reader.

A conditional arrival is compared with the event in the question. It
never changes an operand and never certifies eligibility for a service.
"""

from __future__ import annotations

import re
from uuid import UUID

from .arithmetic import _CLOCK, _RANGE, _duration
from .choice import _ALL
from .compose import BriefPlan
from .contract import (
    PROSE_FORMATS,
    Excerpt,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    ScheduleAction,
    ScheduleAnswer,
    ScheduleLine,
    ScheduleQuery,
    SourceBrief,
)
from .hours import HEADER, Hours, section
from .outline import authored
from .sources import Document, Unit
from .time_query import interpret, parse, time_basis

_NAMES: dict[ScheduleAction, str] = {
    "start": "开始",
    "end": "结束",
    "stay": "已入场者可停留至",
    "entry": "停止入场",
    "tickets": "停止售票",
    "queue": "停止取号",
    "check": "停止检票",
}


def _select(doc: Document) -> tuple[Unit, ...]:
    if doc.source.kind != "UNCLASSIFIED" or doc.source.format not in PROSE_FORMATS or doc.source.gaps:
        return ()
    candidates = [s for s in authored(doc) if HEADER.fullmatch("".join(s.heading.text.split()))]
    if len(candidates) != 1 or not candidates[0].unique:
        return ()
    area = candidates[0]
    u = doc.units[area.heading.pos : area.end]
    if not 2 <= len(u) <= 7 or any(not item.eligible or item.table or item.boundary for item in u):
        return ()
    if any(item.level or item.section != u[0].pos for item in u[1:]):
        return ()
    # Decline parallel windows or detached changes. Never append an
    # adjacent paragraph from another section to complete a proof.
    for other in doc.units:
        if u[0].pos <= other.pos < area.end:
            continue
        t = "".join(other.text.split())
        if _RANGE.search(t) or re.search(r"停止(?:办理)?新?(?:入[馆园场]|售票|取号|检票)", t):
            return ()
        if re.search("闭[馆园店]|关门|下班|营业|入[馆场园]|开放|售票|取号|检票", t) and (
            re.search(_CLOCK, t)
            or re.search("作废|除外|例外|取消|另行|暂停|不再|改为|延后|提前|临时|另有|调整为", t)
        ):
            return ()
    return u if section(u[0].text, tuple(row.text for row in u[1:])) else ()


def schedule_plan(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> tuple[ReadingFocus, BriefPlan] | None:
    if not 1 <= len(docs) <= 2 or not (query := interpret(request, prior)):
        return None
    if len(docs) == 1 and "差" in request.question:
        return None
    wanted: dict[tuple[UUID, int], str] = {}
    briefs = []
    for doc in docs:
        group = _select(doc)
        if not group:
            return None
        labels = tuple(
            wanted.setdefault((doc.source.version_id, u.pos), f"E{len(wanted) + 1}") for u in group
        )
        point = ReadPoint(
            category="mention", summary=group[0].text.strip(), labels=labels, continuation=labels[2:]
        )
        source = doc.source.model_copy(update={"matched": len(group) - 1})
        briefs.append(SourceBrief(source=source, points=(point,)))
    focus = ReadingFocus(
        topic=query.weekday,
        terms=(query.weekday,),
        purpose="find",
        target="clock",
        origin="continued" if query.inherited_from else "explicit",
        turn_id=query.inherited_from or turn,
    )
    return focus, BriefPlan(
        f"{query.weekday} · 时间核对",
        "按各份材料列出的时段和条件核对，实际适用日期见原文。",
        tuple(briefs),
        (),
        wanted,
        schedule_query=query,
    )


def _clock(n: int) -> str:
    return f"{n // 60:02d}:{n % 60:02d}"


def _arrival(at: int, start: int, end: int, stop: int, event: str, kind: str) -> str:
    lead = f"{_clock(at)} 到达"
    if at < start:
        return f"{lead}，距开始还有 {_duration(start - at)}。"
    if at == stop:
        return f"{lead}正好是{event}的时刻，无法确认此时仍可办理。"
    if at < stop:
        return f"{lead}，离{event}还有 {_duration(stop - at)}。能否办理还要看其他条件。"
    tail = "已到或超过结束时间" if at >= end else f"本时段到 {_clock(end)} 才结束，停办时间更早"
    if at < end and time_basis(kind) == "public":
        tail = "虽未结束开放，但已过截止时间"
    return f"{lead}，比{event}晚 {_duration(at - stop)}。{tail}。"


def _line(hours: Hours, labels: tuple[str, ...], q: ScheduleQuery, *, legacy: bool = False) -> ScheduleLine:
    day = q.weekday
    h = hours.window
    if not h:
        raise ValueError("reading_window_missing")
    if q.action in ("start", "end") and time_basis(h.kind) != (q.basis or "public"):
        return ScheduleLine(
            source=labels[h.index],
            rule=None,
            start=None,
            end=None,
            event=None,
            event_name="",
            result="这段时间表与所问的时段类型不同。",
            explanation="员工上下班、对外开放和服务时间需要各自的依据。",
        )
    if day != h.day:
        off = hours.closed.get(day)
        status = f"{day}不开放" if legacy else off[1] if off else ""
        return ScheduleLine(
            source=labels[off[0] if off else h.index],
            rule=None,
            start=None,
            end=None,
            event=None,
            event_name="",
            result=f"{status}。" if off is not None else f"这段时间表没有列出{day}的安排。",
            explanation="当天没有可比较的办理时刻。" if off is not None else f"不能套用{h.day}的时段。",
        )
    name = _NAMES[q.action]
    rule = None
    event: int | None
    if q.action in ("start", "end"):
        event = h.start if q.action == "start" else h.end
        answer = f"{day} {_clock(event)} {name}。"
        reason = f"材料给出的时段是 {_clock(h.start)} 至 {_clock(h.end)}。"
    elif q.action in hours.rules:
        index, offset = hours.rules[q.action]
        rule = labels[index]
        event = h.end - offset
        if offset:
            answer = f"{day} {_clock(event)} {name}。"
            reason = f"从 {_clock(h.end)} 往前推 {_duration(offset)}，得到 {_clock(event)}。"
            if q.arrival is not None:
                answer = _arrival(q.arrival, h.start, h.end, event, name, h.kind)
        else:
            answer = f"{name} {_clock(event)}。"
            reason = f"{day}的开放时段在 {_clock(h.end)} 结束，原文允许已入场者留到结束。"
    else:
        event = None
        answer = (
            "这一节没有说明已入场者能停留到几点。" if q.action == "stay" else f"这一节没有说明何时{name}。"
        )
        reason = f"{_clock(h.end)} 是时段终点，不能据此推断其他截止时间。"
    return ScheduleLine(
        source=labels[h.index],
        rule=rule,
        start=h.start,
        end=h.end,
        event=event,
        event_name=name,
        result=answer,
        explanation=reason,
    )


def _pair(lines: list[ScheduleLine], q: ScheduleQuery, same: bool) -> str | None:
    if len(lines) != 2 or q.arrival is not None:
        return None
    a, b = (x.event for x in lines)
    if a is None or b is None:
        return None
    if not same:
        return "两份材料的适用对象或时段类型不同，分别列出。"
    if a == b:
        return f"两份材料给出的时刻相同，都是 {_clock(a)}。"
    return f"B 比 A {'晚' if b > a else '早'} {_duration(b - a)}。"


def derive(b: Reading, excerpts: tuple[Excerpt, ...], query: ScheduleQuery) -> ScheduleAnswer:
    task = b.request.question
    if b.choice and b.choice.task:
        task = b.choice.task
    elif b.choice and b.choice.state == "all":
        task = _ALL.sub("", task, count=1)
    # Validate explicit values here. The real ancestor is checked at the
    # database boundary when a receipt is loaded.
    if (
        b.focus.target != "clock"
        or b.focus.terms != (query.weekday,)
        or b.focus.purpose != "find"
        or b.focus.turn_id != (query.inherited_from or b.id)
        or (query.inherited_from and query.inherited_from != b.request.expected_head)
        or parse(task, query.inherited_from, query) != query
    ):
        raise ValueError("reading_schedule_query_invalid")
    snippets = {e.label: e.text for e in excerpts}
    refs = {ref.label: ref for ref in b.references}
    revision = b.schedule.revision if b.schedule else "reading-schedule-2"
    lines = []
    types = set()
    for doc, claim in zip(b.documents, b.claims, strict=True):
        (point,) = doc.points
        first, *body = point.labels
        title = snippets[first].strip()
        if (
            doc.source.kind != "UNCLASSIFIED"
            or doc.source.format not in PROSE_FORMATS
            or doc.source.gaps
            or tuple(body) != claim.quotes
            or point.summary != title
            or any(
                refs[lab].ordinal != refs[first].ordinal + i or refs[lab].section != title
                for i, lab in enumerate(body, 1)
            )
        ):
            raise ValueError("reading_schedule_scope")
        hours = section(title, tuple(snippets[x] for x in body))
        if not hours or not hours.window:
            raise ValueError("reading_schedule_proof")
        types.add((hours.window.subject, hours.window.kind))
        lines.append(_line(hours, claim.quotes, query, legacy=revision == "reading-schedule-1"))
    return ScheduleAnswer(
        revision=revision, query=query, lines=tuple(lines), comparison=_pair(lines, query, len(types) == 1)
    )
