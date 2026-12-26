"""Expose the leading chapter's complete direct outline, independent of rank."""

from __future__ import annotations

import re
from uuid import UUID

from .compose import BriefPlan
from .contract import ReadChapter, ReadClaim, ReadingFocus, ReadPoint
from .outline import Area, authored, chapters
from .proceedings import _CANDIDATE, _CLOSE, _EVAL, _REGISTER, _records
from .sources import Document


def example_text(p: ReadPoint, text: dict[str, str]) -> str:
    """The title identifies a section. Only a complete row or roster can illustrate it."""
    if p.record_role == "阶段记录":
        if p.continuation:
            raise ValueError("reading_register_preview")
        return "归纳表中的阶段记录"
    from .record_digest import Row, _roster
    from .record_view import Fact, _keys

    if p.record_role != "评估候选" or not p.continuation:
        return ""
    labels = p.labels[-len(p.continuation) - 1 :]
    body = text[labels[0]]
    fact = Fact(0, p, body, "\n".join(text[k] for k in labels))
    subject = next((k for k in _keys(fact) if " · " in k), "")
    claim = ReadClaim(text="评估候选", labels=p.labels, axis=subject)
    summary = _roster(Row(None, fact, claim), [], text)
    if not summary:
        return ""
    return (subject + "　" if subject else "") + summary[0].text + "列入评估不表示已经选定。"


def _illustrate(plan: BriefPlan, d: Document, head: Area, key: str, focus: ReadingFocus) -> ReadPoint | None:
    # Build into a temporary set. A rejected row must leave no orphan locators.
    question = focus.model_copy(
        update={
            "topic": head.heading.text,
            "terms": (head.heading.text.strip(),),
            "purpose": "status",
            "target": "proceedings",
        }
    )
    entries = _records(d, question, head.heading)
    for entry in entries:
        item = entry.item
        if entry.role not in {"评估候选", "阶段记录"} or (
            entry.role == "阶段记录" and len(item.body.text) > 215
        ):
            continue
        if len(item.positions()) > 48:
            continue
        refs = plan.wanted.copy()

        def identify(i: int) -> str:
            return refs.setdefault((d.source.version_id, i), f"E{len(refs) + 1}")

        point = ReadPoint(
            category=item.kind,
            labels=tuple(identify(i) for i in item.positions()),
            summary="",
            chapter=key,
            record_role=entry.role,
            qualifications=item.qualifiers,
            topics=item.topics,
            continuation=tuple(identify(u.pos) for u in item.details),
        )
        if key not in point.labels or len(refs) > 140:
            continue
        originals = {label: d.units[i].text for (_, i), label in refs.items()}
        display = example_text(point, originals)
        if display:
            plan.wanted.update(refs)
            return point.model_copy(update={"summary": display})
    return None


def attach_index(
    plan: BriefPlan, docs: tuple[Document, ...], focus: ReadingFocus, *, with_examples: bool = False
) -> None:
    if len(docs) != 1 or focus.target or focus.purpose != "overview" or focus.terms:
        return
    d = docs[0]
    b = plan.documents[0]
    if d.source.kind != "MEETING_RECORD" or not b.source.identity or not b.chapters:
        return
    origin = {label: i for (_, i), label in plan.wanted.items()}
    lead = origin[b.chapters[0].label]
    structure = authored(d)
    by_index = {x.heading.pos: x for x in structure}
    if lead not in by_index:
        return
    main = [x for x in structure if x.parent == lead]
    # Do not label a truncated subset as a complete directory.
    if not 2 <= len(main) <= 24:
        return
    ids = {origin[c.label]: c.label for c in b.chapters}
    extras = []

    def add(s: Area) -> str:
        i = s.heading.pos
        if i in ids:
            return ids[i]
        key = plan.wanted.setdefault((d.source.version_id, i), f"E{len(plan.wanted) + 1}")
        ids[i] = key
        safe = (
            s.unique
            and len(s.heading.text.strip()) <= 96
            and not re.search(r'[“”"」’‘\x27\x60》\n]', s.heading.text)
        )
        extras.append(
            ReadChapter(
                label=key,
                parent=ids.get(s.parent) if s.parent is not None else None,
                body_blocks=s.body,
                can_focus=safe,
            )
        )
        return key

    direct = tuple(add(x) for x in main)
    # Make deeper sections containing an authored register or a captioned
    # evaluation list reachable in one click. No subject dictionary is needed.
    deep = _deep(d, by_index[lead], {a.heading.pos for a in main}, by_index)
    if len(deep) <= 12:
        for k in sorted(deep):
            add(by_index[k])
    examples = []
    if with_examples and len(deep) <= 12:
        for k in sorted(deep)[:3]:
            if by_index[k].unique and (item := _illustrate(plan, d, by_index[k], ids[k], focus)):
                examples.append(item)
    plan.documents = (
        b.model_copy(
            update={
                "chapters": (*b.chapters, *extras),
                "agenda_sections": direct,
                "agenda_examples": tuple(examples),
            }
        ),
    )


