"""Read a specific record, then separate assignments from general mentions."""

from __future__ import annotations

import re
from collections import Counter
from uuid import UUID

from .agenda_reading import agenda_claims, agenda_plan
from .assignments import assignments
from .compose import BriefPlan, compose, identify_record
from .contract import (
    PROSE_FORMATS,
    Assignment,
    Excerpt,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    SourceBrief,
)
from .extract import Item, candidates
from .focus import _BACK, _QUOTED, _SUMMARY, _UNSUPPORTED, returning, route
from .passages import bind_question
from .series import _AMBIGUOUS as _UNCERTAIN_TITLE
from .series import _explicit
from .sources import Document

MEETING_TARGETS = {"recap", "assignments", "deadline", "agenda"}
_TITLE = re.compile(
    r"会议纪要|会议记录|(?:例会|周会|协调会|讨论会|座谈会|联席会|研讨会|专题会|项目会)(?:纪要|记录)?|会议小结"
)
_TASK = re.compile(
    r"跟进|待办|分工|牵头|承担|负责|后续工作|行动项|完成时间|截止(?:日期|时间)|交付时间|"
    r"(?:会后|接下来|下一步|之后|后续|后面).{0,10}?(?:做|干|安排|任务|工作|办|处理)|"
    r"(?:什么|哪|几).{0,5}(?:完成|提交|交付|办完|交差|截止)|"
    r"(?:还要|还得|要|需要|得)(?:做|干)什么"
)
_TIME = re.compile(r"什么时候|多[久晚]|何时|哪[天日一]|几[月日号点]|截止|完成时间|交付时间|期限|时限")
# Remove the request frame before matching an explicitly named person or task.
# Unknown nouns survive as constraints. Never quietly widen them to everybody.
_REQUEST = re.compile(
    r"分别|各自|各有|不同|差别|区别|对比|比较|有什么|有哪些|怎么样|怎么|谁来|由谁|谁|哪[些个位]|几[个项]|"
    r"什么|如何|时候|时间|现在|还有|还有哪些|接下来|下[一个]步|后续|会后|之后|后面|这次|本次|上面|上一条|刚才|"
    r"那(?:一)?[项条件]|这(?:一)?[项条件]|工作|事项|任务|事情|安排|分工|行动项|待办|是否|有没有|"
    r"材料里|这份|会议纪要|会议|纪要|麻烦|帮我|请问|列出|列一下|整理|说说|具体|哪些|"
    r"需要|要做|还得|跟进|负责|承担|牵头|处理|干嘛|完成|办完|截止|期限|时限|定了|确定|要求"
)
_AMBIGUOUS = re.compile(r"这项|那项|这一项|那一项|它|该项|前一个|这件事|那件事|他们|他们的")
_PROPOSED = re.compile(r"建议|提议|提案|设想|草案|备选|未决|拟议|待批|未批准|讨论稿|候选|不采纳")
_CAP = 8


def _minutes(doc: Document) -> bool:
    if doc.source.kind != "UNCLASSIFIED" or doc.source.format not in PROSE_FORMATS or not doc.units:
        return False
    first = doc.units[0]
    return bool(
        first.eligible
        and not first.table
        and not first.boundary
        and len(first.text) <= 96
        and _TITLE.search(first.text)
        and not _UNCERTAIN_TITLE.search(first.text)
    )


def _roles(body: str, label: str, topic: str, *, assigned_work: bool = True) -> tuple[Assignment, ...]:
    parts = assignments(body, label, assigned_work=assigned_work)
    if not topic:
        return parts

    def fits(x: Assignment) -> bool:
        who = x.actor
        if body[who.start : who.end] == topic:
            return True
        # A work object must be in this actor's predicate, not the next sentence.
        verb = re.split(r"[，,。；;！？?\n]", body[who.end :], maxsplit=1)[0]
        return topic in verb

    return tuple(x for x in parts if fits(x))


