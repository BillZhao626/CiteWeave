"""Match the selected authors' submissions to a report, one register at a time."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .focus import pattern
from .guide_decisions import (
    _MARK,
    _SCHEDULED,
    Interval,
    Report,
    _body,
    _choice_text,
    _choices,
    _effect,
    _pending,
)
from .guide_mentions import _CODE, Entry, _attribution, _entries
from .guide_scopes import Paper
from .guide_units import Paragraph, Pick, Rows, consecutive, excerpt

_NUMBER = re.compile(r"(?<!\S)(" + _CODE.pattern + r")(?!\S)", re.ASCII)
_NAMES = re.compile(r"\s*(?:[,，、;；]|\band\b)\s*", re.I)
_REVISED = re.compile(
    r"\b(?:cancelled|superseded|withdrawn|rescinded|reversed|revoked)\b|已撤销|已撤回|作废", re.I
)


@dataclass(frozen=True)
class Submission:
    page: Paper
    mark: Paragraph
    code: str
    authors: tuple[str, ...]

    def cover(self) -> tuple[Pick, ...]:
        return (excerpt("原稿文号", self.mark, kind="identity"), *self.page.head.show())

    def agrees(self, entry: Entry) -> bool:
        parts = re.split(r"\t+", entry.item.text.strip())
        author = entry.author.casefold()
        people = {self.page.head.name.casefold(), *(n.casefold() for n in self.authors)}
        return (
            self.code == entry.code
            and len(parts) == 3
            and " ".join(parts[1].split()).casefold() == self.page.head.subject.casefold()
            and author in people
        )


def submission(page: Paper) -> Submission | None:
    front = min(page.head.title.start, page.head.by.start, page.head.purpose.start)
    ids = [(r, m[1]) for r in page.rows if r.start < front for m in _NUMBER.finditer(r.clean)]
    names = tuple(_NAMES.split(page.head.name))
    if len(ids) != 1 or not all(names):
        return None
    mark, code = ids[0]
    if any(page.units[i].verbatim_only for i in mark.at):
        return None
    return Submission(page, mark, code, names)


@dataclass(frozen=True)
class Register:
    report: Report
    section: Paragraph
    body: Rows
    entries: tuple[Entry, ...]


def register(report: Report, papers: tuple[Submission, ...]) -> Register | None:
    """One complete directory. A code elsewhere does not authorize a join."""
    rows = report.page.rows
    listed = _entries(rows)
    hits = []
    for paper in papers:
        local = [x for x in listed if x.code == paper.code]
        if len(local) != 1 or not paper.agrees(local[0]):
            return None
        hits.append(local[0])
    if len({x.label.start for x in hits}) != 1:
        return None
    section = next((x for x in rows if x.heading and x.start == hits[0].label.section), None)
    if not section or any(x.item.section != section.start for x in hits):
        return None
    body = _body(report, section)
    if not set(hits).issubset(_entries(body)):
        return None
    return Register(report, section, body, tuple(hits))


@dataclass(frozen=True)
class Record:
    text: str
    items: tuple[Pick, ...]
    interval: Interval | None = None
    links: tuple[Paragraph | None, ...] = ()


def _recorded(reg: Register, key: str) -> Record | None:
    """Quote one complete, explicitly linked disposition, including its exceptions."""
    if len(reg.entries) != 1:
        return None
    entry = reg.entries[0]
    rows = reg.body
    subject = pattern((key,))
    matches = [
        i
        for i, x in enumerate(rows[:-1])
        if _MARK.fullmatch(x.clean)
        and entry.code in _NUMBER.findall(rows[i + 1].clean)
        and subject.search(rows[i + 1].clean)
    ]
    if len(matches) != 1:
        return None
    group = rows[matches[0] : rows.index(entry.label)]
    if (
        len(group) < 2
        or not consecutive((*group, entry.label))
        or any(_MARK.fullmatch(r.clean) for r in group[1:])
        or any(_REVISED.search(r.clean) for r in rows)
        or any(reg.report.page.units[i].verbatim_only for r in group for i in r.at)
    ):
        return None
    # A motion may be rejected, restricted to a pilot, or only partially
    # adopted. Preserve its wording rather than deriving an approval flag.
    return Record(
        f"会议记录中有直接写明 {entry.code} 的决定，适用范围以整段为准。",
        (Pick("文号对应的决定、例外与保留项", group, "decision"),),
    )


def treatment(reg: Register, key: str) -> Record | None:
    body = reg.body
    pending = [(x, size) for x, size in _pending(body) if size.name == key]
    options = [
        rows for rows in _choices(body) if (m := _SCHEDULED.fullmatch(rows[1].clean)) and m["subject"] == key
    ]
    explicit = _recorded(reg, key)
    if len(pending) + len(options) + bool(explicit) != 1:
        return None
    if explicit:
        return explicit
    if any(_REVISED.search(x.clean) for x in body):
        return None
    if options:
        rows = options[0]
        return Record(_choice_text(rows), (Pick("决定的是选择安排，附注仍有效", rows, "open"),))
    row, size = pending[0]
    items = []
    links = []
    for entry in reg.entries:
        group = _attribution(reg.report, reg.section, row, size, entry, body)
        line = None
        if group:
            for part in group:
                if part not in items and row not in part.rows:
                    items.append(part)
                if part.kind == "observation" and any(entry.code in p.clean for p in part.rows):
                    line = part.rows[0]
        links.append(line)
    items.append(excerpt("报告给出的下一步", row, kind="open"))
    return Record(_effect(row, size), tuple(items), size, tuple(links))
