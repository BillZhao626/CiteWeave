"""Route a reading request; remember only an explicit, scoped topic.

Vocabulary is a display/search aid. Never use translation, a prior answer, a
catalogue status or an upload filename as a source of document assertions.
"""

from __future__ import annotations

import re
from functools import lru_cache
from uuid import UUID

from .contract import ContextSource, FilterCategory, Purpose, Reading, ReadingFocus, ReadRequest

UNKNOWN_RETURN = "所选版本没有可以恢复的主题，请指定要回看的内容。"
NEED_PAIR = "还需要一份对照材料。请在来源中勾选另一份，再比较同一主题。"
NO_TOPIC = "请点选一个阅读任务，或用引号标出要找的词，例如“研究方法”。"

# Bilingual navigation terms, isolated from status and passage selection.
# An unlisted subject can always be searched literally, in either language.
VOCABULARY = {
    "信道编码": ("channel coding", "信道编码"),
    "上行": ("上行", "uplink", "UL"),
    "下行": ("下行", "downlink", "DL"),
    "控制信息": ("control information", "控制信息"),
    "时延": ("latency", "时延", "延迟"),
    "吞吐量": ("throughput", "吞吐量"),
    "功耗": ("power consumption", "功耗"),
    "复杂度": ("complexity", "复杂度"),
    "隐私": ("privacy", "隐私"),
    "费用": ("费用", "开支", "expenses", "costs"),
    "预算": ("budget", "预算"),
    "报销": ("报销", "reimbursement"),
    "研究方法": ("methodology", "methods", "研究方法"),
    "局限性": ("limitations", "局限性"),
    "风险": ("risks", "risk", "风险"),
    "实验结果": ("experimental results", "实验结果"),
    "评估方法": ("evaluation methodology", "评估方法"),
}
_COMPARE = re.compile(
    r"比较|对比|差别|区别|变化|不同|相比|上次|上一[份轮次]|分别|异同|多了什么|哪些变|两家|几家|各家|\b(?:versus|vs|compar\w*|differ\w*|chang\w*|previous|both|each)\b",
    re.I,
)
PENDING = re.compile(
    r"待定|未决|待议|没定|还没|悬而未决|仍在讨论|未明确|待确认|尚未|仍需讨论|还在讨论|未解决|\b(?:unresolved|open issues?|pending|FFS)\b",
    re.I,
)
_STATUS = re.compile(
    r"明确|定下|定了|确定|待定|待议|讨论|结论|共识|通过|决定|进展|采纳|建议|提案|提了|决定|还没|落地|未决|达成|\b(?:agreed?|decid\w*|status|unresolved|open issues?|decision\w*|conclusions?|propos\w*|pending)\b",
    re.I,
)
_SUMMARY = re.compile(
    r"总结|小结|概括|概览|写了什么|(?:聊|说|讲|谈|讨论)(?:了|的)?(?:哪些|什么)|主要|要点|重点|梳理|摘要|全篇|全文|整份|讲了什么|核心|导读|大意|\b(?:summary|overview|summari[sz]\w*|main|highlights?|brief|tl;dr)\b",
    re.I,
)
_BACK = re.compile(
    r"撤回|取消.{0,10}(?:限定|筛选|范围|关注|焦点|限制)|清除.{0,8}(?:限定|筛选|主题)|回到(?:全篇|全文|整体|文档)|不限定|不再限定|全部议题|所有议题|不看细节|\b(?:reset|remove the filter|whole document|clear the topic)\b",
    re.I,
)
_REFER = re.compile(
    r"那|再|刚才|前面|接着|继续|它|上述|这些|这个|这项|这里|其中|相关|之前|同一|刚说|\b(?:this|these|its?|their|they|those|that|same|then|also|still|more)\b",
    re.I,
)
_UNSUPPORTED = re.compile(
    r"(?:保存|记住|撤回|更改|修改|删除|写入|录入|更正|设置为).{0,12}(?:我的|设置|参数|开关|偏好|文件名)|(?:发给|通知|联系|邮件给)|\b(?:remember|save|change|delete|withdraw)\s+(?:my|our|the file)|\bsend\s+to\b",
    re.I,
)
_QUOTED = re.compile(r'["“「’‘\x60《]([^"”」’\x60》\n]{1,96})["”」’\x60》]')
_LITERAL = re.compile(
    r"(?<![\w./-])(?:--?[A-Za-z][\w-]{0,60}|[A-Za-z][A-Za-z0-9.+-]{1,55}|\d+[A-Za-z]+)(?![A-Za-z0-9])",
    re.ASCII,
)
_IGNORE = set(
    "the a an is or of before as one our we did for by in to me this it compare comparison could can how explain what about will should more told tell give what does are have do why who focus on ask give and key main takeaways at earlier prior last now next report documents reports document file only two these both meeting meetings summarize summarise summary overview read please from find flag option discuss regarding paper brief project again example another together material materials points decided agreed agreements common status changed any each same version help information also changes was proposals with that previous were then their new sources discussion first second conclusions notes them has button list differences where which when vs versus still using study across all differences us you mention issue decision decisions agreed unresolved than other proposal options those pending open decisions companies few key topics key about here quick results".split()
)


