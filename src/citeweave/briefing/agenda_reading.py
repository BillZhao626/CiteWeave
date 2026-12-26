"""Use the local agenda as the unit of comparison and the line as the proof."""

from __future__ import annotations

import re
from collections import Counter
from uuid import UUID

from .agenda import Agenda, Entry, agenda, kind
from .compose import BriefPlan
from .contract import (
    Category,
    Excerpt,
    Purpose,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    SourceBrief,
)
from .focus import _IGNORE, _LITERAL, _REFER, _SUMMARY, NEED_PAIR, _wanted, pattern, route
from .passages import _matching
from .recorded_agenda import closed_options, field, recorded_agenda
from .recorded_agenda import heading as record_heading
from .series import _integer
from .sources import Document

_NAME = {
    "decision": "会议结论",
    "open": "尚待明确",
    "proposal": "建议",
    "unapproved": "未获批准",
    "mention": "纪要原文",
}
_WHO = re.compile("分工|负责人|谁|跟进|待办|牵头|认领")
_LATER = re.compile("上次|两次|后一次|前一次|比一比|区别|有什么变化")
_OBJECT = re.compile(r"(?:哪些|什么|哪个)(?P<word>[\u3400-\u9fff]{2,16})(?:呢|吗)?[?？。]?$")
_GENERAL = re.compile(
    r"^(?:的|呢|事|事项|情况|东西|内容|问题|议题|话题|重点|要点|决定|共识|结论|变化|意见|事情|进展|讨论|方面|安排|还没定|没定下来|还没定下来|已经定了|已确定|有了结论|待定|尚未明确)$"
)
_ITEM = re.compile(
    r"^(?:请)?(?:再)?(?:看|说说|概括|总结|关于)?\s*(?:第\s*(?P<n>[1-9]\d?|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])\s*个?\s*议题|议题\s*(?P<i>[1-9]\d?|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九]))(?:[，,：: ]*(?:的|还有|有|哪些|什么|都|讲了|还有哪些|说了|结论|内容|记录|待议|没定|还没定|待定|呢|事项|确定了|定了|已经|还在讨论|情况){0,7})[？?。]?$"
)
_VERSION = re.compile(r"(?<![0-9.])(?:[vV])?\d{1,5}(?:\.\d{1,5}){1,3}(?![0-9.])")
_LIMIT = 12


def _filter(
    docs: tuple[Document, ...], req: ReadRequest, turn: UUID, parent: Reading | None
) -> ReadingFocus | None:
    q = _wanted(req.question)
    if _WHO.search(q):
        return None
    focus, issue = route(req, turn, None)
    if issue == NEED_PAIR:
        return None
    if hit := _ITEM.fullmatch(q):
        which = _integer(hit["n"] or hit["i"])
        return ReadingFocus(
            topic=f"第{which}个议题",
            terms=(),
            origin="explicit",
            turn_id=turn,
            purpose="status" if focus.category else "find",
            target="agenda",
            category=focus.category,
        )
    if re.search(r"第\s*[一二三四五六七八九十\d]+\s*个?\s*议题|议题\s*[一二三四五六七八九十\d]", q):
        return None
    versions = tuple(dict.fromkeys(m[0] for m in _VERSION.finditer(q)))
    if len(versions) > 1:
        return None
    overview = bool(_SUMMARY.search(q))
    # Resolve identifiers before consulting context. A fresh identifier in
    # another agenda item is a subject, not a constraint on the old one.
    literals = tuple(
        dict.fromkeys(m[0].strip(".") for m in _LITERAL.finditer(q) if m[0].casefold() not in _IGNORE)
    )
    if len(literals) > 1:
        return None
    topic = literals[0] if literals else _matching(q, docs)[0]
    if not topic and not overview and not focus.category and (asked := _OBJECT.search(q)):
        topic = asked["word"].removesuffix("吗").removesuffix("呢")
    if _GENERAL.fullmatch(topic) or topic in {"会议", "这次", "两次", "记录", "纪要", "议程", "要求", "确认"}:
        topic = ""
    multi = len(docs) > 1 and (bool(_LATER.search(q)) or focus.purpose == "compare")
    purpose: Purpose = (
        "compare"
        if multi
        else "status"
        if focus.category or focus.purpose == "status"
        else "find"
        if topic
        else "overview"
    )
    carried = False
    if (
        not topic
        and not overview
        and not re.search("换个|另一个|哪些|全部|所有|新的问题", q)
        and _REFER.search(q)
        and parent
        and parent.effective_ids == req.version_ids
        and parent.focus.target == "agenda"
        and parent.focus.topic
    ):
        topic = parent.focus.topic
        carried = True
        purpose = "find"
        if not versions:
            versions = parent.focus.refinements
    if not topic and versions:
        topic = versions[0]
        versions = ()
        purpose = "find"
    if not topic and not overview and purpose == "overview":
        return None
    return ReadingFocus(
        purpose=purpose,
        topic=topic,
        terms=(topic,) if topic and not _ITEM.fullmatch(topic) else (),
        refinements=versions,
        origin="continued" if carried else "explicit" if topic else "none",
        turn_id=parent.id if carried and parent else turn if topic else None,
        target="agenda",
        category=focus.category,
    )


