"""Match reader words to authorized text, then require the right kind of evidence.

Only authored headings and user terms become a carried topic. Measurements
and weekdays qualify one turn. No inferred value or source order is published.
"""

from __future__ import annotations

import re
from collections import Counter
from uuid import UUID

from .amounts import amount_terms
from .arithmetic import party
from .contract import ContextSource, Passage, Reading, ReadingFocus, ReadRequest
from .focus import (
    _BACK_TO_SOURCE,
    _COMPARE,
    _QUOTED,
    _SUMMARY,
    _UNSUPPORTED,
    NEED_PAIR,
    NO_TOPIC,
    UNKNOWN_RETURN,
    VOCABULARY,
    _wanted,
    refinements,
)
from .sources import Document
from .subjects import named_lookup

_CJK = re.compile(r"[\u3400-\u9fff]+")
_DAY = re.compile(r"(?:星期|周|礼拜)[一二三四五六日天]")
_CONTEXT = re.compile(
    r"回到|之前|之后|上次|这次|本次|下次|上一[份版次轮]|这[份个两]|那[份个两]|两份|本轮|跟上|这[一二]次|刚才|开会|会议|纪要|报告|文档|文件|资料|材料|这篇|论文|这项研究|这份|研究|"
    r"有什么|有哪些|哪[个里项些天]|什么|如何|怎么|有没有|还是|是否|怎么样|说了|了吗|觉得|主要|这次|看一?看|帮我|我想|我问|现在|一起|重点|比较|对比|变化|区别|不同|"
    r"总结|概括|提到|最近|一次|每次|还有|已经|决定|定下|确定|未定|没(?:有)?通过|没有批准|未获批(?:准)?|未批准|否决|讨论|我们|可以|事[情项]|多少|几个|这里|一个|能否|仍然|安排"
)
_STUDY_METHOD = re.compile(r"怎么(?:做|测|研究|设计|验证)|方法|设计|样本|实验过程|如何(?:做|研究|验证|评估)")
_STUDY_OUTCOME = re.compile(r"结果|效果|发现|结论|局限|限制|证据")
_STUDY_SECTIONS = (
    re.compile(r"方法|研究设计|实验设计|样本|试验设计|研究过程|研究对象|数据来源|调查设计"),
    re.compile(r"结果|发现|效果|主要结论|主要数据"),
    re.compile(r"局限|不足|限制|注意事项|偏差|局限性"),
)
_CAUTION = re.compile(
    r"无法(?:据此|判断|确定|推断)|不能(?:据此|推断|证明)|不代表|非随机|没有随机|未随机|因果"
)
_NUMBER = r"(?<![\d.])(?:\d+(?:[.,]\d+)?|[零一二三四五六七八九十百千万两]+)\s*"
_ASK: tuple[tuple[Passage, str, str], ...] = (
    (
        "people",
        r"几(?:个)?人|多少(?:个)?人|人数上限|人数限制|最多(?:带|来|几)几?位",
        _NUMBER + r"(?:名|位|人)(?![次民])",
    ),
    (
        "clock",
        r"几点|几时|时段|作息|(?:门|放|业|起止|班|课|接待)时间",
        r"(?:[01]?\d|2[0-3])[:：][0-5]\d|" + _NUMBER + r"(?:点(?:半|钟)?|时)(?!间)|全天|通宵",
    ),
    (
        "duration",
        r"多久|几(?:个)?(?:工作日|天|周|月|小时|分钟|年)|多少(?:天|年|小时)|期限|时长",
        _NUMBER + r"(?:个)?(?:工作日|天|周|日内|月|小时|分钟|年|秒)",
    ),
    (
        "money",
        r"多少[元钱]|多少钱|金额|价[格钱]|费用|经费|补贴|额度|报销上限",
        _NUMBER + r"(?:万|亿)?(?:元|块钱|美元)|[¥￥]\s*\d",
    ),
    ("ratio", r"百分之几|占比|比[率例]|几个百分点", _NUMBER + r"(?:[%％]|个百分点)|百分之"),
)
_ANSWERS = {k: re.compile(expr) for k, _, expr in _ASK}
_NAMES = {"people": "人数", "clock": "时刻", "duration": "时长", "money": "金额", "ratio": "比例"}
_SOFT = {
    "人数",
    "时间",
    "时段",
    "问题",
    "活动",
    "工作",
    "办法",
    "上限",
    "时长",
    "小时",
    "分钟",
    "费用",
    "金额",
    "计划",
    "如何",
    "后来",
    "办法",
    "目前",
    "是否",
    "过程",
    "规定",
    "条件",
    "进展",
    "待定",
    "政策",
    "要求",
    "方案",
    "结果",
    "内容",
    "原因",
    "变化",
    "限额",
}