@lru_cache(maxsize=512)
def pattern(terms: tuple[str, ...]) -> re.Pattern:
    if not terms:
        return re.compile(r"(?!)")
    parts = []
    for t in terms:
        quantity = _QUANTITY.fullmatch(t)
        esc = (
            (re.escape(quantity[1]) + r"\s*" + re.escape(quantity[2]))
            if quantity
            else r"\s+".join(re.escape(p) for p in t.split())
        )
        if not esc:
            continue
        head = (
            r"(?<![A-Za-z0-9_.-])"
            if quantity
            else r"(?<![A-Za-z0-9_-])"
            if t[0].isascii() and (t[0].isalnum() or t[0] == "-")
            else ""
        )
        end = r"(?![A-Za-z0-9_-])" if t[-1].isascii() and t[-1].isalnum() else ""
        if not quantity and t[-1].isdigit():
            end += r"(?!\.\d)"
        parts.append(head + esc + end)
    return re.compile("|".join(parts) if parts else r"(?!)", re.I)


def _terms(topic: str) -> tuple[str, ...]:
    return next((v for v in VOCABULARY.values() if topic.casefold() in {t.casefold() for t in v}), (topic,))


_DIRECTIONS = ("上行", "下行")
_BACK_TO_SOURCE = re.compile(
    r"(?:回到|回看|回头看|返回|再看|切回|回去看|再说说)\s*(?:我)?(?:前面|之前|刚才|上次|最初|上面)?的?(?:那|这)?(?:[一二两三四1-4]+[份个篇张]?|几份|[份个篇张])?(?:会议报告|会议纪要|纪要|文献|文档|材料|资料|文件|报告|论文|制度|附件|工作表|表格|表)(?=[\s，,、。；：:？?里的中]|$)|\b(?:return|go back|back) to (?:the |those |our )?(?:previous |earlier |original )?(?:documents?|files?|papers?|reports?|minutes|tables?|(?:work)?sheets?)\b",
    re.I,
)
_REFINE = re.compile(
    r"那|还有|刚才|上面|我问|我说|具体|再问|其中|只关注|说错|更正|改成|改看|不对|到底|是不是|也要|也得|也必|(?:哪些|什么)情况|[呢吗]|\b(?:what about|how about|instead|exactly|specifically|also|must|optional|what if)\b",
    re.I,
)
_AMBIGUOUS = re.compile(
    r"(?:那|这)(?:一)?(?:件事|(?:条|项)(?=呢|确定|定了|是否|有|怎么|通过|[了嘛吗？，。\s]|$)|个问题|个提议|个方案|个决定|个结论)|刚才说的|那个呢|它(?:呢|的|有)|\b(?:that one|it|that item)\b",
    re.I,
)
_QUANTITY = re.compile(
    r"(?<![\dA-Z])(\d+(?:\.\d+)?)\s*([kmg]?hz|ms|dB|bits?|%|天|个工作日|万元|元|小时|周|个月)(?![A-Z])", re.I
)
_REPLACEMENT = re.compile(
    r"(?:是说|我问的是|应该是|改成|改看|改为|切换到|换成|换个话题[，,]?|instead focus on|switch to)", re.I
)


