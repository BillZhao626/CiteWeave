"""Small, reproducible operations over already cited, literal sentences.

The public unit labels refer to selected source order. No chronology is
inferred. Do not allow model output, catalogue text or other turns to supply
an operand. Keep revision 1 independent of future ranking changes.
"""

from __future__ import annotations

import re

from .contract import Calculation, Excerpt, Measure, Reading, ReadPoint

_WANTED = re.compile(
    r"差|相隔|增加|减少|提前|延[长后]|推迟|变化|改变|变了|长了|短了|多了|少了|多开|少开|相比|比较|比.{1,10}(?:早|晚|多|少|长|短)"
)
_UNCERTAIN = re.compile(
    r"提议|暂缓|可能|建议|预计|如获批|尚未|待定|拟[于在将开]|希望|计划|暂定|不再|取消|停止执行|另行|视情况|另计|除外|调整为|原来|此前|过去|节假日|暂停|临时|不超过约|不适用|尚在|不含|不得|讨论|另有|午休|休息|分段"
)
_RANGE_DAY = r"(?:星期|周|礼拜)[一二三四五六日天]"
_HH = r"(?:[01]?\d|2[0-3])"
_MM = r"[0-5]\d"
_CLOCK = rf"{_HH}(?:[:：]{_MM}|[点时](?:半|(?:[0-5]?\d)分)?)"
_RANGE = re.compile(
    rf"(?P<day>{_RANGE_DAY})(?P<link>开放时间为|营业时间为|服务时间为|工作时间为|从|自|为)?(?P<first>{_CLOCK})(?:至|到|[-–—~～])(?P<last>{_CLOCK})(?P<action>开放|开馆|营业|提供服务|上班|工作)?"
)
_COUNT = r"(?:[1-9]\d{0,4}|[一二三四五六七八九两]|十[一二三四五六七八九]?|[二三四五六七八九]十[一二三四五六七八九]?)"
_SEATS = re.compile(
    rf"(?P<subject>[\u4e00-\u9fff]{{2,26}}?)(?:最多|至多|上限为|不得超过|不超过)(?:可|能)?(?:容纳|接待|登记|预约|预订|报名|参加|使用|进入|借用)?(?P<n>{_COUNT})(?:个)?(?:名|位|人)(?![次民])"
)
_MEMBER = re.compile(r"(?:包含|包括|含|计入|算上)(?:预约|登记|报名|申请|预订)?(?:者|人)?本人")
_PERSON = (
    rf"(?P<n>{_COUNT})(?:个|位|名)?(?:朋友|同伴|家人|同学|同事|同事们|伙伴|队友|同行者|大人|孩子|客人|人)"
)
_ME = r"(?:我自己|本人|我)"
_PARTY = (
    re.compile(rf"{_ME}(?:和|同|与|带上?|加上?|以及|跟){_PERSON}"),
    re.compile(rf"{_PERSON}(?:另外)?(?:和|连同|与|算上|加上?|以及|跟){_ME}"),
)
_NUMBERS = "零一二三四五六七八九"


def _int(value: str) -> int:
    if value.isdigit():
        return int(value)
    if "十" not in value:
        return _NUMBERS.index(value.replace("两", "二"))
    a, b = value.split("十")
    return 10 * (_NUMBERS.index(a) if a else 1) + (_NUMBERS.index(b) if b else 0)


def party(question: str) -> int | None:
    """One explicitly additive, non-negated group. Never assume the +1."""
    clean = re.sub(r"[，,、\s]", "", question)
    if re.search(
        r"不含|不算|不带|排除|除我|没有|没算|不去|取消|除了|还是|如果|或者|[或减共近多余]|大约|约(?=[一两二三四五六七八九十\d])|以上|以下|分别|可能|[~～+\-]|不是",
        clean.replace("预约", ""),
    ):
        return None
    for pattern in _PARTY:
        if match := pattern.search(clean):
            rest = clean[: match.start()] + clean[match.end() :]
            # Count words in idioms are not extra members.
            rest = re.sub(r"一起|一次|一块儿?|一张|一单|一笔", "", rest)
            if re.search(
                r"[我另加和跟\d零一二三四五六七八九十两]|本人|其他|再带|还带|不来|不参加|同去的|不在|不计|不包括|不包含|家属|父母|孩子|另一|还有|外带|不能|各自|只去|分开|分两",
                rest,
            ):
                return None
            return _int(match["n"]) + 1
    return None