def _task_focus(
    docs: tuple[Document, ...], query: ReadRequest, turn: UUID, prior: Reading | None
) -> ReadingFocus | None:
    text = query.question
    date = bool(_TIME.search(text))
    same = bool(
        prior
        and prior.effective_ids == query.version_ids
        and prior.focus.target in MEETING_TARGETS
        and prior.focus.purpose != "clarify"
        and prior.claims
    )
    if not _TASK.search(text) and not (date and same and _TIME.fullmatch(text.strip("呢啊吗那 ？?。"))):
        return None
    rest = _REQUEST.sub(" ", _TIME.sub(" ", text))
    key = rest.strip(" 的吗哦了呢吧去为那要都请还在有个上是由来做把能得需将和啊？，。；！、：:,;?!\n")
    if len(key) > 64:
        return None
    inherited = not key and (date or bool(_AMBIGUOUS.search(text)))
    if not same and inherited and prior and prior.focus.target in MEETING_TARGETS:
        return None
    if (
        inherited
        and same
        and prior
        and prior.focus.target in {"assignments", "deadline"}
        and prior.focus.topic
    ):
        return ReadingFocus(
            topic=prior.focus.topic,
            terms=prior.focus.terms,
            origin="continued",
            turn_id=prior.id,
            purpose="find",
            target="deadline" if date else "assignments",
        )
    return ReadingFocus(
        topic=key,
        terms=(key,) if key else (),
        origin="explicit" if key else "none",
        turn_id=turn if key else None,
        purpose="compare" if len(docs) > 1 else "find",
        target="deadline" if date else "assignments",
    )


def _work(doc: Document, focus: ReadingFocus) -> list[Item]:
    plain = focus.model_copy(update=dict(topic="", terms=()))
    rows = []
    for row in candidates(doc, plain)[0]:
        u = row.body
        if (
            u.pos == 0
            or u.level
            or u.boundary
            or u.table
            or not u.eligible
            or row.kind in {"proposal", "unapproved"}
            or row.details
        ):
            continue
        if not _PROPOSED.search(doc.heading(u)) and _roles(u.text, "", focus.topic):
            rows.append(row)
    return rows


def _point(plan: BriefPlan, doc: Document, row: Item) -> ReadPoint:
    labels = []
    for n in row.positions():
        key = (doc.source.version_id, n)
        labels.append(plan.wanted.setdefault(key, f"E{len(plan.wanted) + 1}"))
    return ReadPoint(
        category=row.kind, labels=tuple(labels), summary="记录中的后续工作", qualifications=row.qualifiers
    )


def _overview(
    doc: Document, request: ReadRequest, turn: UUID, prior: Reading | None
) -> tuple[ReadingFocus, BriefPlan] | None:
    f, msg = route(request, turn, prior)
    f, msg = bind_question((doc,), request, turn, f, msg, active=prior)
    if msg or f.purpose != "overview" or f.target != "passage" or f.terms or f.refinements:
        return None
    plan = compose((doc,), f, "", question=request.question)
    identify_record(plan, doc)
    brief = plan.documents[0]
    points = list(brief.points)
    used = {p.target for p in points}
    # Preserve every chosen section. A second paragraph in a section can
    # carry the only assignment in the record.
    for item in _work(doc, f):
        if len(points) >= _CAP:
            break
        if plan.wanted.get((doc.source.version_id, item.body.pos)) not in used:
            points.append(_point(plan, doc, item))
    plan.documents = (brief.model_copy(update={"points": tuple(points)}),)
    plan.title = "会后小结"
    plan.guidance = "按原文节选。跟进工作和待议事项可以出现在同一段，安排核实不代表方案获批。"
    plan.suggestions = ("接下来谁来跟进？", "还有哪些没定下来？")
    return f.model_copy(update={"target": "recap"}), plan