def returning(question: str) -> bool:
    return bool(_BACK_TO_SOURCE.search(question))


def _wanted(q: str) -> str:
    corrected = _REPLACEMENT.split(q)[-1]
    return re.sub(
        r"(?:(?<!是)不是(?:问|说|看|指)?|不用看|不要看|不看|而非|别看|\bnot\s+)[^，。；,;?？]*(?:[，。；,;?？]|$)",
        "",
        corrected,
        flags=re.I,
    )


def table_query(q: str) -> str | None:
    if _UNSUPPORTED.search(q):
        return None
    return _wanted(_BACK_TO_SOURCE.sub(" ", q))


_NUMBER_TAIL = re.compile(
    r"[ \t]+[vV]?\d{1,9}(?:\.\d{1,9}){0,5}(?![\w/+-]|\.\d)(?!\s*(?:[xX×]\s*\d|[年月日份项个条次页轮家位组台名种处天套人件章]))",
    re.ASCII,
)
_EDITION = re.compile(r"[A-Za-z][\w.+-]{1,55} [vV]?\d+(?:\.\d+)*", re.ASCII)


def _names(text: str) -> tuple[str, ...]:
    # Quantities have already been separated. Keep an edition number with
    # its actual name rather than searching every edition or any bare v2.
    out = []
    cursor = 0
    for m in _LITERAL.finditer(text):
        if m.start() < cursor:
            continue
        name = m.group().strip(".")
        tail = _NUMBER_TAIL.match(text, m.end())
        marked = bool(tail and tail[0].lstrip().lower().startswith("v"))
        if not name or (name.casefold() in _IGNORE and not (marked and name[0].isupper())):
            continue
        if (
            tail
            and name == m.group()
            and name[0].isalpha()
            and not name[-1].isdigit()
            and (any(c.isupper() for c in name) or "." in tail[0] or marked)
        ):
            name += " " + tail[0].strip()
            cursor = tail.end()
        out.append(name)
    return tuple(out)


def refinements(q: str) -> tuple[str, ...]:
    clean = _wanted(q)
    terms = [v for v in _DIRECTIONS if pattern(VOCABULARY[v]).search(clean)]
    quantities = [m[1] + m[2] for m in _QUANTITY.finditer(clean)]
    clean = _QUANTITY.sub(" ", clean)
    codes = [
        token
        for token in _names(clean)
        if re.match(r"^[A-Za-z]", token)
        and (token.isupper() or re.search(r"\d", token))
        and not any(pattern(VOCABULARY[v]).fullmatch(token) for v in terms)
    ]
    return tuple(dict.fromkeys(terms + codes + quantities))


def clause_matches(condition: str, content: str) -> bool:
    if m := _QUANTITY.fullmatch(condition):
        return bool(
            re.search(
                r"(?<![\d.])" + re.escape(m[1]) + r"\s*" + re.escape(m[2]) + r"(?![A-Za-z])", content, re.I
            )
        )
    return bool(pattern(_terms(condition)).search(content))


