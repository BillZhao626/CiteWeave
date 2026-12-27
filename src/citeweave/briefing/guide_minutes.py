"""Read meeting notes as agenda items with attributed turns, including wrapped lines."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .guide_relations import meeting_request
from .guide_units import Guide, Pick, Rows, consecutive, shared_title, words

_MARK = re.compile(r"^[-+*•]\s+")
_ITEM = re.compile(r"^(?:[-+*•]\s+)?(?:draft|topic|item|agenda item|提案|主题|议题)\s*[:：]\s*(.+)$", re.I)
_TALK = re.compile(
    r"^(?:[-+*•]\s+)?(?:[A-Z][\w.-]*(?:\s+[A-Z][\w.-]*){0,4}|[\u3400-\u9fff]{2,10})\s*[:：]\s*\S"
)
_PART = re.compile(r"^(?:\d+[.)]\s|#{1,5}\s)")
_ID = re.compile(r"^[a-z][\w.]+(?:-[\w.]+){2,}$", re.I)
_REQUEST = re.compile(
    r"\b(?:would be good|suggest\w*|request\w*|asked|should|needs? to|have to|after adoption|"
    r"move (?:it )?forward|follow[- ]?up|clarify|clarification|feedback|action item)\b|建议|后续|跟进|澄清|需要",
    re.I,
)
_ISSUE = re.compile(
    r"\b(?:under discussion|questions? (?:the )?need|questioned|contradict\w*|unresolved|"
    r"disagree\w*|still open|disput\w*|oppos\w*)\b|未决|待定|分歧|未定|争议",
    re.I,
)


@dataclass(frozen=True)
class Item:
    title: str
    head: Rows
    notes: tuple[Rows, ...]

    def next_step(self) -> tuple[Pick, ...]:
        # Bind the marker and its work product to the same speaker.
        requests = [note for note in self.notes if meeting_request(" ".join(r.clean for r in note))]
        if not requests:
            return ()
        group = tuple(p for s in requests for p in s)
        if len(group) > 7 or not consecutive(group):
            group = requests[0]
        return Pick("议题", self.head), Pick("发言中的后续建议", group, "observation")

    def show(self, follow: bool = False, issue: bool = False) -> tuple[Pick, ...]:
        if not self.notes:
            return ()
        leading = Pick("议题", self.head)
        if issue:
            line = next(
                (i for i, part in enumerate(self.notes) if _ISSUE.search(" ".join(r.clean for r in part))),
                None,
            )
            if line is None:
                return ()
            group = sum(self.notes[max(0, line - 1) : line + 2], ())
            if len(group) > 7 or not consecutive(group):
                group = self.notes[line]
            return leading, Pick("争议和讨论上下文", group, "open")
        # A short list is one update. Preserve 'no change' and any exception.
        group = tuple(r for note in self.notes for r in note)
        if (
            len(group) <= 4
            and consecutive(group)
            and (not follow or any(_REQUEST.search(r.clean) for r in group))
        ):
            return leading, Pick("原文记录", group, "observation")
        for i, note in enumerate(self.notes):
            speech = " ".join(r.clean for r in note)
            if not _REQUEST.search(speech):
                continue
            if speech.endswith(("?", "？")):
                if follow:
                    continue
                if i + 1 < len(self.notes) and len(note) + len(self.notes[i + 1]) <= 7:
                    return leading, Pick("问题与回应", note + self.notes[i + 1], "observation")
                continue
            return leading, Pick("发言和跟进建议", note, "observation")
        if follow:
            return ()
        return leading, Pick("会上发言", self.notes[0], "observation")


def _items(rows: Rows) -> tuple[Item, ...]:
    result = []
    for i, lead in enumerate(rows):
        key = _ITEM.fullmatch(lead.clean)
        if not key and not _MARK.match(lead.clean):
            continue
        head = (lead,)
        begin = i + 1
        if key:
            title = key[1].strip("* ")
        else:
            # A plain bullet qualifies as a heading only if it introduces
            # a stand-alone document identifier, possibly after a wrapped line.
            marker = next(
                (j for j in range(i + 1, min(i + 4, len(rows))) if _ID.fullmatch(rows[j].clean)), None
            )
            if marker is None or not consecutive(rows[i : marker + 1]):
                continue
            head = rows[i:marker]
            if any(_MARK.match(r.clean) or _TALK.match(r.clean) for r in head[1:]):
                continue
            title = " ".join(r.clean for r in head).lstrip("*•-+ ")
            begin = marker + 1
        notes: list[Rows] = []
        for n in range(begin, len(rows)):
            row = rows[n]
            if (
                not row.follows(rows[n - 1])
                or row.heading
                or _PART.match(row.clean)
                or _ITEM.match(row.clean)
                or not key
                and _MARK.match(row.clean)
            ):
                break
            if _TALK.match(row.clean) or key and _MARK.match(row.clean):
                notes.append((row,))
            elif notes:
                if len(notes[-1]) >= 7:
                    notes = []
                    break
                notes[-1] += (row,)
        if notes and all(len(x) <= 7 for x in notes):
            result.append(Item(title, head, tuple(notes)))
    return tuple(result)


def minutes(
    views: tuple[Rows, ...],
    question: str,
    *,
    overview: bool,
    compare: bool,
    linked: bool,
    resolve_relations: bool = True,
) -> Guide | None:
    follow = bool(re.search(r"跟进|后续|待办|action items?|follow.up", question, re.I))
    issue = bool(re.search(r"分歧|未决|没(?:有)?解决|争议|unresolved|disagreements?", question, re.I))
    if not (follow or issue or overview or compare) or len(views) > 2:
        return None
    if (
        not re.search(r"会(?:议|后|上|相比)|两次会|会议记录|\b(?:meetings?|minutes)\b", question, re.I)
        and not linked
    ):
        return None
    items = tuple(_items(rows) for rows in views)
    if not all(items):
        return None
    boundary = "发言、请求和建议按会议记录展示，不能据此认定已经执行或通过。"
    if issue or follow or len(items) == 1:

        def select(i: Item):
            if follow and resolve_relations and not issue:
                return i.next_step()
            return i.show(follow, issue)

        groups = tuple(tuple(p for i in doc for p in select(i))[:4] for doc in items)
        if not all(groups):
            if not issue or len(items) < 2 or not any(groups):
                return None
            # Do not silently narrow the file set. Retain an explicit topic
            # locator on a side without an independently identifiable dispute.
            groups = tuple(
                g or (Pick("该份仅定位到议题，未据此判断争议", doc[0].head),)
                for doc, g in zip(items, groups, strict=True)
            )
        title = "仍在讨论的问题" if issue else "会上提出的跟进事项" if follow else "会议讨论了什么"
        return Guide(
            title,
            boundary,
            groups,
            "status" if follow or issue else "overview",
            () if follow or issue else ("会后还需要跟进什么？",),
            continued=linked and (issue or follow),
        )
    if compare:
        # Bound all-pairs matching before it starts. Never silently truncate
        # an agenda and infer uniqueness from a prefix.
        if len(items[0]) * len(items[1]) > 4096:
            return None
        pairs = []
        for a in items[0]:
            candidates = [b for b in items[1] if shared_title(a.title, b.title)]
            if len(candidates) != 1:
                continue
            b = candidates[0]
            if sum(shared_title(x.title, b.title) for x in items[0]) == 1:
                pairs.append((a, b))
        if pairs:
            pairs.sort(key=lambda pair: words(pair[0].title) == words(pair[1].title), reverse=True)
            paired = tuple(tuple(p for pair in pairs[:2] for p in pair[j].show()) for j in (0, 1))
            return Guide(
                "两份记录中的同一议题",
                "按标题用词对齐，依照所选文件顺序列出。" + boundary,
                paired,
                "compare",
                ("还有哪些分歧？",),
            )
    return None