_ACTION_WORD = re.compile(
    r"跟进|待办|遗留|接下来|下一步|后续|行动项|要做|要办|没做完|还需要做|会后工作|action items?|follow[- ]up",
    re.I,
)
_OUTCOME_WORD = re.compile(
    r"结论|结果|决议|决定|定下|定了|通过|共识|确定|同意|说定|outcomes?|decisions?", re.I
)
_ORDINAL = re.compile(
    r"第\s*([1-9]\d?|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])\s*[个项]?\s*(?:议题|议程|专题)"
)
_GENERIC = re.compile(
    r"请问|帮我|给我|麻烦|告诉我|说说|谈谈|请|整理|列出|一下|一份|一共|这两次|这一?次|两次|会上|会议|最近|这两份|"
    r"简报|梗概|概述|概况|议题|议程|记录|内容|上次|相比|对比|不同|比较|差别|变化|哪些|有何|什么|需要|还有|"
    r"后面|事情|事项|已经|都是|都|还|事|要|的|了|吗|呢|是|有|做|和|及|、|[，。？！?!,\s]"
)


def _subject(text: str) -> str:
    """Preserve an explicit qualifier even when it matches no document."""
    # Trim only the outside. Don't join distinct subjects or collapse an
    # internal space in a model name such as "Series 3".
    covered = [False] * len(text)
    for role in (_ORDINAL, _SUMMARY, _ACTION_WORD, _OUTCOME_WORD, _LATER, _GENERIC):
        for m in role.finditer(text):
            covered[m.start() : m.end()] = [True] * len(m[0])
    if all(covered):
        return ""
    return text[covered.index(False) : len(text) - covered[::-1].index(False)]


_BRIEF_CONTEXT = re.compile(
    r"(?:本次|这次|会前|会上|会中|会后|本周|今日|今天|会议期间|在会上|讨论|讨论过|汇报|汇报过)"
)


def _record_filter(
    docs: tuple[Document, ...], req: ReadRequest, turn: UUID, parent: Reading | None, *, grouped: bool
) -> ReadingFocus | None:
    q = _wanted(req.question)
    if re.search("分工|负责人|谁|牵头|认领|什么时候|截止", q):
        return None
    actions = bool(_ACTION_WORD.search(q))
    outcomes = bool(_OUTCOME_WORD.search(q))
    multi = len(docs) > 1 and bool(_LATER.search(q) or re.search(r"对比|比较|不同|差别", q))
    overview = bool(_SUMMARY.search(q) or re.search("简报|梗概|内容|概述|概况", q))
    raw, _ = route(req, turn, None)
    # Decisions, deferred matters and future work are independent filters.
    # If asked for a mixed overview, preserve both fields.
    view = "actions" if actions and not outcomes else "outcomes" if outcomes and not actions else "record"
    category = raw.category if view != "actions" else None
    if category == "open" or (actions and outcomes):
        view = "record"
    selected = list(_ORDINAL.finditer(q))
    if len(selected) > 1:
        return None
    subject = _subject(q)
    # Treat a standalone time frame in a briefing request as format context.
    # Do not remove the same words from a name or an explicit lookup.
    if grouped and overview and _BRIEF_CONTEXT.fullmatch(subject):
        subject = ""
    if selected:
        serial = _integer(selected[0][1])
        if serial > 99:
            return None
        return ReadingFocus(
            topic=f"第{serial}个议题",
            terms=(subject,) if subject else (),
            origin="explicit",
            turn_id=turn,
            purpose="find",
            target="agenda",
            minutes_view=view,
            category=category,
        )
    if re.search(r"第\s*[一二三四五六七八九十\d]+\s*[个项]?\s*议题", q):
        return None
    result = _filter(docs, req, turn, parent)
    if any((overview, multi, actions, outcomes)):
        # "Summarise X" must not silently become "summarise everything".
        # The ordinary overlap search can pick up a role heading alone.
        if (
            subject
            and _REFER.fullmatch(subject)
            and parent
            and parent.effective_ids == req.version_ids
            and parent.focus.minutes_view
            and parent.focus.topic
        ):
            result = parent.focus.model_copy(
                update={"origin": "continued", "turn_id": parent.id, "purpose": "find"}
            )
        elif subject:
            if len(subject) > 80:
                return None
            result = ReadingFocus(
                topic=subject,
                terms=(subject,),
                origin="explicit",
                turn_id=turn,
                purpose="find",
                target="agenda",
            )
        else:
            result = ReadingFocus(
                topic="",
                terms=(),
                origin="none",
                turn_id=None,
                purpose="compare" if multi else "overview" if view == "record" else "status",
                target="agenda",
            )
    if not result:
        return None
    return result.model_copy(update={"minutes_view": view, "category": category})