def _explicit(q: str) -> tuple[str, tuple[str, ...]] | None:
    # A correction names the new focus. Ignore discarded terms even if they
    # were mentioned later in a negated clause.
    desired = _wanted(q)
    if m := _QUOTED.search(desired):
        topic = m[1].strip()
        if topic:
            return topic, _terms(topic)
    literal = _QUANTITY.sub(" ", desired)
    tokens = _names(literal)
    codes = [x for x in tokens if x.isupper() or x.startswith("-") or re.search(r"\d", x)]
    if codes:
        unique = list(dict.fromkeys(codes))[:4]
        return "、".join(unique), tuple(unique)
    for key, terms in VOCABULARY.items():
        if pattern(terms).search(desired):
            return key, terms
    if amount := _QUANTITY.search(desired):
        value = amount[1] + amount[2]
        return value, (value,)
    if tokens:
        names = list(dict.fromkeys(tokens))[:4]
        if len(names) > 1 and " ".join(names) in desired:
            return " ".join(names), (" ".join(names),)
        return "、".join(names), tuple(names)
    if match := re.search(
        r"(?:重点(?:看+|关注|讲讲|是)?|只看|关于|聚焦|查找|改为|改看|找一下|围绕|关注|聊聊|换成|回到|搜索|看看)\s*([^，。？！,?.；;\s]{2,50})",
        q,
    ):
        text = re.sub(
            r"(的?(?:部分|相关内容|方面|这一项|这个议题|怎么说|的内容|的情况|的规定|的要求|的变化|有哪些变化|有什么变化|有什么不同|呢))+$",
            "",
            match[1],
        )
        if len(text) >= 2 and text not in (
            "所有议题",
            "整份材料",
            "全文",
            "全篇",
            "未决事项",
            "哪些",
            "会议",
            "这次会议",
            "报告",
            "这份材料",
        ):
            return text, _terms(text)
    return None


def release_filter(question: str) -> bool:
    """Distinguish dropping a topic from asking a negative question about it."""
    # A bare release or an explicit return to the whole document. Never drop a
    # topic inside a quotation, a counterfactual, or a new positive selection.
    if _QUOTED.search(question) or _UNSUPPORTED.search(question):
        return False
    cue = re.fullmatch(
        r"(?:请|先)?(?:别|不要|不用|不必)(?:再)?(?:只)?(?:限定|限制|局限于|聚焦|只看|只谈|只说)"
        r"[^？?。!！,，;；]{1,28}?(?:了|啦)?(?:[，,。；;]\s*(.+))?[。！!]*",
        question.strip(),
    )
    if not cue:
        return False
    if not cue[1]:
        return bool(re.search(r"(?:了|啦)[。！!]*$", question.strip())) and not re.search(
            r"改为|改看|换成|换到|而是|要看|还要|只需|但是|需要", question
        )
    if not (_SUMMARY.search(cue[1]) or _COMPARE.search(cue[1])):
        return False
    return not re.sub(
        r"(?:请|帮我|重新|再|一起|大致|分别|全面|看看|读一下|总结|概括|概览|介绍|梳理|一下|比较|对比|看|回到|这|那|几|两|份|每|两次|次|的|主要|内容|主题|重点|议题|会议|报告|纪要|文件|材料|资料|文档|全文|全篇|全部|整体|整份|所有|整场|讲了什么|说了什么|讨论了什么|有哪些|变化|吧|[!?？。！\s])",
        "",
        cue[1],
    )