def _time(t: str) -> int:
    a, b = re.split("[:：点时]", t)
    return 60 * int(a) + (30 if b == "半" else int(b.rstrip("分") or 0))


def _duration(minutes: int) -> str:
    if minutes == 0:
        return "0 分钟"
    h, m = divmod(abs(minutes), 60)
    return " ".join(x for x in [f"{h} 小时" if h else "", f"{m} 分钟" if m else ""] if x)


def _delta(left: int, right: int, what: str) -> str:
    delta = right - left
    return f"{what}时间相同" if not delta else f"{what}{'早' if delta < 0 else '晚'} {_duration(delta)}"


def _schedule(rows: list[tuple[str, str]], days: tuple[str, ...]) -> Calculation | None:
    series: list[Measure] = []
    kinds = set()
    for label, content in rows:
        hits = list(_RANGE.finditer(content))
        if len(hits) != 1 or len(re.findall(_CLOCK, content)) != 2:
            return None
        m = hits[0]
        if _UNCERTAIN.search(content) or re.search(
            "暂停|中途|未定|作废|例外|不开放|中断|闭馆时间|不适用|假日|不得|不再|不含|另行|午间", content
        ):
            return None
        if days and days != (m["day"],):
            return None
        sentence = re.split("[。；！？]", content[: m.start()])[-1]
        if re.search(_RANGE_DAY + "|[夜早晚午]|至|或者|及|[、/]|[上下]半", sentence):
            return None
        if not m["action"] and not (m["link"] or "").endswith("时间为"):
            return None
        if re.search(r"^[^\u3002\uff1b]*(?:休|闭|除|不|另|仅|止|限|改|取消)", content[m.end() :]):
            return None
        start, end = _time(m["first"]), _time(m["last"])
        if end <= start:
            return None
        # Strip only an explicit effective date. Keep the named facility
        # and any audience qualifiers, even with identical headings.
        subject = re.sub(r"^(?:自|从)?(?:\d{4}年)?\d{1,2}月\d{1,2}日(?:起|开始)?[，,]?", "", sentence)
        suffix = re.split(r"[。；！？]", content[m.end() :])[0]
        kinds.add((m["day"], subject, m["link"], m["action"], suffix))
        series.append(Measure(label=label, start_minute=start, end_minute=end, value=end - start))
    if len(kinds) != 1:
        return None
    day = next(iter(kinds))[0]
    a, b = series
    assert (
        a.start_minute is not None
        and a.end_minute is not None
        and b.start_minute is not None
        and b.end_minute is not None
    )
    change = b.value - a.value
    result = (
        f"{day}的时长相同"
        if change == 0
        else f"{day}，B 比 A {'多' if change > 0 else '少'} {_duration(change)}"
    )
    return Calculation(
        kind="schedule",
        measures=tuple(series),
        result=result,
        detail=f"{_delta(a.start_minute, b.start_minute, '开始')}，{_delta(a.end_minute, b.end_minute, '结束')}。",
    )


def _capacity(rows: list[tuple[str, str]], question: str) -> Calculation | None:
    series = []
    kinds = set()
    for label, content in rows:
        hits = list(_SEATS.finditer(content))
        if len(hits) != 1 or re.search(
            r"(?:\d+|[一二三四五六七八九十两]+)(?:个)?人", content[hits[0].end() :]
        ):
            return None
        m = hits[0]
        if re.search(
            r"禁止|不包含|不包括|不含|不计入|不算|另计|例外|除外|不再|不适用|另有|可额外|放宽|不限|作废|无效|暂缓|待定|尚未|取消|曾经|原为|变更",
            content,
        ):
            return None
        if not re.fullmatch(r"(?:[，。：；、）)]|$).*", content[m.end() :]):
            return None
        series.append(Measure(label=label, value=_int(m["n"])))
        kinds.add(m[0][: m.start("n") - m.start()])
    if len(kinds) != 1:
        return None
    if len(rows) == 2:
        left, right = series
        change = right.value - left.value
        result = (
            "两份资料的人数上限相同"
            if change == 0
            else f"B 的人数上限比 A {'多' if change > 0 else '少'} {abs(change)} 人"
        )
        detail = "按两份资料各自列出的人数上限比较。同行人数还取决于是否计入本人。"
        return Calculation(kind="capacity", result=result, detail=detail, measures=tuple(series))
    count = party(question)
    if not count or not _MEMBER.search(re.split("[。；！？]", rows[0][1])[0]):
        return None
    if re.search(
        "其他人|每间|每桌|每排|每人|另加|同行者上限|除本人|无需|不用|不必",
        re.split("[。；！？]", rows[0][1])[0],
    ):
        return None
    limit = series[0].value
    answer = (
        f"超过上限 {count - limit} 人"
        if count > limit
        else "刚好达到上限"
        if count == limit
        else "未超出人数上限"
    )
    return Calculation(
        kind="party",
        result=f"共 {count} 人，{answer}",
        detail=f"本人 1 人 + 同行 {count - 1} 人 = {count} 人。这里只核对人数，无法确认实际余位。",
        measures=tuple(series),
    )


