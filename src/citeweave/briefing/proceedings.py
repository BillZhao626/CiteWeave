"""Read an authored decision log in its own agenda, including Word prose.

The caller must authenticate the versions and rebind every emitted paragraph.
A topic is a navigation bound. A paper title can explain a miss but can never
supply a claim. An evaluation roster can never make a proposal binding.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from uuid import UUID

from .compose import BriefPlan, describe
from .contract import STATUS_ROLES, Reading, ReadingFocus, ReadPoint, ReadRequest, SourceBrief
from .extract import (
    _REFERENCES,
    Item,
    _details,
    _status,
    chapter_candidates,
    identity,
    section_units,
    topic_labels,
)
from .focus import (
    _BACK_TO_SOURCE,
    _IGNORE,
    _LITERAL,
    _QUANTITY,
    _UNSUPPORTED,
    NEED_PAIR,
    UNKNOWN_RETURN,
    VOCABULARY,
    _terms,
    _wanted,
    clause_matches,
    pattern,
    refinements,
    returning,
)
from .sources import Document, Unit


@dataclass(frozen=True, slots=True)
class Entry:
    item: Item
    role: str

    @property
    def body(self) -> str:
        return "\n".join(u.text.strip() for u in (self.item.body, *self.item.details))


# A register pairs an explicit reporting prompt with one or more complete
# statements. The left cell on a *different row* must never lend a status.
_FACT = re.compile(
    r"\b(?:agree[ds]?|report(?:s|ed)?|concluded?|decided|adopted|determined|approved|observed)\b|已(?:通过|同意|决定)|达成(?:共识|一致)|会议(?:同意|决定)",
    re.I,
)
_CONTINUE = re.compile(r"\b(?:plans?|intend[s]?|proposes?)\b|(?:计划|拟继续|打算)", re.I)
_STOP = re.compile(r"\b(?:not to|will not|discontinue|no longer)\b|不再|暂不|终止", re.I)
_ASK = re.compile(
    r"\b(?:needs?|requests?|requires?)\b.{0,70}\b(?:guidance|approval|decision|direction)\b|提请.{0,28}(?:决策|指导|批准)|尚需.{0,20}批准",
    re.I,
)
_REGISTER = re.compile(
    r"\b(?:agreed|discussed|observed|plans?|requests?|conclusions?|decisions?|results?|agrees?|status|actions?)\b|结论|决定|决议|计划|共识|请求|进展|待议",
    re.I,
)
_PAPER = re.compile(r"^\s*[A-Z][A-Za-z0-9.]{0,12}[-–]\d{4,}\b")
_CANDIDATE = re.compile(r"\b(?:candidates?|options?|alternatives?)\b|候选|备选", re.I)
_EVAL = re.compile(
    r"\b(?:evaluat\w+|assess\w*|test(?:ing)?|compar(?:e|ison))\b|评估|测评|比选|评测|测试", re.I
)
_CLOSE = re.compile(r"\b(?:below|following|as follows)\b|如下|下列", re.I)
_PENDING = re.compile(r"\b(?:FFS|TBD|pending|undecided|no consensus)\b|待定|待议|未定|未达成共识", re.I)
_SUPPORT = re.compile(r"\bfollowing is supported\b|(?:下列|以下)意见获支持", re.I)
_ORDER = re.compile(
    r"\b(?:mandatory|obligatory|normative|standard|adopted|required|binding|enforced)\b|必须|硬性要求|已经?写入|正式(?:生效|规定|标准)|是标准|现行|强制|已(?:经)?采纳|必须执行|要照做|定稿",
    re.I,
)
_OTHER = re.compile(r"切换|换(?:个|一个)?话题|另外(?:一|看)|不谈|先不看|跳过|不聊|改看")
_DETAIL = re.compile(
    r"细节|具体|怎么说|说了什么|进展|哪些|什么情况|怎么定|呢[？?]?$|定了|怎么变|延续|刚才|之前|这个|这项"
)
_TOPIC = re.compile(r"分别|各(?:自)?(?:有|是|怎么|提)|和|以及|[、,，]|\b(?:vs|and|versus)\b", re.I)


def _row_role(text: str) -> str:
    if _ASK.search(text):
        return "请求指导"
    if _CONTINUE.search(text):
        return "后续不再推进" if _STOP.search(text) else "研究计划"
    if _PENDING.search(text):
        return "含未决项"
    if _FACT.search(text):
        return "阶段记录"
    return ""


def _register(doc: Document, lead: Item) -> tuple[Entry, ...]:
    """A conclusion immediately introducing a field/value register."""
    if lead.kind != "finding" or not lead.signal or not lead.anchors or not lead.anchors[0].level:
        return ()
    start = lead.body.pos + 1
    if start >= len(doc.units):
        return ()
    top = doc.units[start].prose_cell
    if top is None or top[0] != "fields" or top[2:] != (0, 0):
        return ()
    rows: list[list[tuple[Unit, Unit]]] = []
    current = None
    for u in doc.units[start : start + 65]:
        cell = u.prose_cell
        if not cell or cell[:2] != top[:2]:
            if u.table and (not u.eligible or u.boundary):
                return ()
            break
        if not u.table or u.cell or not u.eligible or u.boundary or u.section != lead.body.section:
            return ()
        row, col = cell[2:]
        if col == 0:
            if row != len(rows):
                return ()
            current = u
            rows.append([])
        elif current and row == len(rows) - 1 and col == 1:
            rows[-1].append((current, u))
        else:
            return ()
    else:
        if len(doc.units) > start + 64:
            return ()
    if not rows or not all(rows):
        return ()
    found = []
    for pair in rows:
        for subject, line in pair:
            if (
                not _REGISTER.search(subject.text)
                or len(subject.text) > 210
                or not 10 <= len(line.text.strip()) <= 1100
                or not (role := _row_role(line.text))
            ):
                continue
            item = Item(
                "summary",
                line,
                (*lead.anchors, lead.body, subject),
                _status(line.text),
                topic_labels(line.text),
                True,
                True,
            )
            found.append(Entry(item, role))
    return tuple(found)


def _roster(doc: Document, parent: Item) -> Item | None:
    """Attach one immediately adjacent framed evaluation list, all or none."""
    if (
        parent.kind != "decision"
        or not parent.signal
        or not parent.details
        or not _CANDIDATE.search(parent.body.text)
        or not _EVAL.search(parent.body.text)
        or "清单未完整解析" in parent.qualifiers
    ):
        return None
    last = parent.details[-1].pos
    cap = doc.units[last + 1 : last + 3]
    if len(cap) != 2:
        return None
    label, first = cap
    if (
        not label.prose_cell
        or label.prose_cell[0] != "caption"
        or label.cell
        or not label.eligible
        or label.boundary
        or label.section != parent.body.section
        or len(label.text) > 200
        or not _CANDIDATE.search(label.text)
        or not _EVAL.search(label.text)
        or not _CLOSE.search(label.text)
        or first.numbering is None
    ):
        return None
    parts = []
    for u in doc.units[first.pos : first.pos + 25]:
        if u.numbering != first.numbering:
            if u.numbering and u.numbering[0] == first.numbering[0]:
                return None
            break
        if (
            not u.eligible
            or u.table
            or u.level
            or u.boundary
            or u.section != parent.body.section
            or not u.text.strip()
            or _REFERENCES.match(u.text.strip())
        ):
            return None
        parts.append(u)
    if not 2 <= len(parts) <= 24:
        return None
    details = (*parent.details, label, *parts)
    if sum(len(x.text) for x in details) > 3200:
        return None
    return replace(
        parent,
        details=details,
        qualifiers=tuple(
            dict.fromkeys((*parent.qualifiers, "评估候选", *_status("\n".join(x.text for x in parts))))
        ),
    )


def _records(doc: Document, focus: ReadingFocus, head: Unit) -> tuple[Entry, ...]:
    items = chapter_candidates(doc, focus.model_copy(update={"target": None, "refinements": ()}), head)
    output: list[Entry] = []
    pending = []
    for raw in items:
        if not raw.anchors or raw.anchors[0].pos != head.pos:
            continue
        if raw.kind == "finding":
            output.extend(_register(doc, raw))
        if raw.kind == "decision":
            item = _details(doc, raw)
            roster = _roster(doc, item)
            if roster:
                output.append(Entry(roster, "评估候选"))
            elif "清单未完整解析" in item.qualifiers:
                # The unfinished parent may name the subject of subsequent
                # entries. Do not assert an incomplete list as a conclusion.
                if re.search(r"\([^)]{1,36}\)", item.body.text):
                    output.append(Entry(item, "范围说明"))
            else:
                role = (
                    "支持意见"
                    if _SUPPORT.search(item.body.text)
                    else "含未决项"
                    if "含待定项" in item.qualifiers
                    else "研究事项"
                    if "研究" in item.qualifiers
                    else "会议记录"
                )
                output.append(Entry(item, role))
        elif raw.kind == "open":
            pending.append(Entry(raw, "待定"))
    used = {k for row in output for k in row.item.positions()}
    output.extend(x for x in pending if x.item.body.pos not in used)
    return tuple(output)


def _words(text: str) -> tuple[str, ...]:
    # Keep title-case terms as well as acronyms. A hyphen boundary may denote
    # a component of a named option, never a substring of another identifier.
    return tuple(
        dict.fromkeys(
            x
            for m in _LITERAL.finditer(_QUANTITY.sub(" ", text))
            if (x := m.group().strip(".")) and x.casefold() not in _IGNORE
        )
    )


def mentions(term: str, text: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])", text, re.I))


def _headings(doc: Document) -> tuple[Unit, ...]:
    return tuple(
        u
        for u in doc.units
        if u.level and u.eligible and not u.table and not u.boundary and 1 <= len(u.text.strip()) <= 96
    )


def _exact(doc: Document, terms: tuple[str, ...]) -> Unit | None:
    hits = [u for u in _headings(doc) if pattern(terms).fullmatch(u.text.strip())]
    return hits[0] if len(hits) == 1 else None


def _joint_title(docs: tuple[Document, ...], names: tuple[str, ...]) -> str:
    if not names or len(names) > 6:
        return ""
    # Discover a chapter only if the names meet under one common heading.
    # Paper titles may locate the chapter. They do not prove any conclusion.
    common = None
    for d in docs:
        heads = {h.pos: h.text.strip().casefold() for h in _headings(d)}
        hits: dict[int, set[str]] = defaultdict(set)
        for u in d.units:
            if u.eligible and u.section in heads and u.section is not None:
                hits[u.section].update(n for n in names if mentions(n, u.text))
        found = {heads[i] for i, v in hits.items() if len(v) == len(names)}
        common = found if common is None else common & found
    if common and len(common) == 1:
        return next(h.text.strip() for h in _headings(docs[0]) if h.text.strip().casefold() in common)
    return ""


def _chapter(docs: tuple[Document, ...], q: str, base: ReadingFocus) -> tuple[str, tuple[str, ...]] | None:
    choices = []
    for key, terms in VOCABULARY.items():
        if pattern(terms).search(q):
            choices.append((key, terms))
    if base.topic and base.origin in {"explicit", "matched"} and base.terms:
        choices.append((base.topic, base.terms))
    for title in _headings(docs[0]):
        t = title.text.strip()
        if len(t) >= 3 and pattern((t,)).search(q):
            choices.append((t, (t,)))
    distinct: dict[tuple[int, ...], tuple[str, tuple[str, ...]]] = {}
    for topic, terms in choices:
        heads = tuple(_exact(d, terms) for d in docs)
        if all(heads):
            distinct.setdefault(tuple(h.pos for h in heads if h), (topic, terms))
    return next(iter(distinct.values())) if len(distinct) == 1 else None


def _resolve(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    base: ReadingFocus,
    issue: str,
) -> ReadingFocus | None:
    raw = request.question
    if (
        not 1 <= len(docs) <= 2
        or any(d.source.kind != "MEETING_RECORD" for d in docs)
        or _UNSUPPORTED.search(raw)
        or base.origin == "cleared"
        or (issue == NEED_PAIR and not re.search(r"分别|各自", raw))
    ):
        return None
    q = _wanted(_BACK_TO_SOURCE.sub(" ", raw))
    chapter = _chapter(docs, q, base)
    if issue == UNKNOWN_RETURN:
        # Returning to files need not mean returning to the last topic. A
        # new chapter must be named literally and unambiguously on every side.
        if not chapter or not pattern(chapter[1]).search(q):
            return None
        issue = ""
    active = (
        prior.focus
        if (
            prior
            and prior.focus.terms
            and set(prior.effective_ids) & set(request.version_ids)
            and not _OTHER.search(q)
            and not re.search(r"全文|整份|全篇|所有议题|整场|整个会议", q)
        )
        else None
    )
    names = _words(q)
    facets = refinements(q)
    if any(_QUANTITY.fullmatch(f) for f in facets):
        return None
    fields = tuple(f for f in facets if f not in names)
    if not chapter and active and all(_exact(d, active.terms) for d in docs):
        if (
            names
            or facets
            or returning(raw)
            or base.purpose in {"compare", "status"}
            or _ORDER.search(q)
            or _DETAIL.search(q)
            or base.origin == "continued"
        ):
            chapter = (active.topic, active.terms)
    inherited = bool(chapter and active and active.terms == chapter[1] and not _chapter(docs, q, base))
    if not chapter and names and (_DETAIL.search(q) or base.purpose in {"compare", "status", "overview"}):
        if not (inferred := _joint_title(docs, names)):
            return None
        chapter = (inferred, _terms(inferred))
    if not chapter:
        return None
    topic, terms = chapter
    in_heading = set(x.casefold() for t in terms for x in _words(t))
    scopes = {t.casefold() for f in fields for t in _terms(f)}
    names = tuple(n for n in names if n.casefold() not in in_heading | scopes)
    if len(names) > 6:
        return None
    if inherited and active and not names and not fields and not returning(raw):
        names = active.aspects
        fields = active.refinements
    if not names and not fields and not inherited and issue and not _DETAIL.search(raw):
        return None
    parent = turn
    if inherited and prior:
        parent = prior.id if returning(raw) else prior.focus.turn_id or prior.id
    return ReadingFocus(
        topic=topic,
        terms=terms,
        turn_id=parent,
        origin=("returned" if returning(raw) else "continued") if inherited else "explicit",
        target="proceedings",
        report_view="section-v2",
        purpose="compare" if len(docs) > 1 else "status",
        category=base.category,
        aspects=names,
        refinements=fields,
    )


def _scope_item(doc: Document, head: Unit, term: str) -> Entry | None:
    section = section_units(doc, head)
    matches = [u for u in section if u.eligible and mentions(term, u.text)]
    if matches and all(_PAPER.search(u.text) for u in matches):
        return Entry(Item("mention", matches[0], (head,), ("题录",)), "题录")
    return None


def _subtopics(text: str) -> set[str]:
    return set(re.findall(r"\b[A-Z]{2,10}\d{1,3}\b", text))


def _choose(
    docs: tuple[Document, ...], focus: ReadingFocus, question: str, heads: tuple[Unit, ...]
) -> list[list[Entry]]:
    all_rows = [_records(d, focus, h) for d, h in zip(docs, heads, strict=True)]
    subjects = focus.aspects
    qualifiers = focus.refinements
    # Across records, use a named link from the actual body, not a heading or a
    # retrieval score. Single-record adjacency never supplies that link.
    ties = {
        k
        for rows in all_rows
        for e in rows
        if e.role == "范围说明" and any(mentions(term, e.body) for term in subjects)
        for k in _subtopics(e.body)
    }
    selected = []
    for doc, head, rows in zip(docs, heads, all_rows, strict=True):
        take = []
        for e in rows:
            if qualifiers and not all(clause_matches(f, e.body) for f in qualifiers):
                continue
            if subjects and not any(mentions(t, e.body) for t in subjects) and not ties & _subtopics(e.body):
                continue
            if focus.category == "open" and e.role not in {"待定", "含未决项", "请求指导", "支持意见"}:
                continue
            if focus.category == "decision" and e.role in {"研究计划", "后续不再推进", "请求指导", "待定"}:
                continue
            take.append(e)
        for term in subjects:
            if not any(mentions(term, e.body) for e in take):
                title = _scope_item(doc, head, term)
                if title and not qualifiers:
                    # Keep the failed literal visible. Present only qualified
                    # agenda neighbours under their own documented subjects.
                    take.append(title)
                    others = [e for e in rows if e.item.kind == "decision" and e.role != "范围说明"]
                    # Where a specific term already has a proved link across
                    # the selected records, don't refill with its neighbours.
                    explicit_link = bool(
                        focus.report_view
                        and any(mentions(term, e.body) for source in all_rows for e in source)
                    )
                    if len(others) <= 4 and not focus.category and not explicit_link:
                        take.extend(e for e in others if e not in take)
        selected.append(take)
    return selected


def _same_explicit_heading(heads: tuple[Unit, ...], question: str) -> bool:
    return (
        len(heads) == 2
        and heads[0].text.strip().casefold() == heads[1].text.strip().casefold()
        and bool(pattern((heads[0].text.strip(),)).search(_wanted(question)))
    )


def build_log(docs: tuple[Document, ...], focus: ReadingFocus, question: str) -> BriefPlan | None:
    if not 1 <= len(docs) <= 2 or any(d.source.kind != "MEETING_RECORD" for d in docs):
        return None
    heads = tuple(h for d in docs if (h := _exact(d, focus.terms)))
    if len(heads) != len(docs):
        return None
    selections = _choose(docs, focus, question, heads)
    if not any(selections) and not (_ORDER.search(question) or focus.aspects):
        return None
    if focus.report_view == "section-v3" and not _same_explicit_heading(heads, question):
        return None
    if not any(
        any(
            e.role
            in {
                "评估候选",
                "范围说明",
                "阶段记录",
                "含未决项",
                "题录",
                "请求指导",
                "支持意见",
                "研究计划",
                "后续不再推进",
            }
            for e in rows
        )
        for rows in selections
    ) and not _ORDER.search(question):
        # Simple decisions and pending items are sufficient under a common
        # *explicit* heading. Do not sample an unrelated overview to fill gaps.
        if not (
            all(selections)
            and focus.origin == "explicit"
            and all(pattern((head.text.strip(),)).search(_wanted(question)) for head in heads)
            and not focus.aspects
            and not focus.refinements
        ):
            return None
    refs: dict[tuple[UUID, int], str] = {}
    docs_out = []
    misses = []
    for doc, chapter, rows in zip(docs, heads, selections, strict=True):

        def cite(pos: int, version: UUID = doc.source.version_id) -> str:
            return refs.setdefault((version, pos), f"E{len(refs) + 1}")

        name, record_title = identity(doc)
        title_id = cite(record_title.pos) if record_title else None
        matches = tuple(t for t in focus.aspects if any(mentions(t, e.body) for e in rows))
        missing = [t for t in focus.aspects if t not in matches]
        if missing:
            misses.append(f"{name} 的该节未定位到 {'、'.join(missing)} 的独立结论。")
        points: list[ReadPoint] = []
        for row in rows:
            item = row.item
            positions = item.positions()
            if len(positions) > 48 or len(points) >= 24 or len(refs) > 140:
                return None
            points.append(
                ReadPoint(
                    category=item.kind,
                    labels=tuple(cite(i) for i in positions),
                    summary=describe(item),
                    record_role=row.role,
                    qualifications=item.qualifiers,
                    topics=item.topics,
                    matches=tuple(t for t in matches if mentions(t, row.body)),
                    continuation=tuple(cite(u.pos) for u in item.details),
                )
            )
        src = doc.source.model_copy(
            update={
                "label": name,
                "identity": title_id,
                "matched": sum(
                    1
                    for u in section_units(doc, chapter)
                    if u.eligible and pattern(focus.terms).search(u.text)
                ),
            }
        )
        docs_out.append(
            SourceBrief(
                source=src, points=tuple(points), found=tuple(Counter(p.category for p in points).items())
            )
        )
    title = " · ".join(dict.fromkeys([focus.topic, *focus.aspects, *focus.refinements]))
    title += " · " + ("跨会对照" if len(docs) > 1 else "会议进展")
    guide = "".join(misses)
    if _ORDER.search(question):
        guide = (
            "仅凭所选会议报告，不能认定为现行标准的强制要求。要判断是否必须使用，还需核对适用版本的正式规范。"
            + guide
        )
    elif any(e.role == "评估候选" for rows in selections for e in rows):
        guide += "列入评估只说明可以参加比较，不能据此认定方案已被选定。"
    else:
        guide += "以下是会议记录中的表述，正式要求以对应版本的规范为准。"
    plan = BriefPlan(title, guide, tuple(docs_out), ("哪些还没定？", "这些已经是正式标准了吗？"), refs)
    if focus.report_view == "overview-v2":
        from .report_index import compare_outline

        if not compare_outline(plan, docs, focus):
            return None
    return plan


def proceedings_plan(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    base: ReadingFocus,
    issue: str,
) -> tuple[ReadingFocus, BriefPlan] | None:
    focus = _resolve(docs, request, turn, prior, base, issue)
    if not focus:
        from .report_index import comparison_focus

        focus = comparison_focus(docs, request.question, base, issue, turn)
    if not focus:
        return None
    plan = build_log(docs, focus, request.question)
    if (
        plan
        and focus.report_view == "section-v2"
        and len(docs) == 2
        and focus.origin == "explicit"
        and not (focus.category or focus.aspects or focus.refinements)
        and all(d.points for d in plan.documents)
        and any(p.record_role in {"待定", "含未决项"} for d in plan.documents for p in d.points)
        and all(p.record_role in STATUS_ROLES for d in plan.documents for p in d.points)
        and _same_explicit_heading(tuple(h for d in docs if (h := _exact(d, focus.terms))), request.question)
    ):
        # New narrow comparisons retain both sides. Old v2 receipts stay immutable.
        focus = focus.model_copy(update={"report_view": "section-v3"})
    return (focus, plan) if plan else None
