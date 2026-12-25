"""Keep an authored subject separate from the things to look up under it."""

from __future__ import annotations

import re
from collections import defaultdict
from uuid import UUID

from .contract import Passage, Reading, ReadingFocus
from .focus import _REFER
from .sources import Document

_DIVIDER = re.compile(r"\s*(?:[|｜/／：:—]|[-–]\s)\s*", re.I)
_SPLIT = re.compile(r"(?:以及|还有|分别是|和|与|及|、|[？?；;])")
_FILLER = re.compile(
    r"分别|具体|两者|都要|多久|多少|怎么|知道|一次|几次|什么时候|帮我|一下|这份|文件|换到|回到|改看|换成|介绍|梳理|说说|之前|刚才|对比|这里|分别是"
)
_IGNORE = {
    "一天",
    "每年",
    "每月",
    "每日",
    "保存",
    "保留",
    "时间",
    "按照",
    "要求",
    "原文",
    "报告",
    "编号",
    "需要",
    "可以",
    "不同",
    "多长",
    "还有",
    "情况",
}
_HAN = re.compile(r"[\u3400-\u9fff]+")


def subject(title: str) -> str:
    return _DIVIDER.split(title.strip(), maxsplit=1)[0].strip()


def _phrases(clean: str, words: set[str]) -> list[str]:
    """Contiguous runs of known overlapping bigrams. Never reconstruct text."""
    spans = []
    for run in _HAN.findall(clean):
        start = None
        for i in range(len(run)):
            if run[i : i + 2] in words:
                start = i if start is None else start
            elif start is not None:
                value = run[start : i + 1]
                if value not in _IGNORE:
                    spans.append(value)
                start = None
    return spans


def _pairs(s: str) -> set[str]:
    return {s[i : i + 2] for i in range(len(s) - 1)}


def named_lookup(
    doc: Document, question: str, turn: UUID, target: Passage, active: Reading | None
) -> ReadingFocus | None:
    """A distinctive heading lead repeated in its own body is a scope cue.

    Only an explicit mention or a referring follow-up can bind a scope. Do
    not inherit an unasked second attribute. Never consult historical prose.
    """
    rows: dict[int, list[str]] = defaultdict(list)
    titles = {}
    for u in doc.units:
        if not u.eligible or u.table:
            continue
        if u.level:
            titles[u.pos] = u.text.strip()
        elif u.section is not None and u.text:
            rows[u.section].append(u.text)
    owners = {
        pos: head
        for pos, t in titles.items()
        if 2 <= len(head := subject(t)) <= 64 and any(head in s for s in rows[pos])
    }
    if len(owners) < 2:
        return None
    explicit = False
    parent: UUID | None
    scored = []
    for pos, name in owners.items():
        if overlap := _phrases(question, _pairs(name)):
            hit = max(overlap, key=len)
            scored.append((len(hit), pos, hit))
    if scored:
        best = max(s[0] for s in scored)
        candidates = [(i, w) for n, i, w in scored if n == best]
        if len(candidates) != 1:
            return None
        index, hit = candidates[0]
        if any(name in question for i, name in owners.items() if i != index and name not in owners[index]):
            return None
        clean = question.replace(hit, " ")
        parent = turn
        explicit = True
    elif (
        active
        and active.effective_ids == (doc.source.version_id,)
        and _REFER.search(question)
        and active.focus.origin not in {"cleared", "none"}
        and active.focus.purpose != "clarify"
        and not re.search("换个话题|换成|改看|换到|另外一", question)
    ):
        prior = [p for p in owners if titles[p] == active.focus.topic]
        if len(prior) != 1:
            return None
        index = prior[0]
        clean = question
        parent = active.focus.turn_id
    else:
        return None
    title = titles[index]
    if len(title) > 96 or list(titles.values()).count(title) != 1:
        return None
    # Do not strip content nouns such as "report" when looking up two
    # attributes. Only source-backed words survive as search conditions.
    parts = [s.strip() for s in _SPLIT.split(_FILLER.sub(" ", clean)) if s.strip()]
    vocab = _pairs(clean)
    known = set()
    for item in rows[index]:
        known.update(_pairs(item) & vocab)
    hints = []
    for part in parts:
        spans = _phrases(part, known)
        if spans:
            hints.append(max(spans, key=len).lstrip("的"))
        elif len(parts) > 1:
            missing = max(_HAN.findall(part), key=len, default="").strip("那的呢吗各了也")
            if len(missing) > 1:
                hints.append(missing)
    hints = list(dict.fromkeys(hints))
    if not hints or len(hints) > 5:
        return None
    filters: tuple[str, ...] = ()
    if asked := re.search(r"([\u4e00-\u9fff])(?:几|多少)次", question):
        verb = asked[1]
        if verb not in "有了过为是共达计可要能需少约":
            filters = (verb,)
    return ReadingFocus(
        topic=title,
        terms=(title,),
        turn_id=parent,
        origin="matched" if explicit else "continued",
        purpose="find",
        target=target,
        aspects=tuple(hints),
        refinements=filters,
    )
