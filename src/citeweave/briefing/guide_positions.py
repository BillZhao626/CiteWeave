"""Match a submitted plan to the other author's position on the same object.

An attributed body statement is independently usable even when an unrelated
Word caption field is excluded. The selector never evaluates a field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .contract import Reading
from .focus import _COMPARE, VOCABULARY, pattern
from .guide_origins import _LIST, _WITHDRAWN
from .guide_scopes import Paper
from .guide_units import Guide, Paragraph, Pick, Rows, excerpt, shared_title, words

_SUBMITTED = re.compile(r"\b(?:discussion|consideration|approval|decision|review)\b|讨论|审议", re.I)
_STATUS = re.compile(r"定了|定下|达成|通过|采纳|已确定|正式标准|会议结论|approved|adopted|finali[sz]ed", re.I)
_VIEW = re.compile(
    r"\b(?:our (?:view|position|perspective|opinion)|we (?:believe|consider|recommend|suggest|propose))\b",
    re.I,
)
_STANCE = re.compile(r"\b(?:should|must|recommend|suggest|favor|prefer)\b", re.I)
_SUBJECT = re.compile(r"(?<![\w-])([A-Z][A-Z0-9-]{1,14})(?![\w-])", re.ASCII)
_OBSERVED = re.compile(r"^(?:observation|finding|problem|limitation|观察|问题)\s*[\d.a-z-]*\s*[:：]", re.I)
_REASON = re.compile(r"\b(?:due to|because|limited by|owing to)\b|因为|由于", re.I)
_LIMIT = re.compile(
    r"\b(?:cannot|unable|lacks?|limited|limitations?|restricted|insufficient|fails?|shortage|does not support|not possible|not enough)\b|无法|限制|不能|不足",
    re.I,
)
_SCOPE = re.compile(
    r"\b(?:beyond|larger than|exceed\w*|exten\w*|increas\w*|higher than|greater than)\b|超过|增大", re.I
)
_NARROW = re.compile(r"\b(?:below|smaller|lower|decreas\w*|within|at most|less than)\b|低于|不超过", re.I)
_ORDER = re.compile(r"(?:第\s*([12一二])\s*(?:家|方|份|个)|\b(first|second)\b)", re.I)


@dataclass(frozen=True)
class Position:
    key: str
    rows: Rows
    proposal: bool
    asks_confirmation: bool = False

    def point(self) -> Pick:
        if self.proposal:
            return Pick(f"{self.key} · 提出的做法", self.rows, "proposal")
        if self.asks_confirmation:
            return Pick(f"{self.key} · 作者认为还要由其他方面确认", self.rows, "observation")
        return Pick(f"{self.key} · 作者在正文中的判断", self.rows, "observation")


def _items(p: Paper, i: int) -> Rows:
    lead = p.rows[i]
    if not lead.clean.endswith((":", "：")):
        return (lead,)
    # Require a genuine, unbroken sibling list. Do not invent bullets from
    # adjacent paragraphs or truncate a conditional list at a hidden item.
    taken = [lead]
    key = None
    for idx in range(i + 1, len(p.rows)):
        r = p.rows[idx]
        if not r.follows(taken[-1]):
            return ()
        indent = p.units[r.start].numbering
        if not indent or (key and key[0] != indent[0]):
            break
        if r.heading or (key and key != indent) or _WITHDRAWN.search(r.clean):
            return ()
        key = indent
        taken.append(r)
    if len(taken) < 2 or taken[-1].clean.endswith((":", "：")):
        return ()
    return tuple(taken)


def _positions(p: Paper) -> tuple[Position, ...]:
    # A front section and its recap can repeat a complete list. Two different
    # tails after the same lead remain distinct. Keep the first physical witness.
    result: dict[tuple[str, ...], Position] = {}
    for i, r in enumerate(p.rows):
        line = r.clean
        if r.heading or r.start <= p.head.purpose.start or _WITHDRAWN.search(line):
            continue
        proposal = bool(_LIST.match(line))
        if not proposal and not (_VIEW.search(line) and _STANCE.search(line)):
            continue
        key = _SUBJECT.search(line)
        if not key or key[1] in ("WE", "OUR"):
            continue
        items = _items(p, i)
        if not items:
            continue
        delegated = bool(
            re.search(
                r"\bshould be\s+(?:(?:discussed|reviewed|checked|verified) and )?confirmed by other\b",
                line,
                re.I,
            )
        )
        result.setdefault(tuple(x.clean for x in items), Position(key[1], items, proposal, delegated))
    return tuple(result.values())


def _links(item: Position) -> frozenset[tuple[str, bool, bool, str]]:
    return _index(item.rows[0].clean, item.key)


def _index(text: str, key: str) -> frozenset[tuple[str, bool, bool, str]]:
    more, less = bool(_SCOPE.search(text)), bool(_NARROW.search(text))
    return frozenset((key, more, less, term) for term in words(text) - {key.casefold()})


def _reason(page: Paper, item: Position) -> Paragraph | None:
    lead = item.rows[0]
    index = page.rows.index(lead)
    for prev in reversed(page.rows[:index]):
        if prev.heading or prev.section != lead.section or not lead.follows(prev):
            break
        text = prev.clean
        if _WITHDRAWN.search(text) or _LIST.match(text):
            break
        if _OBSERVED.match(text):
            if (
                _REASON.search(text)
                and _LIMIT.search(text)
                and pattern((item.key,)).search(text)
                and _links(item) & _index(text, item.key)
            ):
                return prev
            break
        lead = prev
    return None


def _resume(page: Paper, q: str, before: Reading, explicit: tuple[str, ...]) -> Guide | None:
    order = _ORDER.search(q)
    if order:
        n = 0 if (order[1] or order[2]).lower() in ("1", "一", "first") else 1
        if n >= len(before.effective_ids) or before.effective_ids[n] != page.version:
            return None
    choices = [p for p in _positions(page) if all(set(r.at) <= page.cited for r in p.rows)]
    if len(choices) != 1:
        return None
    chosen = choices[0]
    if any(not pattern((v,)).search(page.head.name + " " + chosen.key) for v in explicit):
        return None
    basis = _reason(page, chosen)
    if not basis:
        return None
    cover = page.head.show()
    return Guide(
        f"{page.head.name} 为什么提出这项建议",
        f"就上次提到的 {chosen.key}，作者先指出现有做法的限制，再提出可能的改动。两段都来自这份提交材料。",
        ((excerpt("现有做法的限制和原因", basis, kind="observation"), chosen.point(), *cover),),
        "find",
        continued=True,
    )


def positions(
    pages: tuple[Paper, ...], q: str, names: tuple[str, ...], before: Reading | None
) -> Guide | None:
    for terms in VOCABULARY.values():
        if pattern(terms).search(q) and not all(pattern(terms).search(p.head.subject) for p in pages):
            return None
    if any(not _SUBMITTED.search(p.head.purpose.clean) for p in pages):
        return None
    if len(pages) == 1 and before and re.search(r"为什么|原因|理由|为何|\bwhy\b", q, re.I):
        return _resume(pages[0], q, before, names)
    if len(pages) != 2:
        return None
    left, right = pages
    if left.head.name.casefold() == right.head.name.casefold() or not shared_title(
        left.head.subject, right.head.subject
    ):
        return None
    if _STATUS.search(q):
        if names:
            return None
        return Guide(
            "这两份提交材料不能证明会上是否通过",
            "两份文件列明了各自的提交用途。要确认是否采纳，请查看对应会议的决定记录。是否已写入规范，还要核对正式规范及版本。",
            tuple(p.head.show() for p in pages),
            "status",
        )
    if not _COMPARE.search(q) or not re.search(
        r"提案|建议|主张|观点|立场|propos|position|recommend", q, re.I
    ):
        return None
    # Index the right side by object, direction and a second shared word.
    # Do not materialise a cross product of all mentions in the two papers.
    by_word: dict[tuple[str, bool, bool, str], list[Position]] = {}
    for item in _positions(right):
        for index in _links(item):
            by_word.setdefault(index, []).append(item)
    pair = None
    for position in _positions(left):
        subject_line = " ".join((left.head.name, right.head.name, position.key))
        if any(not pattern((n,)).search(subject_line) for n in names):
            continue
        for index in _links(position):
            for candidate in by_word.get(index, ()):
                if pair is not None and (pair[0] is not position or pair[1] is not candidate):
                    return None
                pair = position, candidate
    if not pair:
        return None
    subject = pair[0].key
    groups = tuple((s.point(), *p.head.show()) for s, p in zip(pair, pages, strict=True))
    note = "两份原文都讨论了同一对象。分别列出表态以核对适用前提，不能据此认定会议采纳。"
    if pair[0].proposal != pair[1].proposal:
        actor, review = (left, right) if pair[0].proposal else (right, left)
        if next(s for s in pair if not s.proposal).asks_confirmation:
            note = f"{actor.head.name} 提出可考虑的做法，{review.head.name} 提出还需要其他方面确认。仅凭这段话，看不出后者是否赞同前者的具体做法。"
    return Guide(f"双方对 {subject} 的建议与判断", note, groups, "compare")
