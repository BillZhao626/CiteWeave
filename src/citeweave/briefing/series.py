"""Separate what a record said then from what the later record actually says.

A title comparison proves order within the supplied pair only. It cannot
retire a fact, turn a proposal into a decision, or establish effective dates.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import Literal

from .contract import PROSE_FORMATS, Category, Excerpt, ReadClaim, Reading, ReadingFocus, RecordOrder
from .extract import _OPEN, Item, Selection, candidates
from .sources import Document

_DIGITS = "一二三四五六七八九"
_NUMBER = r"[1-9]\d{0,3}|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九]"
_SERIAL = re.compile(rf"第\s*({_NUMBER})\s*(次|期|届|轮)")
_DATE = re.compile(r"(?<!\d)(\d{4})(?:年(\d{1,2})月(\d{1,2})日|-(\d{2})-(\d{2})(?!\d))")
_SERIES = re.compile(
    r"会议纪要|会议记录|会议|例会|纪要|简报|通报|周报|月报|公报|日志|\b(?:minutes|report|bulletin|meeting)\b",
    re.I,
)
_AMBIGUOUS = re.compile(
    r"拟稿|草稿|草案|征求意见|预告|模板|作废|示意|\b(?:draft|template|agenda)\b|[。！？?；;]", re.I
)
_RESULT = re.compile(
    r"(?:会议|双方|各方|全体|现场|一致|经表决)(?:同意|决定|确认|批准|通过)|已(?:经)?(?:获(?:得)?批准|通过验收|获批|批准|确认|决定|确定|完成|启用|正式)"
)
_CAVEAT = re.compile(
    r"尚未|暂未|不(?!需)|未曾|否认|是否|如果|若|假如|假设|拟(?:于|将|定|作)|待定|建议|提议|尚待|仍需|可能|预计|曾经|并非|并未|未经|传闻|谣言|撤销|取消|没有|尚无|一旦|假定|前提|以为|声称|据说|[？?]|[“”「」]"
)
_STATUS_QUERY = re.compile(r"(?:上次|以前|当时|之前|原来|各自|分别|每次|各次|各期)")


@dataclass(frozen=True)
class Stamp:
    series: str
    basis: Literal["ordinal", "date"]
    number: int


def _integer(word: str) -> int:
    if word.isdecimal():
        return int(word)
    if "十" not in word:
        return _DIGITS.index(word) + 1
    tens, units = word.split("十")
    return (1 if not tens else _DIGITS.index(tens) + 1) * 10 + (0 if not units else _DIGITS.index(units) + 1)


def stamp(title: str) -> Stamp | None:
    # Keep internal spacing and series identifiers: titles must be identical
    # except for one explicit, valid number or calendar date.
    t = title.strip()
    if not 3 <= len(t) <= 96 or "\n" in t or _AMBIGUOUS.search(t) or not _SERIES.search(t):
        return None
    numbers = list(_SERIAL.finditer(t))
    dates = list(_DATE.finditer(t))
    if len(numbers) + len(dates) != 1:
        return None
    if numbers:
        m = numbers[0]
        if m[2] == "届":  # a term of office need not identify a particular session
            return None
        series = t[: m.start(1)] + "□" + t[m.end(1) :]
        result = Stamp(series, "ordinal", _integer(m[1]))
    else:
        m = dates[0]
        try:
            day = date(int(m[1]), int(m[2] or m[4]), int(m[3] or m[5]))
        except ValueError:
            return None
        result = Stamp(t[: m.start()] + "□" + t[m.end() :], "date", day.toordinal())
    rest = _SERIES.sub("", t[: m.start()] + t[m.end() :])
    if len(re.findall(r"[a-zA-Z\u3400-\u9fff]", rest)) < 2:
        return None
    return result


def ordered(first: str, second: str) -> tuple[int, Literal["ordinal", "date"]] | None:
    a, b = stamp(first), stamp(second)
    if not a or not b or a.series != b.series or a.basis != b.basis or a.number == b.number:
        return None
    return (0 if a.number < b.number else 1, a.basis)


_RECORD_TYPE = re.compile(r"\s*(会议纪要|会议记录|会议|例会|纪要|简报|周报|月报|公报|通报)")


@dataclass(frozen=True)
class RecordHint:
    start: int
    end: int
    number: int
    unit: str
    name: str

    def fits(self, title: str) -> bool:
        order = stamp(title)
        number = _SERIAL.search(title)
        if (
            not order
            or order.basis != "ordinal"
            or order.number != self.number
            or not number
            or self.unit != number[2]
        ):
            return False
        return (
            not self.name
            or self.name in title
            or (self.name == "会议" and ("例会" in title or "纪要" in title))
        )


def record_hints(text: str, cue: re.Pattern[str]) -> tuple[RecordHint, ...]:
    """A number describing a visit, attempt or amount is not a file filter."""
    found = []
    for m in _SERIAL.finditer(text):
        kind = _RECORD_TYPE.match(text, m.end())
        prefix = cue.search(text[: m.start()])
        if not kind and not (prefix and re.match(r"呢|吧|[，,。？！?\s]|$", text[m.end() :])):
            continue
        start = prefix.start() if prefix else m.start()
        found.append(
            RecordHint(start, kind.end() if kind else m.end(), _integer(m[1]), m[2], kind[1] if kind else "")
        )
    return tuple(found)


def record_target(hint: RecordHint, titles: tuple[str, ...]) -> int | None:
    # One common series and a one-to-one mapping, even if a duplicate
    # happens to be outside the particular number currently requested.
    marks = [stamp(t) for t in titles]
    if any(not m or m.basis != "ordinal" for m in marks):
        return None
    if len({m.series for m in marks if m}) != 1 or len({m.number for m in marks if m}) != len(titles):
        return None
    return next((i for i, t in enumerate(titles) if hint.fits(t)), None)


def _explicit(text: str) -> bool:
    return bool(_RESULT.search(text) and not _CAVEAT.search(text))


def _labels(d: Document, focus: ReadingFocus) -> tuple[Item, ...]:
    rows = []
    for p in candidates(d, focus)[0]:
        if p.body.pos == 0 or p.details or len(p.body.text) > 820:
            continue
        if p.kind == "mention" and _explicit(p.body.text):
            p = Item("decision", p.body, p.anchors, p.qualifiers, p.topics, p.direct, p.signal)
        if p.kind == "decision" and _CAVEAT.search(p.body.text):
            continue
        if p.kind in ("open", "unapproved", "decision", "proposal"):
            rows.append(p)
    return tuple(rows)


def _related(old: Item, new: Item, older: Document, newer: Document) -> bool:
    # Only make a link to the later passage. Co-occurrence is not resolution.
    heading = older.heading(old.body)
    if not heading or heading != newer.heading(new.body):
        return False
    a, b = old.body.text, new.body.text
    if max(len(a), len(b)) > 240:
        return False
    before = [s for s in re.split(r"[。！？；，]", a) if _OPEN.search(s)]
    after = [s for s in re.split(r"[。！？；，]", b) if _RESULT.search(s)]
    for left in before:
        for right in after:
            for start, _, n in SequenceMatcher(None, left, right, autojunk=False).get_matching_blocks():
                shared = left[start : start + n]
                if n >= 4 and re.fullmatch(r"[\u3400-\u9fff]{4,}", shared) and shared not in heading:
                    return True
    return False


def status_pair(docs: tuple[Document, ...], focus: ReadingFocus, question: str) -> tuple[Selection, ...]:
    if (
        len(docs) != 2
        or focus.purpose != "status"
        or focus.target != "passage"
        or focus.category not in (None, "open", "decision")
        or focus.terms
        or focus.refinements
        or focus.aspects
        or _SERIAL.search(question)
        or _STATUS_QUERY.search(question)
    ):
        return ()
    for d in docs:
        if (
            d.source.kind != "UNCLASSIFIED"
            or d.source.format not in PROSE_FORMATS
            or not d.units
            or not d.units[0].eligible
            or d.units[0].table
            or d.units[0].boundary
        ):
            return ()
    proof = ordered(docs[0].units[0].text, docs[1].units[0].text)
    if not proof:
        return ()
    early, _ = proof
    groups = [_labels(d, focus) for d in docs]
    selection = []
    for i, rows in enumerate(groups):
        counts: Counter[Category] = Counter(p.kind for p in rows)
        wanted = [p for p in rows if not focus.category or p.kind == focus.category]
        # Reserve a place for each distinct finding before filling in source order.
        first: dict[Category, Item] = {}
        for point in wanted:
            first.setdefault(point.kind, point)
        chosen = sorted(wanted, key=lambda p: first[p.kind] is not p)[:5]
        chosen.sort(key=lambda p: p.body.pos)
        if focus.category == "open" and i != early:
            previous = [p for p in groups[early] if p.kind == "open"][:5]
            for p in (r for r in rows[:32] if r.kind == "decision"):
                if len(chosen) >= 7:
                    break
                if any(_related(past, p, docs[early], docs[i]) for past in previous):
                    chosen.append(p)
        d = docs[i]
        selection.append(Selection(d.source.filename, d.units[0], 0, tuple(chosen), dict(counts), len(rows)))
    return tuple(selection) if any(s.items for s in selection) else ()


_ROLES = {"open": "待定", "unapproved": "未获批准", "decision": "决定或进展", "proposal": "提议"}


def arrange(b: Reading, excerpts: tuple[Excerpt, ...]) -> Reading | None:
    if (
        len(b.documents) != 2
        or b.focus.purpose != "status"
        or b.focus.target != "passage"
        or b.focus.terms
        or b.focus.category not in (None, "open", "decision")
        or any(
            d.source.kind != "UNCLASSIFIED" or not d.source.identity or d.grid or d.chapters
            for d in b.documents
        )
    ):
        return None
    texts = {e.label: e.text for e in excerpts}
    labels = tuple(d.source.identity or "" for d in b.documents)
    if any(
        not r or r.ordinal != 0 or r.label not in texts
        for r in (next((ref for ref in b.references if ref.label == k), None) for k in labels)
    ):
        return None
    proof = ordered(texts[labels[0]], texts[labels[1]])
    if not proof:
        return None
    earlier, basis = proof
    later = 1 - earlier
    claims = []
    for idx in (later, earlier):
        for p in sorted(
            b.documents[idx].points,
            key=lambda p: p.category != "open" if b.focus.category == "open" else p.category == "open",
        ):
            if p.category not in _ROLES or p.note or p.continuation:
                return None
            role = _ROLES[p.category]
            if idx == later and b.focus.category == "open" and p.category == "decision":
                role = "同节后续记录"
            claims.append(
                ReadClaim(
                    text=role, labels=tuple(dict.fromkeys((labels[idx], *p.labels))), quotes=(p.target,)
                )
            )
    order = RecordOrder(earlier=labels[earlier], later=labels[later], basis=basis)
    title = {"open": "哪些还没定", "decision": "决定与进展"}.get(b.focus.category or "", "决定与待定事项")
    guidance = (
        "仅按这两份原文标题的"
        + ("序号" if basis == "ordinal" else "日期")
        + "排序。较早记录只代表当时的说法。后文未提及，不能推断事项已经解决。"
    )
    if any(
        sum(n for cat, n in doc.found if not b.focus.category or cat == b.focus.category) > 5
        for doc in b.documents
    ):
        guidance += " 每份最多展示 5 处所问内容，另列可对照的后续原文。"
    return b.model_copy(
        update={"title": title, "guidance": guidance, "claims": tuple(claims), "record_order": order}
    )