def route(
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    return_to: Reading | None = None,
    *,
    linked: bool = False,
) -> tuple[ReadingFocus, str]:
    q = request.question.strip()
    many = len(request.version_ids) > 1
    compare = bool(_COMPARE.search(q))
    category: FilterCategory | None = None
    pending = PENDING.search(q)
    settled = re.search(
        r"已(?:经)?(?:定|达成|确认|明确)|有了结论|共识|已决定|\b(?:agreement|agreed|decided)\b", q, re.I
    )
    # An explicit question about decisions and an open question are two
    # requests. Do not let the pending-only filter erase the first one.
    if pending and not settled:
        settled = re.search(
            r"(?:^|[，。；？,;?]|主要|会议|会上|已经|还)(?:决定|确定|定|通过|敲定)了(?:什么|哪些|哪几|啥)", q
        )
    if (
        not pending
        and not settled
        and re.search(r"(?:哪些|哪项|什么).{0,14}(?:未获批|未批准|被否决|没(?:有)?通过|没有批准)", q)
    ):
        category = "unapproved"
    elif pending and not settled:
        category = "open"
    elif settled and not pending and not _COMPARE.search(q):
        category = "decision"
    elif re.search(r"只(?:想)?看.{0,5}(?:提案|提议|建议)|proposals? only", q, re.I):
        category = "proposal"
    summary = bool(_SUMMARY.search(q))
    # "What did the meeting discuss?" asks for the report. A user asking what
    # remains under discussion is asking about status.
    status = bool(category or _STATUS.search(q) and not (summary and not (pending or settled)))
    cleared = bool(_BACK.search(q)) or (linked and release_filter(q))
    returning_scope = returning(q) and not cleared
    query = _BACK_TO_SOURCE.sub(" ", q)
    active = return_to if returning_scope else prior
    filters = () if cleared else refinements(query)
    topic, terms = ("", ()) if cleared else (_explicit(query) or ("", ()))
    if filters and not topic:
        topic, terms = filters[0], _terms(filters[0])
    origin: ContextSource = "cleared" if cleared else "explicit" if topic else "none"
    parent = turn if topic else None
    can_carry = bool(active and active.focus.terms and set(request.version_ids) & set(active.effective_ids))
    global_read = bool(re.search(r"全文|整份|整个|所有议题|全篇|全局|总览|整篇", q))
    facets: tuple[str, ...] = ()
    # Keep the authored topic and the narrower evidence conditions separate.
    # A named change or an unrelated document must not silently inherit the chapter.
    directed = bool(filters and not _QUOTED.search(query) and (_REFINE.search(query) or len(filters) > 1))
    if directed and not cleared:
        facets = filters
    edition = any(_EDITION.fullmatch(v) for v in terms)
    if (
        not cleared
        and active is not None
        and can_carry
        and not edition
        and not global_read
        and (
            not topic
            or directed
            and topic in (*filters, "、".join(filters))
            or directed
            and _QUANTITY.search(query)
        )
        and (returning_scope or compare or status or _REFER.search(q) or directed)
        and not re.search(r"换个话题|切换到|另一个话题|换成|改看|改为", q)
        and not (topic and topic in VOCABULARY and topic not in _DIRECTIONS and topic != active.focus.topic)
    ):
        topic = active.focus.topic
        terms = active.focus.terms
        parent = active.id if returning_scope else active.focus.turn_id
        origin = "returned" if returning_scope else "continued"
        if not facets and not returning_scope and _REFER.search(q) and not _REPLACEMENT.search(q):
            facets = active.focus.refinements
    elif facets and not cleared:
        # With no active chapter, use a literal for discovery and require all
        # other facets in the same complete item.
        base = next((v for v in filters if v not in _DIRECTIONS and not _QUANTITY.fullmatch(v)), filters[0])
        if not topic or topic not in VOCABULARY or topic in _DIRECTIONS:
            topic, terms = base, _terms(base)
    issue = ""
    purpose: Purpose = (
        "compare"
        if many and compare
        else "status"
        if status
        else "overview"
        if summary or cleared
        else "find"
    )
    if _UNSUPPORTED.search(q):
        issue = "导读只改变阅读范围。个人设置和外部操作请回到会话处理。"
    elif returning_scope and not can_carry and not topic:
        issue = UNKNOWN_RETURN
    elif not terms and _AMBIGUOUS.search(q) and not cleared:
        issue = "目前没有明确的阅读主题。请说出要核查的事项，或从上方选择之前的导读。"
    elif compare and not many:
        issue = NEED_PAIR
    elif not terms and not (summary or compare or status or cleared):
        issue = NO_TOPIC
    if (
        linked
        and issue
        and prior
        and prior.focus.origin == "cleared"
        and can_carry is False
        and not terms
        and _REFER.search(q)
        and not _UNSUPPORTED.search(q)
        and set(request.version_ids) == set(prior.effective_ids)
    ):
        issue = "前一个主题限定已经取消。请说出要核对的事项，或打开之前的回答查看对应条件。"
    if issue:
        purpose = "clarify"
        facets = ()
        if _UNSUPPORTED.search(q):
            topic, terms, origin, parent = (
                (prior.focus.topic, prior.focus.terms, "continued", prior.focus.turn_id)
                if prior and active is prior and can_carry
                else ("", (), "none", None)
            )
    return ReadingFocus(
        topic=topic,
        terms=terms,
        origin=origin,
        turn_id=parent,
        purpose=purpose,
        category=category,
        refinements=facets,
    ), issue