def _select(index: Agenda, f: ReadingFocus) -> list[Entry]:
    rx = pattern(f.terms)
    number = _ITEM.fullmatch(f.topic)
    serial = {key: i for i, key in enumerate(dict.fromkeys(e.head.pos for e in index.entries), 1)}

    def versions_match(e: Entry) -> bool:
        if not f.refinements:
            return True
        for part in (e.text, *e.options, e.section, e.head):
            if part and (found := {m[0].casefold() for m in _VERSION.finditer(part.text)}):
                return f.refinements[0].casefold() in found
        return False

    return [
        e
        for e in index.entries
        if (
            not f.minutes_view
            or f.minutes_view == "record"
            or e.section
            and field(e.section.text) == f.minutes_view
        )
        and (
            not f.category
            or (record_heading(e.section.text, e.text.text)[0] if f.minutes_view and e.section else e.role)
            == f.category
        )
        and (not number or serial[e.head.pos] == _integer(number["n"] or number["i"]))
        and versions_match(e)
        and (
            not f.terms
            or rx.search(e.head.text)
            or (not f.minutes_view and e.section and rx.search(e.section.text))
            or rx.search(e.text.text)
            or any(rx.search(part.text) for part in e.options)
        )
    ]


def _pick(items: list[Entry]) -> list[Entry]:
    if len(items) <= _LIMIT:
        return items
    # One per topic before filling remaining places. Preserve authored order.
    first: dict[int, int] = {}
    for i, e in enumerate(items):
        first.setdefault(e.head.pos, i)
    order = sorted(range(len(items)), key=lambda i: first[items[i].head.pos] != i)
    return [items[i] for i in sorted(order[:_LIMIT])]