def meeting_plan(
    docs: tuple[Document, ...],
    query: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    allow_agenda: bool = True,
    allow_records: bool = True,
    grouped: bool = True,
) -> tuple[ReadingFocus, BriefPlan] | None:
    q = query.question
    if (
        not docs
        or len(q) > 180
        or _BACK.search(q)
        or returning(q)
        or _UNSUPPORTED.search(q)
        or _QUOTED.search(q)
    ):
        return None
    if allow_agenda and (
        result := agenda_plan(docs, query, turn, prior, allow_records=allow_records, grouped=grouped)
    ):
        return result
    if not all(_minutes(d) for d in docs):
        return None
    focus = _task_focus(docs, query, turn, prior)
    if not focus:
        if len(docs) == 1 and _SUMMARY.search(q):
            return _overview(docs[0], query, turn, prior)
        return None
    rows = [_work(d, focus) for d in docs]
    missing = sum(not group for group in rows)
    plan = BriefPlan("跟进安排", "", (), (), {})
    sources = []
    owners: list[str] = []
    for doc, group in zip(docs, rows, strict=True):
        identity = plan.wanted.setdefault((doc.source.version_id, 0), f"E{len(plan.wanted) + 1}")
        source = doc.source.model_copy(
            update=dict(identity=identity, label=doc.units[0].text, matched=len(group))
        )
        points = tuple(_point(plan, doc, row) for row in group[:_CAP])
        sources.append(
            SourceBrief(source=source, points=points, found=tuple(Counter(p.kind for p in group).items()))
        )
        for row in group[:_CAP]:
            text = row.body.text
            owners.extend(text[x.actor.start : x.actor.end] for x in _roles(text, "", focus.topic))
    plan.documents = tuple(sources)
    due = focus.target == "deadline"
    plan.title = (focus.topic + " · " if focus.topic else "") + (
        "跟进时间" if due else "会后分工" if len(docs) == 1 else "分工对照"
    )
    if missing == len(docs):
        plan.guidance = "在所选纪要中，未定位到符合问题、写明分工的原句。请核对原文中的人名或任务。"
    elif due and len(owners) == 1 and not missing:
        one = next(row.body.text for group in rows for row in group)
        (item,) = _roles(one, "", focus.topic)
        if item.timing and item.relation == "by":
            plan.guidance = "原句对这项工作给出了时间限制。"
        elif item.timing:
            plan.guidance = "原句写的是计划时间，未直接给出完成期限。"
        else:
            plan.guidance = "这段分工原文没有标出完成期限。"
    elif missing:
        plan.guidance = f"有 {missing} 份资料未定位到对应分工。不能据此判断这项工作已经取消。"
    elif (
        not focus.topic
        and len(owners) > 1
        and (due or _AMBIGUOUS.search(q))
        and not re.search(r"分别|各自|每项|都|哪些|每个", q)
    ):
        plan.guidance = "有多项跟进工作。请指定要查的负责人或任务，下面逐项列出原文。"
    else:
        plan.guidance = "只标出分工原句中的时间。计划日期和完成期限分开核对，后续会议日期不自动算作截止日。"
    if any(len(group) > _CAP for group in rows):
        plan.guidance += f" 每份最多列出 {_CAP} 段。"
    choices = tuple(dict.fromkeys(owners))
    plan.suggestions = (
        ("什么时候要完成？",)
        if len(owners) == 1 and not due
        else tuple(s + "什么时候要完成？" for s in choices[:2])
    ) + ("还有哪些没定下来？",)
    return focus, plan


def meeting_claims(b: Reading, excerpts: tuple[Excerpt, ...]) -> tuple[ReadClaim, ...]:
    """Build the visible groups only from rehydrated, same-version excerpts."""
    if b.focus.target == "agenda":
        return agenda_claims(b, excerpts)
    texts = {e.label: e.text for e in excerpts}
    refs = {r.label: r for r in b.references}
    claims = []
    for d in b.documents:
        identity = d.source.identity
        if (
            not identity
            or refs[identity].ordinal != 0
            or texts[identity] != d.source.label
            or not _TITLE.search(texts[identity])
            or _UNCERTAIN_TITLE.search(texts[identity])
        ):
            raise ValueError("reading_missing_minutes")
        for p in d.points:
            k = p.target
            if k == identity:
                continue
            text = texts[k]
            roles = (
                ()
                if p.category in {"proposal", "unapproved"}
                or (b.meeting_revision and _PROPOSED.search(refs[k].section))
                else _roles(text, k, b.focus.topic, assigned_work=bool(b.meeting_revision))
            )
            if b.focus.target != "recap" and not roles:
                raise ValueError("reading_missing_assignment")
            if roles:
                name = "待议与跟进" if p.category == "open" else "跟进工作"
            else:
                name = {
                    "open": "仍待确认",
                    "decision": "会议决定",
                    "proposal": "提议",
                    "unapproved": "未获批准",
                }.get(p.category, "决定与进展" if _explicit(text) else "会议要点")
            if len(b.documents) > 1:
                name = d.source.label + " · " + name
            labels = tuple(dict.fromkeys((identity, *p.labels)))
            claims.append(
                ReadClaim(
                    text=name, labels=labels, quotes=p.labels[-len(p.continuation) - 1 :], assignments=roles
                )
            )
    return tuple(claims)