_DENIED = re.compile(r"未(?:获)?(?:批准|通过)|未获批|没有(?:获得)?(?:批准|通过)|不予批准|被否决|予以否决")
_HYPOTHETICAL = re.compile(r"如(?:果)?|假[如设]|若|一旦|尚未|暂未|仍未|并非|并不|未必|是否|可能|待批|[?？]")


def unapproved(text: str) -> bool:
    # A conditional, pending review or a question does not report a rejection.
    return any(_DENIED.search(s) and not _HYPOTHETICAL.search(s) for s in re.split(r"[。；\n]", text))


def measurement(target: Passage, text: str) -> bool:
    match = _ANSWERS.get(target)
    if target == "duration":
        text = re.sub(r"\d{1,2}\s*月\s*\d{1,2}\s*[日号]", " ", text)
    return not match or bool(match.search(text))


def section_role(heading: str) -> int | None:
    return next((i for i, p in enumerate(_STUDY_SECTIONS) if p.search(heading)), None)


def caution(text: str) -> bool:
    return bool(_CAUTION.search(text))


def _ordinary(doc: Document) -> bool:
    if doc.source.kind in {"VENDOR_CONTRIBUTION", "RESEARCH_PROPOSAL", "MEETING_RECORD"}:
        return False
    for unit in doc.units:
        if unit.eligible and not unit.table and not unit.level and re.search("[一-龥]{4}", unit.text):
            return True
    return False


def _fragments(runs: list[str], pairs: set[str]) -> list[str]:
    phrases: list[str] = []
    for run in runs:
        start = None
        for j in range(len(run)):
            if run[j : j + 2] in pairs:
                if start is None:
                    start = j
            elif start is not None:
                word = run[start : j + 1]
                if word not in _SOFT:
                    phrases.append(word)
                start = None
    return phrases


def _common_subject(runs: list[str], matches: list[set[str]], docs: tuple[Document, ...], title: str) -> str:
    """A partial heading hit is weaker than a user's distinctive phrase
    printed in each body. Shared bigrams only nominate it; the whole phrase
    must occur together. No tie-breaking by document order.
    """
    if not docs or (len(docs) == 1 and not title) or (title and any(title in run for run in runs)):
        return ""
    shared = set.intersection(*matches)
    # A possessive before a generic attribute does not turn that attribute
    # into a stronger subject. Keep exact text for all remaining phrases.
    candidates = {s for s in _fragments(runs, shared) if len(s) >= 3 and s.removeprefix("的") not in title}
    if not candidates:
        return ""
    longest = max(map(len, candidates))
    best = [s for s in candidates if len(s) == longest]
    if len(best) != 1:
        return ""
    word = best[0]
    if len(docs) == 1:
        # With one file there is no independent repetition to break a tie.
        # Only displace a partial heading with a longer body phrase.
        inside = {title[i : i + 2] for i in range(len(title) - 1)}
        if len(word) <= max(map(len, _fragments(runs, inside)), default=0):
            return ""
    for doc in docs:
        if not any(
            u.eligible
            and not u.level
            and not u.table
            and not u.boundary
            and 8 <= len(u.text.strip()) <= 820
            and word in u.text
            and (not title or doc.heading(u) != title)
            for u in doc.units
        ):
            return ""
    return word


