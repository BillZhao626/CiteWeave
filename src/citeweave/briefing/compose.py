"""Compose an extractive brief. Document voice and strength travel with each point."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from uuid import UUID

from .alignment import align
from .contract import (
    PROSE_FORMATS,
    ReadChapter,
    ReadingFocus,
    ReadPoint,
    ScheduleQuery,
    SourceBrief,
    TraceAnswer,
)
from .extract import Item, labelled_statement, select, topic_labels
from .outline import belongs, chapters
from .quantity import Value, asked_value
from .series import status_pair
from .sources import Document

NAMES = {
    "decision": "共识条目",
    "open": "待定事项",
    "unapproved": "未获批准",
    "proposal": "提案",
    "observation": "观察",
    "finding": "结论",
    "summary": "摘要",
    "mention": "相关段落",
    "identity": "资料身份",
}

_TECHNICAL = re.compile(r"\b(?:[A-Z]{2,8}\d{0,2})(?:/[A-Z]{2,8}\d{0,2})*\b")
_UNINFORMATIVE = {
    "PCM",
    "6GR",
    "NR",
    "RAN",
    "RAN1",
    "RANP",
    "6G",
    "5G",
    "3GPP",
    "3GPP2",
    "FFS",
    "TBD",
    "ETSI",
    "MCC",
    "CN",
    "E2",
    "DL",
    "UL",
}
_NUMERIC = re.compile(r"(?:\bbits?\b|GHz\b|dB\b|万元|[天周元％%]|个月|工作日)", re.I)


def _subject(item: Item) -> str:
    """Describe the topics visibly present, without turning co-occurrence into entailment."""
    tags = [s for s in item.topics if s not in _UNINFORMATIVE and not re.fullmatch(r"[A-Z]\d-\d+", s)]
    if not tags:
        return ""
    numerals = [x for x in tags if _NUMERIC.search(x)]
    symbols = [x for x in tags if _TECHNICAL.fullmatch(x) and x not in numerals]
    words = [x for x in tags if x not in numerals and x not in symbols]
    if any(re.fullmatch("BG[0-9]+", x) for x in symbols):
        words = [x for x in words if x != "基图"]
    if "矩阵" in words and re.search(r"(?i)\boptions?\b", item.body.text):
        words[words.index("矩阵")] = "矩阵选项"
    if "评估" in words and re.search(r"(?i)\bcandidates?\b", item.body.text):
        words[words.index("评估")] = "候选方案评估"
    if "UL" in item.topics and re.search(r"(?i)\bsupport\w*\b", item.body.text):
        words.append("上行支持")
    if re.search(r"(?i)\bextension\w*\b", item.body.text) and symbols:
        words.insert(0, "扩展")
    symbols = list(dict.fromkeys(symbols))
    if "扩展" in words and symbols:
        symbols[0] += " 扩展"
        words.remove("扩展")
    if "负载" in words and numerals:
        words[words.index("负载")] = numerals.pop(0) + " 负载"
    parts = words[:2]
    if numerals:
        parts.append(numerals[0])
    name = " 与 ".join(symbols[:2])
    detail = "及".join(parts)
    return "的".join(filter(None, [name, detail]))


def describe(item: Item) -> str:
    phrase = _subject(item)
    if item.kind == "decision":
        if "研究" in item.qualifiers:
            return "共识中列出的研究事项" + (f"涉及 {phrase}" if phrase else "")
        return ("共识中涉及 " + phrase) if phrase else "原文明确标出一项共识"
    if item.kind == "unapproved":
        return "原文记录未批准或未通过"
    if item.kind == "open":
        if len(item.body.text.strip()) < 48 and item.anchors and not item.anchors[-1].level:
            return f"{phrase or '该项'} 段落后仍有待定标记"
        return f"待定表述涉及 {phrase}" if phrase else "原文保留了待定或尚无共识的表述"
    if item.kind == "proposal":
        return ("提议涉及 " + phrase) if phrase else "文中的提议"
    if item.kind == "summary":
        return ("摘要提到 " + phrase) if phrase else "作者概述"
    if item.kind == "observation":
        return ("观察涉及 " + phrase) if phrase else "文中记录的观察"
    if item.kind == "finding":
        return ("结论段提到 " + phrase) if phrase else "原文结论"
    return ("本段提到 " + phrase) if phrase else "相关原文"


@dataclass
class BriefPlan:
    title: str
    guidance: str
    documents: tuple[SourceBrief, ...]
    suggestions: tuple[str, ...]
    wanted: dict[tuple[UUID, int], str]
    excluded: dict[tuple[UUID, int], str] = field(default_factory=dict)
    schedule_query: ScheduleQuery | None = None
    trace_answer: TraceAnswer | None = None


def identify_record(plan: BriefPlan, document: Document) -> None:
    """Keep a title proof even on a follow-up with no matching passage."""
    (brief,) = plan.documents
    title = document.units[0]
    if (
        not title.eligible
        or title.boundary
        or title.table
        or brief.source.version_id != document.source.version_id
    ):
        raise ValueError("reading_title_invalid")
    label = plan.wanted.setdefault((document.source.version_id, 0), f"E{len(plan.wanted) + 1}")
    source = brief.source.model_copy(update={"identity": label, "label": title.text})
    plan.documents = (brief.model_copy(update={"source": source}),)


_PEOPLE = re.compile(
    r"(?:与会人(?:员)?|出席(?:人员|名单)|参会(?:人(?:员)?|名单)|参会者|签到表|通讯录|联系人(?:列表)?|"
    r"(?:meeting )?(?:participants?|attendees?|attendance|contacts?))"
    r"(?:\s*[(（][^()（）\r\n]{1,40}[)）])?\s*[:：]?",
    re.I,
)
_PROFILE = re.compile(r"\[\s*@[^]\s]{1,64}\]\s*\(\s*https?://|(?:mailto:|[\w.+-]+@[\w.-]+\.\w+)", re.I)


def _content(doc: Document) -> Document:
    """Selection-only mask. A directory is still accessible in the original."""
    if doc.source.kind != "UNCLASSIFIED" or doc.source.format not in PROSE_FORMATS:
        return doc
    people_level = 0
    masked = []
    for row in doc.units:
        if row.level and row.level <= people_level:
            people_level = 0
        if row.level and not people_level and _PEOPLE.fullmatch(row.text.strip(" \t#*_")):
            people_level = row.level
        if people_level or ("@" in row.text or "mailto:" in row.text.lower()) and _PROFILE.search(row.text):
            masked.append(row.pos)
    if not masked:
        return doc
    units = list(doc.units)
    for pos in masked:
        units[pos] = replace(units[pos], eligible=False, boundary=True)
    return replace(doc, units=tuple(units))


def _source_label(item: Item, value: Value | None) -> str:
    """A locatable caption, with no relationship inferred between tags."""
    body = item.body
    if value is not None and (at := value.location(body.text)) is not None:
        return f"{body.location} · {body.text[at[0] : at[1]]}"
    for row in reversed(item.anchors):
        if row.level and row.text.strip() and len(row.text.strip()) <= 96:
            return f"{body.location} · {row.text.strip()}"
    return body.location


def compose(
    documents: tuple[Document, ...],
    focus: ReadingFocus,
    issue: str,
    *,
    question: str = "",
    eligible_clauses: frozenset[tuple[UUID, tuple[int, ...]]] = frozenset(),
    source_labels: bool = False,
) -> BriefPlan:
    refs: dict[tuple[UUID, int], str] = {}

    def cite(doc: Document, pos: int) -> str:
        key = (doc.source.version_id, pos)
        if key not in refs:
            refs[key] = f"E{len(refs) + 1}"
        return refs[key]

    documents = tuple(_content(doc) for doc in documents)
    label_by_source = (
        source_labels
        and not issue
        and len(documents) == 1
        and documents[0].source.kind == "UNCLASSIFIED"
        and documents[0].source.format == "DOCX"
        and focus.purpose == "find"
        and not focus.target
        and not focus.category
    )
    measurement = asked_value(question) if label_by_source else None
    parts = []
    excluded: dict[tuple[UUID, int], str] = {}
    paired = align(documents, focus) if not issue else None
    ordered = status_pair(documents, focus, question) if not issue else ()
    for index, doc in enumerate(documents):
        if paired:
            areas, sel = paired.sides[index]
        elif ordered:
            areas, sel = (), ordered[index]
        else:
            areas = chapters(doc) if focus.purpose == "overview" and not focus.terms else ()
            sel = select(doc, focus, areas, question=question if len(documents) == 1 else "")
            # Do not pass a different test value as a rule to a sibling version.
            # Only a complete previously cited group may rescue an empty exact match.
            if (
                not sel.items
                and eligible_clauses
                and any(vid == doc.source.version_id for vid, _ in eligible_clauses)
            ):
                possible = select(doc, focus, areas, question=question)
                if len(possible.items) == 1:
                    item = possible.items[0]
                    whole = (item.body.pos, *(u.pos for u in item.details))
                    if (doc.source.version_id, whole) in eligible_clauses:
                        sel = possible
        if sel.excluded:
            excluded[doc.source.version_id, sel.excluded.pos] = f"X{len(excluded) + 1}"
        identity = cite(doc, sel.identity.pos) if sel.identity else None
        ids = {s.heading.pos: cite(doc, s.heading.pos) for s in areas}
        nav = tuple(
            ReadChapter(
                label=ids[s.heading.pos],
                parent=ids[s.parent] if s.parent in ids else None,
                body_blocks=s.body,
                can_focus=bool(
                    s.unique
                    and len(s.heading.text.strip()) <= 96
                    and not re.search(r'[“”"」’`》\n]', s.heading.text)
                ),
            )
            for s in areas
        )

        # Keep discovery hints out of the visible summary. Older points,
        # dedicated views and multi-line conditions retain their own contract.
        def as_point(i: Item) -> ReadPoint:
            literal = not focus.target and not paired and not ordered and labelled_statement(i)
            topics = i.topics
            if literal:
                # An intact quote needs no inferred tags. Compute them only
                # for the same two-source decision as highlights.parallel().
                topics = (
                    topic_labels(i.body.text, check_compounds=True)
                    if focus.needs_parallel_topics(len(documents))
                    else ()
                )
            return ReadPoint(
                category=i.kind,
                chapter=ids[area.heading.pos] if (area := belongs(areas, i.body.pos)) else None,
                summary=i.body.text
                if literal
                else _source_label(i, measurement)
                if label_by_source
                else describe(i),
                qualifications=i.qualifiers,
                topics=topics,
                matches=tuple(term for term in focus.aspects if term in i.body.text),
                labels=tuple(cite(doc, pos) for pos in i.positions()),
                continuation=tuple(cite(doc, u.pos) for u in i.details),
            )

        points = tuple(as_point(i) for i in sel.items)
        source = doc.source.model_copy(update=dict(matched=sel.matched, label=sel.label, identity=identity))
        parts.append(SourceBrief(source=source, chapters=nav, points=points, found=tuple(sel.counts.items())))
    output = tuple(parts)
    if paired:
        count = len(output[0].chapters)
        n, m = paired.total
        guidance = "按同名章节核对。A、B 按你选择的顺序排列，措辞不同不能说明新旧或是否生效。"
        if count < n or count < m:
            guidance += f"本次对齐 {count} 组。A 有 {n - count} 节、B 有 {m - count} 节未对齐，可单独查看，不能据此认定新增或删除。"
        return BriefPlan(
            "两份资料的逐项对照",
            guidance,
            output,
            ("哪些已经明确，哪些还在讨论？", "还有哪些没定下来？"),
            refs,
        )
    many = len(documents) > 1
    vendors = all(d.source.kind == "VENDOR_CONTRIBUTION" for d in output)
    meetings = all(d.source.kind == "MEETING_RECORD" for d in output)
    subject = focus.topic or ("会议" if meetings else "文档")
    if focus.refinements:
        subject = " · ".join(dict.fromkeys([subject, *focus.refinements]))
    missing = sum(not d.points for d in output)
    title = subject + "要点"
    if focus.target == "study":
        title = "研究方法、结果与局限"
    elif focus.purpose == "clarify":
        title = "确认阅读范围"
    elif focus.purpose == "overview" and not focus.topic and len(output) == 1 and meetings:
        title = output[0].source.label if output[0].source.identity else "会议报告概览"
    elif focus.category:
        title = subject + " · " + NAMES[focus.category]
    elif focus.purpose == "status":
        title = subject + (
            " · 共识与待定" if meetings else " · 事项进展" if focus.target else " · 结论与提案"
        )
    elif many:
        title = subject + (" · 各方提案" if vendors else " · 跨会对照" if meetings else " · 资料对照")
    elif focus.purpose == "find":
        title = subject if focus.refinements else subject + " · 原文定位"
    if issue:
        guidance = issue
    elif missing == len(output):
        guidance = "在可读正文中没有找到符合当前条件的完整段落。可以换用原文中的关键词，或取消主题限定。"
    elif missing:
        guidance = f"有 {missing} 份资料未找到匹配段落。未命中不代表资料没有涉及该主题。"
    elif vendors:
        guidance = "以下是各方在材料中的提议。会议是否采纳，需另查会议记录。"
    elif meetings:
        guidance = "会议共识可能只确定研究方向。待定标记与适用条件需结合原文阅读。"
    else:
        guidance = "按正文结构选出代表性段落。可点击引用查看上下文。"
    if focus.aspects and not issue:
        covered = {k for d in output for p in d.points for k in p.matches}
        absent = [s for s in focus.aspects if s not in covered]
        if absent:
            guidance = "当前标题下没有找到同时满足所问条件的“" + "、".join(absent) + "”原文。"
        else:
            guidance = "只列当前标题下匹配的段落。点击引用，可对照本节的其他内容。"
    queries = []
    if focus.terms:
        if any(any(k == "open" for k, _ in d.found) for d in output) and focus.category != "open":
            queries.append("还有哪些没定下来？")
        if many and focus.purpose != "compare":
            queries.append("围绕这个主题，几份材料有什么不同？")
        queries.append("取消主题限定，概括全文")
    else:
        queries.extend(
            ["哪些已经明确，哪些还在讨论？", "比较这几份资料" if many else "总结这份资料的主要内容"]
        )
    return BriefPlan(title, guidance, output, tuple(queries), refs, excluded)