def agenda_plan(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    allow_records: bool = True,
    grouped: bool = True,
) -> tuple[ReadingFocus, BriefPlan] | None:
    groups = []
    if allow_records:
        groups = [book for doc in docs if (book := recorded_agenda(doc, grouped=grouped))]
    if groups:
        if len(groups) != len(docs):
            return None
        focus = _record_filter(docs, request, turn, prior, grouped=grouped)
    else:
        for d in docs:
            index = agenda(d)
            if not index:
                return None
            groups.append(index)
        focus = _filter(docs, request, turn, prior)
    if not focus:
        return None
    refs: dict[tuple[UUID, int], str] = {}
    briefs = []
    limited = False
    for doc, book in zip(docs, groups, strict=True):
        rows = _select(book, focus)
        limited = limited or len(rows) > _LIMIT

        def cite(pos: int, version: UUID = doc.source.version_id) -> str:
            return refs.setdefault((version, pos), f"E{len(refs) + 1}")

        identity = cite(book.identity.pos)
        points = []
        shown = _pick(rows)
        if grouped and focus.minutes_view == "record":
            # On a long cross-meeting view, show each topic's outcome
            # before its action register. Do not split a proposal group.
            shown.sort(key=lambda row: bool(row.section and field(row.section.text) == "actions"))
        for entry in shown:
            keys = tuple(cite(n) for n in entry.group())
            role = entry.role
            name = "正文未核实" if entry.incomplete else "仅列议题" if len(keys) == 1 else _NAME[role]
            if focus.minutes_view and entry.section:
                role, name = record_heading(entry.section.text, entry.text.text)
            points.append(
                ReadPoint(
                    category=role, summary=name, labels=keys, continuation=keys[3:] if entry.options else ()
                )
            )
        source = doc.source.model_copy(
            update=dict(matched=len(rows), identity=identity, label=book.identity.text)
        )
        briefs.append(
            SourceBrief(
                source=source,
                points=tuple(points),
                found=tuple(
                    Counter(
                        record_heading(e.section.text, e.text.text)[0]
                        if focus.minutes_view and e.section
                        else e.role
                        for e in rows
                    ).items()
                ),
            )
        )
    title = "按议题看会议纪要" if len(docs) == 1 else "各次会议记录"
    if focus.topic:
        title = focus.topic + (" · 会议对照" if len(docs) > 1 else " · 会议记录")
    if focus.category:
        title = (focus.topic + " · " if focus.topic else "") + _NAME[focus.category]
    detail = "按每份原文的议题整理。只列标题时，无法据此判断是否达成结论。"
    if focus.minutes_view:
        label = {"record": "会议要点", "outcomes": "会议结论", "actions": "会后跟进"}[focus.minutes_view]
        if focus.category:
            label = _NAME[focus.category]
        title = (focus.topic + " · " if focus.topic else "") + (label if len(docs) == 1 else label + "对照")
        detail = (
            "按每个议题的原始栏目整理。跟进事项不代表已获批准，汇报人也不自动承担后续任务。"
            if len(docs) == 1
            else "按原件分列议题、结论和跟进事项。另一份未提到的内容，不能推断为取消或否决。"
        )
    missing = sum(not d.points for d in briefs)
    if missing == len(docs):
        detail = (
            "没有在当前所选的议题和纪要中找到"
            + ("“" + focus.topic + "”的对应记录" if focus.topic else "符合条件的记录")
            + "，无法据此确认。"
        )
    elif missing:
        detail = f"有 {missing} 份未命中，不能从其他会议补入结论。"
    if any(e.incomplete for group in groups for e in group.entries):
        detail += " 含缩进、引用、标记或超长行的议题可能只显示标题，请核对原件。"
    if limited:
        detail += f" 每份最多展示 {_LIMIT} 条，省略处可在原文继续查阅。"
    suggestions: tuple[str, ...] = (
        ("哪些还没定？",) if focus.category != "open" else ("哪些已经确定？",)
    ) + ("按议题概括这次会议",)
    if focus.minutes_view:
        suggestions = tuple(
            s
            for k, s in (
                ("outcomes", "会议有哪些结论？"),
                ("actions", "哪些事要跟进？"),
                ("record", "概括会议要点"),
            )
            if focus.minutes_view != k
        )
    return focus, BriefPlan(title, detail, tuple(briefs), suggestions, refs)


def agenda_claims(b: Reading, excerpts: tuple[Excerpt, ...]) -> tuple[ReadClaim, ...]:
    texts = {x.label: x.text for x in excerpts}
    refs = {r.label: r for r in b.references}
    out = []
    for d in b.documents:
        identity = d.source.identity
        if not identity or refs[identity].ordinal != 0 or texts[identity] != d.source.label:
            raise ValueError("reading_agenda_header_invalid")
        for p in d.points:
            order = [refs[k].ordinal for k in p.labels]
            lead = p.quotation[0]
            role: Category = "mention" if len(order) == 1 else kind(texts[lead])
            heading = (
                "正文未核实"
                if len(order) == 1
                and d.source.gaps
                and d.source.format in ("MARKDOWN", "TEXT")
                and p.summary == "正文未核实"
                else "仅列议题"
                if len(order) == 1
                else _NAME[role]
            )
            if b.focus.minutes_view:
                if p.continuation:
                    if (
                        b.meeting_revision != "agenda-v3"
                        or p.quotation != p.labels[2:]
                        or field(texts[p.labels[1]]) != "outcomes"
                        or not closed_options(texts[lead], tuple(texts[k] for k in p.continuation))
                        or order[2:] != list(range(order[2], order[2] + len(p.quotation)))
                    ):
                        raise ValueError("reading_minutes_options_invalid")
                elif len(order) != 3:
                    raise ValueError("reading_minutes_field_invalid")
                role, heading_text = record_heading(texts[p.labels[1]], texts[lead])
                heading = heading_text
                if b.focus.minutes_view != "record" and field(texts[p.labels[1]]) != b.focus.minutes_view:
                    raise ValueError("reading_minutes_view_invalid")
            if (
                (not p.continuation and not 1 <= len(order) <= 3)
                or sorted(set(order)) != order
                or order[0] <= 0
                or (p.continuation and not b.focus.minutes_view)
                or p.note
                or p.category != role
                or p.summary != heading
            ):
                raise ValueError("reading_agenda_scope_invalid")
            out.append(ReadClaim(text=heading, labels=(identity, *p.labels), quotes=p.quotation))
    return tuple(out)