def _matching(query: str, docs: tuple[Document, ...]) -> tuple[str, tuple[str, ...], bool]:
    """Compare Chinese bigrams in headings before accepting weaker body hits.

    Distinctive whole runs win over generic overlaps such as 'time'. A pair
    that occurs only in metadata or a table can never authorize a result.
    """
    runs = _CJK.findall(_CONTEXT.sub(" ", query))
    pairs = tuple(dict.fromkeys(r[i : i + 2] for r in runs for i in range(len(r) - 1)))
    if not pairs:
        return "", (), False
    words = set(pairs)
    # Intersection only. Avoid expanding O(document x question) comparisons.
    heading_hits: Counter[str] = Counter()
    matched: list[set[str]] = []
    for d in docs:
        local: set[str] = set()
        matched.append(local)
        titles: dict[str, int] = {}
        for u in d.units:
            if not u.eligible or u.table:
                continue
            t = u.text.strip()
            if u.level and len(t) <= 64:
                hit = {t[i : i + 2] for i in range(len(t) - 1)} & words
                if hit - _SOFT:
                    titles[t] = len(hit)
            elif not u.level and 8 <= len(t) <= 820:
                local.update(pair for j in range(len(t) - 1) if (pair := t[j : j + 2]) in words)
        for title, score in titles.items():
            heading_hits[title] += score
    # Prefer a unique subject. Ties fall through to the literal words.
    top = heading_hits.most_common(2)
    title = top[0][0] if top and (len(top) == 1 or top[0][1] > top[1][1]) else ""
    if subject := _common_subject(runs, matched, docs, title):
        return subject, (subject,), False
    if title:
        return title, (title,), True
    phrases = _fragments(runs, set.union(*matched)) if matched else []
    if not phrases:
        return "", (), False
    word = max(phrases, key=len)
    return word, (word,), False


def _addresses_new_section(doc: Document, question: str, focus: ReadingFocus, active: Reading) -> bool:
    """Require the new heading itself, not a shared word or a related body."""
    if refinements(question) or not focus.refinements or focus.origin != "continued":
        return False
    title, _, heading = _matching(question, (doc,))
    if not heading or title in focus.terms or title not in question:
        return False
    headings = [
        u.pos for u in doc.units if u.level > 0 and u.eligible and not u.table and u.text.strip() == title
    ]
    if len(headings) != 1:
        return False
    # A short topic need not equal its full heading. Protect the same
    # chapter by the positions already in the addressed answer as well.
    if any(
        r.ordinal == headings[0] or doc.units[r.ordinal].section == headings[0]
        for r in active.references
        if r.version_id == doc.source.version_id
    ):
        return False
    # Only an address, possibly with a conversational prefix and suffix.
    # Comparisons, negations, hypothetical tests and extra nouns cannot pivot.
    return bool(
        re.fullmatch(
            r"\s*(?:那么?|还有|(?:what|how)\s+about\s+)?\s*"
            + re.escape(title)
            + r"\s*(?:呢|怎么样)?[？?。！!]*\s*",
            question,
            re.I,
        )
    )


