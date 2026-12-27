"""Rank material changes and qualifications without claiming unproved deltas."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .contract import Excerpt, ReadClaim, Reading, ReadPoint
from .focus import _DIRECTIONS, clause_matches
from .proceedings import mentions
from .record_notes import roster_labels

_RANGE = re.compile(
    r"(?<![\d.])\d+(?:\.\d+)?\s*(?:~|–|to|至|～|-)\s*\d+(?:\.\d+)?\s*(?:[A-Za-z]{1,12}|[\u4e00-\u9fff]{1,3})\b",
    re.I,
)
_NAMED = re.compile(r"\b[A-Z]{2,10}\d{1,3}\b")
_NOUN = re.compile(r"\b[A-Z]{2,14}\b")
_SHORT = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class Fact:
    index: int
    point: ReadPoint
    body: str
    raw: str

    @property
    def role(self) -> str:
        return self.point.record_role or ""


def _keys(f: Fact) -> tuple[str, ...]:
    if f.role == "题录":
        return ()
    keys = []
    # Same magnitude AND same named entity in the governing clause. A broad
    # acronym alone does not align measurements or supersede an earlier plan.
    for r in _RANGE.finditer(f.body):
        before = f.body[max(0, r.start() - 65) : r.start()]
        names = _NOUN.findall(before)
        if names:
            keys.append(names[-1] + " · " + _SHORT.sub(" ", r.group()))
    for direction in _DIRECTIONS:
        if clause_matches(direction, f.body):
            keys.append(direction)
    keys.extend(_NAMED.findall(f.body))
    return tuple(dict.fromkeys(keys))


def _sequence(reading: Reading, text: dict[str, str]) -> tuple[int, ...]:
    """Only infer sequence from two titles for the same series with distinct numbers."""
    indices = tuple(range(len(reading.documents)))
    if len(indices) != 2:
        return indices
    ids = []
    for doc in reading.documents:
        header = text.get(doc.source.identity or "", "").strip()
        groups = list(
            re.finditer(
                r"(?P<series>[\w -]{2,80}?)\s*(?:#|第)\s*(?P<n>[1-9]\d{0,4})(?![\dA-Za-z])(?:\s*[次届])?",
                header,
            )
        )
        if len(groups) != 1:
            return indices
        ids.append((" ".join(groups[0]["series"].casefold().split()), int(groups[0]["n"])))
    return (1, 0) if ids[0][0] == ids[1][0] and ids[0][1] > ids[1][1] else indices


def _shortlist(rows: list[Fact], b: Reading) -> list[tuple[Fact, str]]:
    if b.focus.report_view == "section-v3":
        # The two explicitly requested headings are the comparison axis.
        # A pending item need not repeat a code or a measurement in the other
        # record. Keep each on its own side, without claiming a transition.
        return [(x, "议题记录") for x in rows]
    documents = len(b.documents)
    members: dict[str, set[int]] = defaultdict(set)
    for x in rows:
        for k in _keys(x):
            members[k].add(x.index)
    shared = {k for k, v in members.items() if len(v) == documents == 2}
    relevant = []
    seen: Counter[tuple[int, str] | tuple[int, str, str]] = Counter()
    named = b.focus.aspects
    for x in rows:
        keys = _keys(x)
        common = next((k for k in keys if k in shared), "")
        head = common or next((t for t in named if mentions(t, x.raw)), "")
        if not head and keys:
            head = keys[0]
        if x.role == "题录":
            head = "命中范围"
        elif x.role == "范围说明":
            if not common:
                continue
        elif not named and not b.focus.refinements and not b.focus.category:
            # Show representative rows, not every unrelated detail in a log.
            if x.role == "待定" and not common and documents > 1:
                continue
            if x.role == "阶段记录" and not common:
                if seen[x.index, "阶段记录"] >= 1:
                    continue
                seen[x.index, "阶段记录"] += 1
            if x.role == "含未决项" and x.point.category == "summary" and documents > 1 and not common:
                continue
            if x.role in {"研究计划", "后续不再推进"} and not common:
                seen[x.index, x.role] += 1
                if seen[x.index, x.role] > 1:
                    continue
        if not head:
            head = "议题记录"
        if x.role == "待定":
            seen[x.index, head, "open"] += 1
            if seen[x.index, head, "open"] > 1 and not b.focus.category:
                continue
        relevant.append((x, head))
    # When the same entity spans several open conditions, match the condition
    # named in the other record rather than simply taking the first mention.
    final = []
    for x, head in relevant:
        if x.role == "待定" and head in shared and head not in _DIRECTIONS and not b.focus.category:
            local = [z for z in rows if z.index == x.index and z.role == "待定" and head in _keys(z)]
            others = {
                w.casefold()
                for z in rows
                if z.index != x.index and mentions(head, z.raw)
                for w in re.findall(r"[A-Za-z]{3,}", z.raw)
            }
            x = max(
                local,
                key=lambda f: len({w.casefold() for w in re.findall(r"[A-Za-z]{3,}", f.raw)} & others),
                default=x,
            )
        final.append((x, head))
    groups = Counter(axis for _, axis in final)

    def position(item: tuple[Fact, str]) -> int:
        x, axis = item
        if x.role == "题录":
            return 0
        if axis in shared and " · " in axis:
            return 1
        if axis in shared and axis in _DIRECTIONS:
            return 2
        if axis in shared:
            return 3
        if x.role == "评估候选":
            return 4
        if named and groups[axis] > 1:
            return 5
        return 6

    return sorted(final, key=position)


def record_claims(b: Reading, excerpts: tuple[Excerpt, ...]) -> tuple[ReadClaim, ...]:
    text = {e.label: e.text for e in excerpts}
    rows = []
    for i in _sequence(b, text):
        for p in b.documents[i].points:
            content = p.labels[-1 - len(p.continuation) :]
            rows.append(Fact(i, p, text[content[0]], "\n".join(text[t] for t in content)))
    output = []
    for entry, axis in _shortlist(rows, b):
        point = entry.point
        quote: tuple[str, ...] = ()
        if entry.role == "题录":
            name = "、".join(point.matches)
            if b.focus.report_view:
                doc = b.documents[entry.index]
                message = f"{doc.source.label}的本节中，{name} 只出现在来稿题录。不能把来稿标题当成会议结论。"
            else:
                message = (
                    f"本节中，{name} 只出现在来稿题录。下面列出同节的会议记录，不能把来稿标题当成会议结论。"
                )
        elif point.note:
            message = point.note.text
        else:
            quote = point.labels[-1 - len(point.continuation) :]
            message = point.record_role or point.summary
        output.append(
            ReadClaim(
                text=message,
                labels=point.labels,
                quotes=quote,
                axis=axis,
                options=roster_labels(point, text) if point.note else (),
            )
        )
    return tuple(output)


def scope_notice(b: Reading) -> str | None:
    """No result is a user-visible outcome. A scope lead remains a lead."""
    f = b.focus
    if (
        f.target != "proceedings"
        or b.claims
        or b.record_digest
        or not f.refinements
        or f.origin != "continued"
        or {p.record_role for d in b.documents for p in d.points} != {"范围说明"}
    ):
        return None
    prompt = "、".join(t for t in f.refinements if t in b.request.question)
    subject = f"关于“{prompt}”，" if prompt else ""
    return f"{subject}本轮只找到说明讨论范围的段落，缺少直接结论。不能据此确认先前的条件在这里也适用。"