def calculate(b: Reading, excerpts: tuple[Excerpt, ...]) -> Calculation | None:
    target = b.focus.target
    if target not in {"clock", "duration", "people"} or b.focus.purpose not in {"find", "compare"}:
        return None
    q = b.request.question
    if len(b.documents) == 2:
        if not _WANTED.search(q) or party(q):
            return None
    elif len(b.documents) != 1 or target != "people" or not party(q):
        return None
    if len(b.claims) != len(b.documents):
        return None
    texts = {e.label: re.sub(r"\s+", "", e.text) for e in excerpts}
    subjects = set()
    rows = []
    for d, c in zip(b.documents, b.claims, strict=True):
        if len(c.quotes) != 1 or not d.points or d.points[0].category not in {"mention", "decision"}:
            return None
        if any(p.category in {"open", "unapproved", "proposal"} for p in d.points):
            return None
        label = c.quotes[0]
        if label != d.points[0].target or label not in texts:
            return None
        scope = tuple(texts[k] for k in d.points[0].labels if k != label)
        subjects.add(scope)
        candidate = texts[label]
        if _UNCERTAIN.search(re.split("[。；]", candidate)[0]) or any(_UNCERTAIN.search(s) for s in scope):
            return None
        matcher = _SEATS if target == "people" else _RANGE
        if any(matcher.search(texts[p.target]) for p in d.points[1:]):
            return None
        rows.append((label, candidate))
    if len(subjects) != 1 or not next(iter(subjects)):
        return None
    if target == "people":
        return _capacity(rows, q)
    return _schedule(rows, b.focus.refinements)


def chapter_calculation(
    name: str, left: tuple[ReadPoint, ...], right: tuple[ReadPoint, ...], texts: dict[str, str]
) -> Calculation | None:
    """At most one directly comparable rule in a fully visible chapter.

    Reuse the same unit/scope checks as explicit two-source questions. If
    surrounding paragraphs qualify the rule, show the full text alone.
    """
    if _UNCERTAIN.search(name) or any(
        p.category not in {"mention", "decision"} or p.continuation or p.qualifications
        for p in (*left, *right)
    ):
        return None
    sides = (left, right)
    cleaned = {p.target: re.sub(r"\s+", "", texts[p.target]) for p in (*left, *right)}
    options = []
    for match in (_RANGE, _SEATS):
        entries = []
        for side in sides:
            found = [p for p in side if match.search(cleaned[p.target])]
            if len(found) != 1:
                break
            only = found[0]
            value = cleaned[only.target]
            if _UNCERTAIN.search(re.split("[。；]", value)[0]):
                break
            if any(
                re.search(
                    "例外|另有|另计|另加|除外|节假日|不适用|暂缓|暂停|午间|分段|休息|不包括|仅限|不得|调整为|另行|改为|除非|但[是，、：:]|^注[：:]|取消|另作|延长|缩短",
                    cleaned[p.target],
                )
                for p in side
                if p != only
            ):
                break
            entries.append((only.target, value))
        if len(entries) == 2:
            value_pair = _capacity(entries, "") if match is _SEATS else _schedule(entries, ())
            if value_pair:
                options.append(value_pair)
    return options[0] if len(options) == 1 else None
