"""Match work in numbered meeting records without inferring adoption or chronology from names."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .guide_relations import _CLOSED, meeting_request
from .guide_units import Guide, Paragraph, Pick, Rows, consecutive, excerpt, sentences

_SERIES = re.compile(
    r"\b(?:meeting minutes|minutes|met at|met during|meeting notes)\b.{0,80}?\b([a-z][a-z0-9-]+)\s*#?\s+(\d{1,5})\b"
    r"|([A-Za-z][A-Za-z0-9-]+)\s*第?\s*(\d{1,5})\s*(?:次会|会议纪要)",
    re.I,
)
_HIDDEN_TAG = re.compile(r"\s+\{#[^{}]{1,400}\}\s*$")
_SUBJECT = re.compile(r"(?:\b(?:title|topic|subject|item)|议题|主题)\s*[:：]\s*", re.I)
_ENTRY = re.compile(r"^(?:#*\s*)?(?:\d+[).、]|议题\s*\d+|[A-Z]\.)\s*\S")
_SKIP = re.compile(
    r"\b(?:withdrawn|omitted|cancelled|canceled|skipped|not (?:presented|discussed|covered)|postponed)\b|取消|跳过|未讨论|撤回",
    re.I,
)
_LINK = re.compile(
    r"(?:draft|report|revision|proposal|working document|草案|报告|提案)\s*[:：]\s*"
    r"(https://[a-z0-9.-]+(?:/[a-zA-Z0-9_.~-]+)+)/(?:v|rev-?)?(\d{1,6})/?",
    re.I,
)
_SPEAKER = re.compile(
    r"^(?:[-*•]\s*)?(?!(?:draft|title|presenter|speaker|author|slides?|time|document|主持|报告人)\s*[:：])"
    r"[\w .’'-]{2,58}(?:\s*\([^\n)]{1,28}\))?\s*[:：]\s*(?!https?://)\S.*",
    re.I,
)
_CALL = re.compile(
    r"\b(?:strongly (?:recommend|urge)|please|next steps?|action items?)\b|后续行动|强烈建议|待办|请", re.I
)
_SETTLED = re.compile(
    r"\b(?:(?:already |finally )?resolved|settled|completed|rescinded|cancelled|closed|retracted|withdrawn|rejected)\b|已(?:撤销|解决|完成|取消|拒绝)",
    re.I,
)
_CONCERN = re.compile(
    r"\b(?:concerns?|objections?|disagree\w*|unresolved|objections?|caution(?:s|ed)?|questioned|not yet|open issues?)\b|未决|质疑|尚未|争议|顾虑|担心",
    re.I,
)
_UPDATE = re.compile(
    r"(?:^|\W)(?:status|progress|outcome|goal|proposed\s+[\w -]{1,50}|进度|目标|状态|提议)\s*[:：]", re.I
)
_FOLLOW = re.compile(r"跟进|接下来|还有什么要做|后续|下一步|待办|next|follow.up|action items?", re.I)
_ISSUE = re.compile(
    r"没(?:有)?(?:敲定|定|解决)|未决|分歧|争议|还在(?:研究|讨论)|有待解决|unresolved|open issues?|disagreement",
    re.I,
)
_STOP = frozenset(
    "meeting discussion status report presentation document administrative working group update agenda administration section issue items summary minutes overview project changes progress questions feedback future work next steps and for the of on in to a as with from by and introduction chair".split()
)


def _content(r: Paragraph) -> tuple[int, int]:
    cut = _HIDDEN_TAG.search(r.text)
    end = cut.start() if cut else len(r.text)
    start = re.match(r"^#*\s*", r.text).end()
    field = _SUBJECT.search(r.text, start, end)
    if field:
        start = field.end()
    elif r.heading:
        prefix = re.match(r"\d+[).、]\s*", r.text[start:end])
        if prefix:
            start += prefix.end()
    return (start, end) if start < end else (0, len(r.text))


@dataclass(frozen=True)
class Record:
    series: str
    number: int
    team: frozenset[str]
    item: Pick


def _record(rows: Rows) -> Record | None:
    options = []
    for r in rows[:8]:
        start, end = _content(r)
        if not r.heading:
            first = next(iter(sentences(r.text)), None)
            if not first:
                continue
            start, end = first[:2]
        m = _SERIES.search(r.text[start:end])
        if not m:
            continue
        number = int(m[2] or m[4])
        if number > 0:
            series = (m[1] or m[3]).casefold()
            terms = frozenset(re.findall(r"[a-z][a-z0-9-]+", r.text[start : start + m.end()].casefold()))
            group = terms - _STOP - {series, "the", "during", "at", "met", "notes", "for", "team", "wg"}
            options.append(Record(series, number, group, excerpt("会议原文", r, start, end, "identity")))
    return options[0] if len(options) == 1 else None


@dataclass(frozen=True)
class Entry:
    heading: Paragraph
    notes: Rows
    version: tuple[str, str] | None
    keys: frozenset[tuple[str, str]]

    def title(self) -> Pick:
        return excerpt("讨论的工作", self.heading, *_content(self.heading))

    def request(self) -> Paragraph | None:
        for n in self.notes:
            if not _SPEAKER.match(n.clean) or _SETTLED.search(
                re.sub(r"\b(?:get|be) resolved\b", "", n.clean, flags=re.I)
            ):
                continue
            if any(
                _CALL.search(part) and not (_CLOSED.search(part) or part.endswith(("?", "？")))
                for _, _, part in sentences(n.clean)
            ):
                return n
        return next((n for n in self.notes if meeting_request(n.clean)), None)

    def account(self) -> tuple[Pick, ...]:
        # Keep a procedure's goal and status together, even if one is a fragment.
        for i, n in enumerate(self.notes):
            if _UPDATE.search(n.clean):
                end = i + 1
                while end < len(self.notes) and _UPDATE.search(self.notes[end].clean):
                    end += 1
                if end - i <= 3:
                    return self.title(), Pick("工作内容与进度", self.notes[i:end], "observation")
        return ()


def _entries(rows: Rows) -> list[Entry]:
    entries = []
    for i, h in enumerate(rows):
        if not h.heading or not _ENTRY.match(h.clean):
            continue
        start, end = _content(h)
        label = h.text[start:end]
        notes = []
        for j in range(i + 1, len(rows)):
            n = rows[j]
            if n.heading:
                break
            notes.append(n)
        if (
            not notes
            or not consecutive((h, *notes))
            or _SKIP.search(h.clean)
            or any(_SKIP.search(n.clean) for n in notes)
        ):
            continue
        # An identifier must belong to the section opening. Never fetch a URL.
        ref = _LINK.fullmatch(notes[0].clean)
        if any(_LINK.fullmatch(n.clean) for n in notes[1:]):
            continue
        version = (ref[1], ref[2]) if ref else None
        words = re.findall(r"[a-z]{2,}[a-z0-9]*", label.lower())
        keys = frozenset(
            (a, b) for a, b in zip(words, words[1:], strict=False) if a not in _STOP and b not in _STOP
        )
        entries.append(Entry(h, tuple(notes), version, keys))
    return entries


def _overview(info: Record, items: list[Entry]) -> Guide | None:
    seen = set()
    picks = [info.item]
    for e in items:
        if not e.version or e.version[0] in seen:
            continue
        voices = tuple(n for n in e.notes[1:] if _SPEAKER.match(n.clean))
        if not voices or len(voices[0].clean) < 16:
            continue
        seen.add(e.version[0])
        question = re.search(r"[?？](?:\s|$)", voices[0].clean)
        group = voices[:2]
        if not consecutive(group) or not question and (len(group) < 2 or len(group[1].clean) > 60):
            group = group[:1]
        picks.extend([e.title(), Pick("会议中的讨论", group, "observation")])
        if len(seen) == 3:
            break
    if len(seen) < 2:
        return None
    return Guide(
        "会上讨论的几项工作",
        "按议程顺序列出有发言的不同工作。与会者的建议、质疑或回应不能代表会议通过的决定。",
        (tuple(picks),),
    )


def _pairs(left: list[Entry], right: list[Entry], revision: bool):
    def keys(e):
        if revision:
            return (e.version[0],) if e.version else ()
        return () if e.version else tuple(e.keys)

    def unique(entries):
        counts = Counter(k for e in entries for k in keys(e))
        return {key: e for e in entries for key in keys(e) if counts[key] == 1}

    a = unique(left)
    b = unique(right)
    # One-to-one links only. Reject a combined agenda title pointing to two different items.
    links = {(a[k].heading.start, b[k].heading.start): (a[k], b[k]) for k in a.keys() & b.keys()}
    one = Counter(i for i, j in links)
    two = Counter(j for i, j in links)
    return [links[i, j] for i, j in sorted(links) if one[i] == two[j] == 1]


def _changed(
    info: tuple[Record, ...],
    items: tuple[list[Entry], ...],
    previous,
    follow: bool,
    issue: bool,
    progress: bool,
) -> Guide | None:
    recent = int(info[0].number < info[1].number)
    carry = follow or issue
    for versioned in (True, False):
        for pair in _pairs(*items, revision=versioned):
            if carry and not all((e.heading.at in before) for e, before in zip(pair, previous, strict=True)):
                continue
            if versioned:
                new = pair[recent].version
                old = pair[1 - recent].version
                if not old or not new or int(old[1]) >= int(new[1]):
                    continue
                selected = [(e.title(), excerpt("原记录的版本", e.notes[0])) for e in pair]
                title = f"同一项工作的修订号从 {old[1]} 变为 {new[1]}"
                warning = "按正文届次和同一路径核对修订号。单凭版本号无法判断技术内容已被认可或采纳。"
            else:
                if progress:
                    continue
                selected = [e.account() for e in pair]
                if not all(selected):
                    continue
                title = "两场都讨论的工作"
                warning = (
                    "按两份议程中唯一相同的连续主题词对读。可核对各自陈述，不能据此断言同一草案已获通过。"
                )
            latest = pair[recent]
            extra = None
            if issue:
                extra = next(
                    (r for r in latest.notes if _CONCERN.search(r.clean) and not _SETTLED.search(r.clean)),
                    None,
                )
                title = "这项工作仍有哪些顾虑"
                warning = "保留较后一次记录中提出的意见。它说明会上存在疑问，后续是否解决需要另查。"
            elif follow:
                extra = latest.request()
                title = "这项工作的后续建议"
                warning = "沿用刚才所读的工作，列出较后一次发言中的请求。是否落实仍需后续记录。"
            if carry and not extra:
                continue
            if extra:
                selected[recent] += (
                    excerpt("较后一次的发言", extra, kind="open" if issue else "observation"),
                )
            return Guide(
                title,
                warning,
                tuple((rec.item, *p) for rec, p in zip(info, selected, strict=True)),
                "compare",
                continued=carry,
            )
    return None


def records(views: tuple[Rows, ...], question: str, *, previous) -> Guide | None:
    issue = bool(_ISSUE.search(question))
    follow = bool(_FOLLOW.search(question))
    if issue or follow:
        if not previous or issue and follow:
            return None
    elif not re.search(
        r"会(?:议|上|后)|次会|这次|上次|两次|会议纪要|\b(?:meeting|minutes|sessions?)\b", question, re.I
    ):
        return None
    records = tuple(_record(rows) for rows in views)
    if not all(records):
        return None
    items = tuple(_entries(rows) for rows in views)
    if not all(items):
        return None
    if len(views) == 1:
        if not (issue or follow) and re.search(
            r"主要|什么|哪些|概括|总结|overview|summary|discussed", question, re.I
        ):
            return _overview(records[0], items[0])
        return None
    if (
        records[0].series != records[1].series
        or records[0].number == records[1].number
        or not records[0].team
        or records[0].team != records[1].team
    ):
        return None
    if not (
        issue
        or follow
        or re.search(r"相比|对照|进展|上次|两次|共同|都提|对比|compare|both|progress", question, re.I)
    ):
        return None
    return _changed(
        records,
        items,
        previous,
        follow,
        issue,
        bool(re.search(r"进展|进度|修订|progress|version", question, re.I)),
    )