def bind_question(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    focus: ReadingFocus,
    issue: str,
    *,
    active: Reading | None = None,
    prefer_address: bool = False,
) -> tuple[ReadingFocus, str]:
    """Bind after the authority check and before finding candidate spans."""
    q = request.question
    if _UNSUPPORTED.search(q) or _QUOTED.search(q) or not all(_ordinary(d) for d in docs):
        return focus, issue
    if focus.origin == "cleared":
        return focus.model_copy(update={"target": "passage"}), issue
    within = (
        issue == NEED_PAIR
        and "分别" in q
        and not _COMPARE.search(q.replace("分别", ""))
        and not re.search("上次|前一份|另一份|两份|几份|两篇|两次会议", q)
    )
    if issue and issue not in (NO_TOPIC, UNKNOWN_RETURN) and not within:
        return focus, issue
    clean = _wanted(_BACK_TO_SOURCE.sub(" ", q))
    if (
        _STUDY_METHOD.search(clean)
        and _STUDY_OUTCOME.search(clean)
        and any(u.eligible and u.level and section_role(u.text) is not None for d in docs for u in d.units)
    ):
        return ReadingFocus(
            topic="", terms=(), origin="none", turn_id=None, purpose="overview", target="study"
        ), ""
    target: Passage = next((kind for kind, ask, _ in _ASK if re.search(ask, clean)), "passage")
    amounts = (
        amount_terms(clean)
        if target in {"money", "passage"} and not focus.category and not focus.refinements
        else ()
    )
    if amounts:
        # A currency is a unit, not the requested charge. Keep the subject
        # separate so a match on the object alone cannot license an amount.
        rest = clean
        for amount in amounts:
            rest = rest.replace(amount, " ")
        topic, terms, is_heading = _matching(rest, docs)
        src: ContextSource = "matched" if is_heading else "explicit"
        parent_id = turn
        if not topic:
            if (
                focus.origin in {"continued", "returned"}
                and focus.terms
                and active
                and active.focus.topic not in active.focus.amount_terms
            ):
                topic, terms = focus.topic, focus.terms
                src = focus.origin
                parent_id = focus.turn_id or turn
            else:
                topic, terms = "、".join(amounts), amounts
        return ReadingFocus(
            topic=topic,
            terms=terms,
            origin=src,
            turn_id=parent_id,
            purpose="find",
            target="money",
            amount_terms=amounts,
        ), ""
    if (
        prefer_address
        and active
        and len(docs) == 1
        and not issue
        and target == "passage"
        and not focus.category
        and focus.purpose == "find"
        and focus.refinements == active.focus.refinements
        and request.thread_id == active.thread_id
        and request.context_id == active.id
        and request.version_ids == active.effective_ids == (docs[0].source.version_id,)
        and request.header_checks == active.request.header_checks
        and _addresses_new_section(docs[0], q, focus, active)
    ):
        # Let the existing normal heading binder resolve the same question.
        # No previous value or reference is written back or removed.
        focus = focus.model_copy(update={"refinements": ()})
    if len(docs) == 1 and not focus.category and not focus.refinements and not _DAY.search(clean):
        requested = named_lookup(docs[0], clean, turn, target, active)
        if requested:
            return requested, ""
        if within and _SUMMARY.search(q) and docs[0].source.sections >= 2:
            return ReadingFocus(
                topic="", terms=(), origin="none", turn_id=None, purpose="overview", target="passage"
            ), ""
    if within:
        return focus, issue
    group = party(q)
    if (
        group
        and target == "passage"
        and len(docs) == 1
        and active
        and active.focus.target == "people"
        and docs[0].source.version_id in active.effective_ids
        and not focus.category
    ):
        target = "people"
        if active.focus.terms and not focus.terms:
            focus = focus.model_copy(
                update={
                    "topic": active.focus.topic,
                    "terms": active.focus.terms,
                    "turn_id": active.focus.turn_id,
                    "origin": "continued",
                    "purpose": "find",
                }
            )
            issue = ""
    if target == "duration" and re.search("开门|关门|开馆|闭馆|营业|开始和结束|起止", clean):
        target = "clock"
    if (
        focus.refinements
        or focus.origin == "explicit"
        and (focus.topic in VOCABULARY or re.search("[A-Za-z0-9]", focus.topic))
    ):
        return focus.model_copy(update={"target": target}), issue
    day = _DAY.search(clean)
    topic, terms, heading = _matching(_DAY.sub(" ", clean), docs)
    origin = focus.origin
    parent = focus.turn_id
    filters: tuple[str, ...] = ()
    if topic:
        origin = "matched" if heading else "explicit"
        parent = turn
        if day:
            filters = (day[0],)
    elif day:
        # An elliptical follow-up narrows the current chapter. A new question
        # about the status of a day can also concern a different event.
        if (
            focus.terms
            and origin in {"continued", "returned"}
            and focus.purpose != "status"
            and not (
                active
                and active.focus.target != target
                and target in {"duration", "clock"}
                and active.focus.target not in {"clock", "duration"}
            )
        ):
            topic, terms = focus.topic, focus.terms
            filters = (day[0],)
        else:
            topic, terms = day[0], (day[0],)
            if origin != "returned":
                origin, parent = "explicit", turn
    elif focus.origin in {"continued", "returned"} and not (
        focus.category
        and re.search("哪些|所有|还有", clean)
        and not re.search("这[件项个]|其中|这个|本节|该项", clean)
        and focus.origin != "returned"
    ):
        topic, terms = focus.topic, focus.terms
    elif target in _NAMES:
        topic = _NAMES[target]
        # Different qualifying subjects must not silently compete for a
        # single answer when the question did not specify one.
        for doc in docs:
            locations = {
                u.section if u.section is not None else u.pos
                for u in doc.units
                if u.eligible
                and not u.table
                and not u.level
                and 8 <= len(u.text.strip()) <= 820
                and measurement(target, u.text)
            }
            if len(locations) > 1:
                return ReadingFocus(
                    topic="", terms=(), purpose="clarify", origin="none", turn_id=None
                ), f"在多处找到了{topic}。请补充具体事项或选择要查的章节。"
        origin, parent = "matched", turn
    elif focus.origin == "explicit":
        return focus.model_copy(update={"target": target}), issue
    elif issue:
        return focus, issue
    else:
        origin, parent = "none", None
    purpose = focus.purpose
    if purpose == "clarify":
        if not topic:
            return focus, issue
        purpose = "find"
    return ReadingFocus(
        topic=topic,
        terms=terms,
        origin=origin,
        turn_id=parent,
        purpose=purpose,
        category=focus.category,
        refinements=filters,
        target=target,
    ), ""