def _deep(d: Document, lead: Area, main: set[int], by_index: dict[int, Area]) -> set[int]:
    deep = set()
    for u in d.units[lead.heading.pos : lead.end]:
        if u.section is None or not u.prose_cell or not u.eligible:
            continue
        kind, _, r, c = u.prose_cell
        if r or c:
            continue
        area = by_index.get(u.section)
        if not area or area.parent not in main:
            continue
        if (kind == "fields" and _REGISTER.search(u.text)) or (
            kind == "caption" and all(rx.search(u.text) for rx in (_CANDIDATE, _EVAL, _CLOSE))
        ):
            deep.add(u.section)
    return deep


def _paired_chapters(docs: tuple[Document, ...]) -> tuple[str, list[tuple[Area, ...]]] | None:
    """Only compare complete sibling lists below a unique common chapter.
    An example must be a uniquely shared, explicitly structured subtopic.
    """
    from .extract import identity
    from .record_digest import _NUMBER

    if len(docs) != 2 or any(d.source.kind != "MEETING_RECORD" for d in docs):
        return None
    series = set()
    numbers = set()
    lists = []
    topics = []
    for d in docs:
        label = identity(d)[1]
        matches = list(_NUMBER.finditer(label.text)) if label else []
        if len(matches) != 1:
            return None
        series.add(" ".join(matches[0]["series"].casefold().split()))
        numbers.add(int(matches[0]["n"]))
        top = chapters(d)
        if not top or not top[0].unique or len(top[0].heading.text) > 96:
            return None
        lead = top[0]
        areas = authored(d)
        by_id = {a.heading.pos: a for a in areas}
        direct = tuple(a for a in areas if a.parent == lead.heading.pos)
        if not 2 <= len(direct) <= 24 or len({a.heading.text.strip().casefold() for a in direct}) != len(
            direct
        ):
            return None
        anchors = _deep(d, lead, {a.heading.pos for a in direct}, by_id)
        names = {}
        for k in anchors:
            a = by_id[k]
            if a.unique and a.parent is not None and 2 <= len(a.heading.text.strip()) <= 96:
                names[
                    (by_id[a.parent].heading.text.strip().casefold(), a.heading.text.strip().casefold())
                ] = a
        topics.append(names)
        lists.append((lead, *direct))
    if (
        len(series) != 1
        or len(numbers) != 2
        or lists[0][0].heading.text.strip().casefold() != lists[1][0].heading.text.strip().casefold()
    ):
        return None
    common = topics[0].keys() & topics[1].keys()
    if len(common) != 1:
        return None
    key = next(iter(common))
    return topics[0][key].heading.text.strip(), [(*g, ts[key]) for g, ts in zip(lists, topics, strict=True)]


def comparison_focus(
    docs: tuple[Document, ...], question: str, base: ReadingFocus, issue: str, turn: UUID
) -> ReadingFocus | None:
    if (
        issue
        or base.purpose != "compare"
        or base.terms
        or base.refinements
        or base.category
        or base.origin not in {"none", "cleared"}
    ):
        return None
    # Refuse to replace a named topic or a constraint with an example.
    rest = re.sub(
        r"(?:相比|比较|对比|主要|哪些|一下|什么|有什么|不同|差别|变化|进展|区别|重点|帮助|总结|新内容|新增|来看|会议|纪要|报告|资料|文件|材料|两次|两份|上次|这次|本次|上届|这两次|上一次|这一次|前后|帮我|请|和|跟|与|把|有|的|比|下|是|了|呢|吗|都|[？?，,。 \t])",
        "",
        question,
    )
    if rest:
        return None
    pair = _paired_chapters(docs)
    if not pair:
        return None
    title, _ = pair
    return ReadingFocus(
        topic=title,
        terms=(title,),
        purpose="compare",
        origin="matched",
        turn_id=turn,
        target="proceedings",
        report_view="overview-v2",
    )


def compare_outline(plan: BriefPlan, docs: tuple[Document, ...], focus: ReadingFocus) -> bool:
    pair = _paired_chapters(docs)
    if not pair or pair[0] != focus.topic or not all(d.points for d in plan.documents):
        return False
    documents = []
    for brief, areas in zip(plan.documents, pair[1], strict=True):
        labels = {}
        viewed = []
        for area in areas:
            pos = area.heading.pos
            key = plan.wanted.setdefault((brief.source.version_id, pos), f"E{len(plan.wanted) + 1}")
            labels[pos] = key
            viewed.append(
                ReadChapter(
                    label=key,
                    parent=labels.get(area.parent) if area.parent is not None else None,
                    body_blocks=area.body,
                    can_focus=False,
                )
            )
        documents.append(brief.model_copy(update={"chapters": tuple(viewed)}))
    if len(plan.wanted) > 140:
        return False
    plan.documents = tuple(documents)
    plan.title = "两次会议 · 议题与进展"
    plan.guidance = f"以下以两份报告中都有结构化记录的“{focus.topic}”为例。" + plan.guidance
    plan.suggestions = (f"只比较“{focus.topic}”这一节。", "哪些还没定？")
    return True
