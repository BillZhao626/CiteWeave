"""Select literal parts of a paper by the kind of evidence a reader needs.

A heading locates an author's section. It is never by itself an outcome.
No paraphrase, translated paragraph or normalized unit is a citable object.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .guide_article import _ABSTRACT, _AIM, _RESULT
from .guide_units import Guide, Paragraph, Pick, Rows, excerpt, sentences

_SCHOLARLY = re.compile(
    r"\b(?:article|paper|study|investigat\w*|experiments?|research|review|survey)\b|本文|本研究|论文|实验",
    re.I,
)
_END = re.compile(r"^(?:\d+[. ]+)?(?:references|bibliography|acknowledgments|参考文献|致谢)\b", re.I)
_AUTHOR = re.compile(r"\b(?:we|our|this (?:paper|study)|the (?:proposed|designed))\b|本文|本研究|我们", re.I)
_CONTRIBUTION = re.compile(
    r"\b(?:propos\w*|present\w*|design\w*|introduc\w*|investigat\w*|develop\w*|implement\w*|examin\w*|evaluat\w*|measur\w*|review\w*|study|survey)\b|提出|开发|设计|研究|综述",
    re.I,
)
_FINDING = re.compile(
    r"\b(?:results?|experiments?|simulations?|analysis|data)\s+(?:also )?(?:show|confirm|suggest|reveal|indicate|demonstrate)\w*\b|结果(?:表明|显示)|实验发现",
    re.I,
)
_PROSPECT = re.compile(
    r"\b(?:possible (?:approach|solution|option)s?|future (?:research|work|directions?)|(?:being|currently) (?:investigated|studied|explored)|remain\w* (?:a |an )?(?:open|challenge))\b|尚待|未来(?:工作|研究)|可能的(?:方案|方向)|研究中",
    re.I,
)
_REVIEW = re.compile(r"\b(?:survey|overview|review)\b|综述|概述", re.I)
_EARLY = re.compile(
    r"(?:需要解决|研究|解决|应对|处理|针对|关注|探讨).{0,12}(?:什么|哪些|哪个)|研究目标|做了什么|怎么看|研究内容|\b(?:what|aim)\b.{0,40}\b(?:problem|study|propose|address)\w*",
    re.I,
)
_TRADE = re.compile(
    r"代价|局限|不足|不利|缺点|取舍|利弊|权衡|劣势|trade.?offs?|limitations?|downsides?|disadvantages?", re.I
)
_PRICE = re.compile(
    r"\b(?:at the (?:expense|cost) of|limited by|relies on|drawback|limitation|sensitive to|"
    r"(?:no|not|without|lack\w*)\b.{0,50}\b(?:advantage|better|superior|improve\w*|benefit|outperform\w*))\b"
    r"|依赖|局限|代价|受限|(?:不|没有|未体现).{0,9}(?:更好|优势|改进|优于)",
    re.I,
)
_COMPARATIVE = re.compile(
    r"\b(?:than|compar\w*|versus|relative to|against|whereas)\b|相比|相对|对比|优于|低于|高于", re.I
)
_LIMIT = re.compile(
    r"(?:推广|外推|通用|套用|适用|直接用|换到|照搬)|\b(?:generaliz\w*|elsewhere|transferable)\b", re.I
)
_EXTENT = re.compile(
    r"\b(?:applicable to|cannot be generalized|generaliz\w* to|applies (?:only )?to|limited to)\b|适用于|推广到|仅限于",
    re.I,
)
_METHOD = re.compile(
    r"(?:测量|测试|实验|试验|实测|研究).{0,13}(?:做|怎么|如何|环境|设置|安排|方案)|实验设计|how .{0,38}(?:experiment|measur\w*|test)\b",
    re.I,
)
_SETUP = re.compile(
    r"\b(?:experiment\w*|data collection|measurement\w*|Materials? and Methods?)\b|实验|测量|测试|采集", re.I
)
_OBSERVED = re.compile(
    r"\b(?:we|this (?:study|paper)) (?:used|set up|conducted|measured|collected|examined|tested|installed|investigated)\b|我们(?:使用|采用|采集|布置|设置|测试)",
    re.I,
)
_MECHANISM = re.compile(
    r"\b(?:by (?:using|adding|increasing|reducing|removing|eliminating)|employs?|we (?:use|add|remove)|thereby|thus|in order to)\b|从而|通过|采用|使用",
    re.I,
)
_UNCERTAIN = re.compile(
    r"\b(?:not|no|never|cannot|except|may|might|could|would|if|perhaps|approximately|up to|as much as|at most|at least|estimate\w*|expect\w*)\b|未|不|可能|至多|至少|约|预期",
    re.I,
)
_CHANGE = re.compile(
    r"\b(?P<verb>reduce[s]?|decrease[s]?|cut[s]?|increase[s]?|improve[s]?)\s+"
    r"(?P<object>[a-z][a-z -]{0,48}?)\s+by\s+(?P<amount>\d+(?:\.\d+)?\s*%)",
    re.I,
)
_METRICS = (
    ("时延", r"延迟|时延|耗时|latenc(?:y|ies)|duration|run ?time|execution time"),
    ("吞吐量", r"吞吐|throughput"),
    ("用电", r"功耗|能耗|energy consumption|power consumption"),
    ("内存", r"内存|memory (?:use|consumption|usage)"),
    ("成本", r"成本|costs?"),
    ("复杂度", r"复杂度|complexity"),
    ("准确率", r"准确率|accuracy"),
)
_METRIC = {k: re.compile(p, re.I) for k, p in _METRICS}
_UNIT = re.compile(r"(?<![a-zA-Z0-9_.])(\d+(?:\.\d+)?)\s*([A-Za-zμ%°]+)\b", re.ASCII)


def quantity_terms(text: str) -> tuple[str, ...]:
    """Keep independent magnitudes even when their units are identical."""
    return tuple(dict.fromkeys(f"{v} {u}" for v, u in _UNIT.findall(text)))


def contains(text: str, term: str) -> bool:
    # Technical names in compounds and hyphenated prefixes are still complete words.
    return bool(re.search(r"(?<![a-zA-Z0-9_])" + re.escape(term) + r"(?![a-zA-Z0-9_])", text, re.I))


@dataclass(frozen=True, slots=True)
class Line:
    row: Paragraph
    a: int
    b: int
    text: str

    def pick(self, role: str, *, next_to: Line | None = None) -> Pick:
        end = self.b
        if next_to and next_to.row == self.row and next_to.a > self.a:
            end = next_to.b
        return excerpt(role, self.row, self.a, end, "finding")


def fragments(rows: Rows):
    for row in rows:
        if not row.heading:
            for a, b, text in sentences(row.text):
                yield Line(row, a, b, text)


def _front(rows: Rows) -> Rows:
    """Only an actual lead or abstract, never a similarly named later paragraph."""
    first = next((r.start for r in rows if r.heading), -1)
    sections = {r.start for r in rows if r.heading and _ABSTRACT.search(r.clean)}
    return tuple(r for r in rows if not r.heading and (r.start < first or r.section in sections))


def _metric(text: str) -> str | None:
    found = [k for k, p in _METRIC.items() if p.search(text)]
    return found[0] if len(found) == 1 else None


def _delta(lines: tuple[Line, ...], metric: str) -> Guide | None:
    # 'By' expresses relative change. A range, a final value ('to'), a time
    # saved in a different metric or another paper's claim cannot substitute.
    options = []
    for line in lines:
        text = line.text
        if not (_AUTHOR.search(text) and _COMPARATIVE.search(text)) or _UNCERTAIN.search(text):
            continue
        changes = list(_CHANGE.finditer(text))
        if len(changes) != 1 or text.count("%") != 1 or _metric(changes[0]["object"]) != metric:
            continue
        change = changes[0]
        # An author may be the comparator rather than the subject. Require
        # an attributed, unqualified predicate, not mere word co-occurrence.
        subject = text[: change.start()].rsplit(",", 1)[-1].strip()
        if (
            not re.fullmatch(
                r"(?:we|our [\w-]+(?: [\w-]+){0,2}|the (?:proposed|designed) [\w-]+)", subject, re.I
            )
            or not re.fullmatch(r"[.!]?", text[change.end() :].strip())
            or not re.search(r"\b(?:" + _METRIC[metric].pattern + r")$", change["object"], re.I)
        ):
            continue
        options.append((line, change))
    if len(options) != 1:
        return None
    line, change = options[0]
    direction = "降低" if change["verb"].lower().startswith(("reduc", "decreas", "cut")) else "提高"
    return Guide(
        f"按作者给出的比较，{metric}{direction} {change['amount']}",
        "保留原文中的对照口径。这个相对变化只针对该指标，不能当成整个系统的提速。",
        ((line.pick("比较对象、指标和相对变化"),),),
        "compare",
        continued=True,
    )


def _limitations(front: tuple[Line, ...], lines: tuple[Line, ...]) -> Guide | None:
    benefit = next(
        (
            s
            for s in front
            if _COMPARATIVE.search(s.text) and (_FINDING.search(s.text) or _AUTHOR.search(s.text))
        ),
        None,
    )
    bound = next(
        (
            s
            for s in lines
            if _PRICE.search(s.text) and _AUTHOR.search(s.text) and _COMPARATIVE.search(s.text)
        ),
        None,
    )
    if not bound:
        bound = next((s for s in lines if _PRICE.search(s.text) and _AUTHOR.search(s.text)), None)
    if not benefit or not bound or benefit.row == bound.row:
        return None
    return Guide(
        "对照结果和方法的局限",
        "这两处分别说明对照结果与限制。各自的比较对象和条件可能不同，不能把一项优势推广到所有情况。",
        ((benefit.pick("作者报告的对照结果"), bound.pick("同时需要考虑的条件")),),
        "compare",
        continued=True,
    )


def _setup(
    rows: Rows, front: tuple[Line, ...], lines: tuple[Line, ...], names: tuple[str, ...]
) -> Guide | None:
    sections = {r.start for r in rows if r.heading and _SETUP.search(r.clean)}
    setup = next(
        (
            s
            for s in lines
            if s.row.section in sections and _OBSERVED.search(s.text) and len(quantity_terms(s.text)) >= 2
        ),
        None,
    )
    if not setup:
        return None
    context = next((s for s in (*front, *lines) if _OBSERVED.search(s.text) and s.row != setup.row), None)
    if not context:
        return None
    return Guide(
        "测试场景和配置",
        "先核对环境，再看每组实际使用的设备和参数。不同配置不能直接当成同一实验条件。",
        ((context.pick("研究者在什么环境下测试"), setup.pick("测量配置与差别")),),
        "find",
        terms=names,
    )


def _scope(lines: tuple[Line, ...]) -> Guide | None:
    for i, line in enumerate(lines):
        if _EXTENT.search(line.text) and _AUTHOR.search(line.text):
            return Guide(
                "结果适用于什么场景",
                "请按作者写明的范围判断。仅凭这项研究，无法保证换一个环境也能得到相同结果。",
                (
                    (
                        line.pick(
                            "原文给出的范围和影响因素", next_to=lines[i + 1] if i + 1 < len(lines) else None
                        ),
                    ),
                ),
                "find",
                continued=True,
            )
    return None


def _survey(
    rows: Rows, front: tuple[Line, ...], lines: tuple[Line, ...], names: tuple[str, ...], *, future: bool
) -> Guide | None:
    related = tuple(
        s for s in lines if _PROSPECT.search(s.text) and (not names or contains(s.text, names[-1]))
    )
    if not related:
        return None
    candidate = related[0].pick("仍在研究的方向或可能方案")
    if future:
        return Guide(
            "作者仍在探索的方向",
            "按原文的可能性表述阅读。这里的候选方向不能当作已经实现的能力。",
            ((candidate,),),
            "find",
            continued=True,
        )
    if len(names) != 2 or not _REVIEW.search(" ".join(r.clean for r in rows[:2])):
        return None
    topic = next((s for s in front if _REVIEW.search(s.text) and _AIM.search(s.text)), None)
    titles = {
        r.start for r in rows if r.heading and contains(r.clean, names[0]) and not contains(r.clean, names[1])
    }
    methods = (
        s
        for s in lines
        if s.row.section in titles
        and contains(s.text, names[0])
        and not contains(s.text, names[1])
        and _AUTHOR.search(s.text)
        and _CONTRIBUTION.search(s.text)
    )
    # Prefer an explicit input or dependency over a chapter roadmap.
    first = max(
        methods,
        key=lambda s: bool(
            re.search(r"\b(?:inputs?|based on|uses?|requir\w*|using)\b|输入|基于|依靠", s.text, re.I)
        ),
        default=None,
    )
    if not topic or not first:
        return None
    # The comparative term may be absent in an introductory sentence.
    # Keep the example or anchor in the same subordinate section.
    pos = rows.index(first.row)
    examples = ()
    if pos + 1 < len(rows):
        adjacent = rows[pos + 1]
        if (
            not adjacent.heading
            and adjacent.section == first.row.section
            and adjacent.follows(first.row)
            and contains(adjacent.clean, names[0])
        ):
            examples = (excerpt("方法所依据的具体例子", adjacent),)
    return Guide(
        "综述中的现有方法与可能方向",
        "这份资料是研究综述。原文分别说明了方案和后续设想，尚不能据此断言性能提升已落地。",
        ((topic.pick("综述范围"), first.pick(f"文中介绍的 {names[0]} 方法"), *examples, candidate),),
        "compare",
        ("哪些还只是研究方向？",),
        names,
    )


def _overview(front: tuple[Line, ...], names: tuple[str, ...]) -> Guide | None:
    first = next((s for s in front if _AIM.search(s.text) and _CONTRIBUTION.search(s.text)), None)
    if not first:
        return None
    after = front[front.index(first) + 1 :]
    outcome = next((s for s in after if _FINDING.search(s.text)), None)
    if not outcome:
        return None
    attached = after[0] if after and after[0] != outcome and _MECHANISM.search(after[0].text) else None
    points = (first.pick("作者要解决的问题与所提方法", next_to=attached), outcome.pick("作者报告的结果"))
    if not all(any(contains(row.text, t) for p in points for row in p.rows) for t in names):
        return None
    return Guide(
        "论文做了什么，结果如何",
        "这是论文作者的报告，数字和结论需要连同实验条件阅读。点引用可核对完整段落。",
        (points,),
        terms=names,
    )


def study(
    rows: Rows,
    question: str,
    names: tuple[str, ...],
    *,
    overview: bool,
    previous: str | None,
    previous_names: tuple[str, ...],
) -> Guide | None:
    """A new request may reuse a study, but never the previous answer's predicate."""
    stop = next((i for i, r in enumerate(rows) if r.heading and _END.match(r.clean)), len(rows))
    rows = rows[:stop]
    front_rows = _front(rows)
    scope = " ".join(r.clean for r in front_rows)
    if not scope or not _SCHOLARLY.search(scope) or not _AIM.search(scope):
        return None
    if not any(r.heading and _RESULT.search(r.clean) for r in rows):
        return None
    if not all(contains(scope, name) for name in names):
        return None
    front = tuple(fragments(front_rows))
    if not front:
        return None
    lines = tuple(fragments(rows))
    if _METHOD.search(question):
        return _setup(rows, front, lines, names)
    if previous:
        if _LIMIT.search(question):
            return _scope(lines)
        if _TRADE.search(question):
            return _limitations(front, lines)
        if re.search(
            r"方向|尚在研究|研究中|还在研究|仍在探索|ongoing|future|open questions?", question, re.I
        ):
            return _survey(rows, front, lines, names or previous_names, future=True)
        metric = _metric(question)
        if re.search(r"多少|几倍|how much|how many|percent", question, re.I):
            if (
                not metric
                and re.search(r"快|慢|faster|slower", question, re.I)
                and _metric(previous) == "时延"
            ):
                metric = "时延"
            return _delta(lines, metric) if metric else None
        if metric and re.search(r"怎么|如何|为何|为什么|\bhow\b|\bwhy\b", question, re.I):
            cause = next(
                (
                    s
                    for s in front
                    if _METRIC[metric].search(s.text) and _MECHANISM.search(s.text) and _AUTHOR.search(s.text)
                ),
                None,
            )
            if cause:
                return Guide(
                    f"作者如何改变{metric}",
                    "以下是作者在文中给出的实现方式。实际变化幅度要另看对照条件。",
                    ((cause.pick("具体做法与作用"),),),
                    "find",
                    continued=True,
                )
    if (
        not (overview or _EARLY.search(question))
        or _TRADE.search(question)
        or re.search(
            r"例外|豁免|差异|区别|优于|对比|比较|相较|\b(?:exception|rather than|compare|versus|differ)\b",
            question,
            re.I,
        )
    ):
        return None
    return _survey(rows, front, lines, names, future=False) or _overview(front, names)
