"""Discover, qualify and diversify authored items before emitting any prose."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from math import log
from typing import cast

from .amounts import matching_ranges
from .bounds import ask, relation, source_limit
from .contract import Category, ReadingFocus
from .focus import clause_matches, pattern
from .outline import Area
from .passages import caution, measurement, section_role, unapproved
from .related import RELATED, companion
from .sources import Document, Unit
from .subjects import subject

# Labels are accepted only as a declaration, not as a word anywhere on a line.
_CUES = {
    "decision": r"agreements?|decisions?|resolutions?|agreed|决定|已议定|决议|共识|会议决定|会议决议|已确认",
    "open": r"open (?:issues?|questions?)|pending|unresolved|待定|未决(?:事项)?|待讨论|开放问题|待确认|待办事项",
    "proposal": r"proposals?|recommendations?|suggestions?|建议|提议|提案|方案建议",
    "observation": r"observations?|findings?|观察|发现|主要发现",
    "finding": r"conclusions?|results?|结论|实验结果|研究结论|小结",
    "summary": r"executive summary|abstract|summary|overview|摘要|概要|概述|内容提要|执行摘要",
}
_MARK = re.compile(
    r"^[\s\-•‣*]*(?:\d+(?:\.\d+)*[.)、]?\s+)?(?:"
    + "|".join(f"(?P<{cat}>{rx})" for cat, rx in _CUES.items())
    + r")(?:(?:\s*(?:No\.\s*|#)?\d+(?:[.-]\d+)*[a-z]?)?\s*(?:[:：.、–—]\s*|$))",
    re.I,
)
_OPEN = re.compile(
    r"\b(?:FFS|TBD|not yet agreed|no (?:agreement|consensus|decision)|still open|to be determined|remains? (?:open|undecided|unresolved)|was deferred|pending approval|not adopted)\b|未(?:有|获|达成|形成)(?:一致|共识|结论|通过)|(?:尚未|暂未|未能)(?:确定|决定|同意|达成|通过)|另行(?:确定|讨论)|有待(?:明确|讨论|确认)|待定|待议|暂缓"
    r"|留待[^，。！？；\n]{0,28}(?:讨论|审议|决定|确定|确认)|(?:尚未|暂未|仍未)(?:获批|批准|落实|表决)|未(?:落实|表决)|仍(?:在|需)(?:评审|讨论|协商)|尚无定论",
    re.I,
)
_PROPOSE = re.compile(
    r"\bwe (?:propose|suggest|recommend|prefer|advocate)\b|(?:本文|我们|我方|本报告)(?:提出|建议|推荐)", re.I
)
_CONDITION = re.compile(
    r"\b(?:unless|except|if|only (?:when|for|if)|subject to|provided that|conditional on|at least|at most|up to)\b|仅(?:限|当|在)|除非|除外|不超过|前提是|不得超过|(?:若|如)(?:获批|符合|满足|通过)|以.{1,18}为准",
    re.I,
)
_NEGATIVE = re.compile(
    r"\b(?:not|without|never|cannot|no)\b|不得|禁止|并非|不允许|不适用|不采用|未获批|未批准|不能据此|未随机|无法判断",
    re.I,
)
_STUDY = re.compile(
    r"\b(?:stud(?:y|ied|ies|ying)|investigat\w*|for further|under discussion|under review|to evaluate)\b|(?:进一步|继续|需)(?:研究|讨论|评估)",
    re.I,
)
_REFERENCES = re.compile(
    r"^(?:\[[\d,\- ]+\]|[A-Z]{1,4}\d?[-–]\d{5,}\b|https?://|(?:figure|table|图|表)\s*\d+\b)", re.I
)
_TOKENS = re.compile(r"[A-Za-z][A-Za-z0-9-]{2,35}|[\u4e00-\u9fff]{2,}", re.ASCII)
_IGNORE = set(
    "under then above that other than been have were are shall should would could when also from where whether will may there their with for which this some following based about please and the into such each use not was can all only more these list document defined proposal agreement conclusion summary results".split()
)
_ID = re.compile(r"\b(?:[A-Z][A-Z0-9]{1,12}(?:[-./][A-Z0-9]{1,8})*|[1-9][0-9]?[A-Z]{1,4})\b")
_NUM = re.compile(
    r"(?<![\w.])(?:[<>≤≥]=?\s*)?\d+(?:\.\d+)?(?:\s*(?:–|~|-|to|至)\s*\d+(?:\.\d+)?)?\s*(?:-?\s*(?:bits?|ms|dB|GHz|MHz|GB|MB|Mbps|Gbps|days?|hours?)\b|[%％]|万元|天|小时|个月|元|毫秒|周|个工作日)",
    re.I,
)
_TITLE_NUMBER = re.compile(
    r"(?:\b(?:WG\s*\d+|[A-Za-z]+\d*)\s*(?:meeting\s*)?#\s*(\d{1,4}(?:\s*bis)?)\b|第\s*([0-9一二三四五六七八九十百]+)\s*[届次轮])",
    re.I,
)
_TITLE = re.compile(r"report|meeting|minutes|会议|纪要|简报", re.I)
_EXCLUDE_IDS = {
    "THE",
    "FOR",
    "FFS",
    "TBD",
    "AND",
    "REF",
    "NOT",
    "NOTE",
    "ALL",
    "ETC",
    "NONE",
    "TABLE",
    "FIG",
    "OR",
    "AT",
    "TO",
    "IN",
    "BY",
    "IF",
    "OF",
    "NO",
    "UEs",
}
# Terms label spans only on literal matches. They carry no implication about
# a standard, the status of an option, or the extent of another document.
_CONCEPTS = tuple(
    (label, re.compile(expr, re.I))
    for label, expr in (
        ("基图", r"\b(?:base graphs?|BGs?\d*)\b|基图"),
        ("矩阵", r"\b(?:matrix|matrices)\b|矩阵"),
        ("复杂度", r"\bcomplexity\b|复杂度"),
        ("评估", r"\b(?:evalua\w*|benchmark\w*)\b|评估"),
        ("长度", r"\blengths?\b|长度"),
        ("数据速率", r"\bdata rates?\b|数据速率"),
        ("负载", r"\bpayloads?\b|负载"),
        ("时延", r"\blatency\b|时延"),
        ("功耗", r"\bpower consumption\b|功耗"),
        ("样本", r"\bsamples?\b|样本"),
        ("费用", r"\b(?:costs?|expenses?)\b|费用|成本"),
        ("预算", r"\bbudget\b|预算"),
        ("报销", r"\breimbursement\b|报销"),
        ("生效日期", r"effective date|生效日期"),
        ("审批", r"\bapprov(?:ed|al)\b|审批"),
        ("风险", r"\brisks?\b|风险"),
        ("隐私", r"\bprivacy\b|隐私"),
    )
)


@dataclass(frozen=True, slots=True)
class Item:
    kind: Category
    body: Unit
    anchors: tuple[Unit, ...] = ()
    qualifiers: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    direct: bool = False
    signal: bool = False
    details: tuple[Unit, ...] = ()

    def positions(self) -> tuple[int, ...]:
        return tuple(dict.fromkeys(u.pos for u in (*self.anchors, self.body, *self.details)))


@dataclass(frozen=True, slots=True)
class Selection:
    label: str
    identity: Unit | None
    matched: int
    items: tuple[Item, ...]
    counts: dict[Category, int]
    scanned: int
    excluded: Unit | None = None


def _compound_match(body: str, term: str) -> bool:
    """Distinguish part of one Chinese compound from an accidental join.

    Accept a literal inside one token or an entire contiguous token sequence.
    Only the small set of selected, authored lines needs this check. It does
    not change retrieval, source positions or the ordering of candidates.
    """
    from citeweave.retrieval import tokenize

    for run in re.findall(r"[\u3400-\u9fff]+", body):
        if term not in run:
            continue
        if term == run:
            return True
        words = tokenize(run)
        if any(term in word for word in words):
            return True
        if "".join(words) != run:
            continue
        boundaries = {0}
        end = 0
        for word in words:
            end += len(word)
            boundaries.add(end)
        if any(m.start() in boundaries and m.end() in boundaries for m in re.finditer(re.escape(term), run)):
            return True
    return False


def topic_labels(text: str, *, check_compounds: bool = False) -> tuple[str, ...]:
    acronyms = [
        x for x in _ID.findall(text) if x not in _EXCLUDE_IDS and not re.fullmatch(r"(?:BGs?|[A-Z]\d{5,})", x)
    ]
    nums = [re.sub(r"\s+", " ", m[0]) for m in _NUM.finditer(text)]
    if check_compounds:
        concepts = [
            k
            for k, expr in _CONCEPTS
            if any(m[0].isascii() or _compound_match(text, m[0]) for m in expr.finditer(text))
        ]
    else:
        concepts = [k for k, expr in _CONCEPTS if expr.search(text)]
    return tuple(dict.fromkeys([*acronyms[:3], *concepts[:3], *nums[:2]]))[:6]


def labelled_statement(i: Item) -> bool:
    """A whole, explicitly typed line that fits the size of a short reading aid."""
    text = i.body.text.strip()
    if (
        not i.signal
        or i.details
        or "清单未完整解析" in i.qualifiers
        or len(text) > 240
        or "\n" in text
        or not re.search(r"[。！？.?!]$", text)
        or text.endswith(("...", "…."))
    ):
        return False
    marker = _MARK.match(text)
    return bool(marker and marker.lastgroup == i.kind and text[marker.end() :].strip())


def _status(text: str) -> tuple[str, ...]:
    return tuple(
        label
        for label, rx in (("待定", _OPEN), ("研究", _STUDY), ("条件", _CONDITION), ("否定", _NEGATIVE))
        if rx.search(text)
    )


def _words(t: str) -> set[str]:
    result = set()
    for w in _TOKENS.findall(t.casefold()):
        if w in _IGNORE:
            continue
        if w[0].isascii():
            result.add(w)
        else:
            result.update(w[i : i + 2] for i in range(len(w) - 1))
    return result


def identity(doc: Document) -> tuple[str, Unit | None]:
    """Meeting ID must be present in a title, never inferred from an archive URL."""
    s = doc.source
    if s.kind == "MEETING_RECORD":
        for u in doc.units[:24]:
            if not u.eligible or u.table or len(u.text) > 150 or not _TITLE.search(u.text):
                continue
            matches = list(_TITLE_NUMBER.finditer(u.text))
            if len(matches) == 1:
                number = matches[0][1] or matches[0][2]
                draft = "草案" if re.search(r"\bdraft\b|草案|初稿", u.text, re.I) else ""
                return f"第 {number} 次会议 · 报告{draft}", u
    if s.publisher and s.kind in ("VENDOR_CONTRIBUTION", "RESEARCH_PROPOSAL"):
        return s.publisher, None
    return s.filename, None


def _membership(doc: Document, focus: ReadingFocus, units: tuple[Unit, ...]):
    """An authored topic covers its section only, until a heading of equal/higher level."""
    rx = pattern(focus.terms)
    direct = {x.pos for x in units if x.eligible and rx.search(x.text)}
    # Prefer a complete heading over another subject with an overlapping name.
    # Literal hits remain visible in the search count.
    exact = {u.pos for u in units if u.level and u.pos in direct and rx.fullmatch(u.text.strip())}
    sections = {}
    level = 0
    active = None
    for u in units:
        if u.level:
            if u.level <= level:
                active = None
            if u.pos in (exact or direct):
                active = u
                level = u.level
        if active:
            sections[u.pos] = active
    # A contribution can carry its subject in the document title, with
    # individual proposals written in different vocabulary. Require evidence
    # from the body for that match, with no filename or publisher fallback.
    title = None
    if doc.source.kind in ("VENDOR_CONTRIBUTION", "RESEARCH_PROPOSAL"):
        title = next(
            (
                u
                for u in doc.units[:12]
                if u.pos in direct
                and not u.table
                and len(u.text.strip()) < 135
                and re.match(r"(?i)^\s*(?:title|subject|标题|题目)\s*[:：]", u.text)
            ),
            None,
        )
    return direct, sections, title


def _after(doc: Document, u: Unit) -> Unit | None:
    # A detached label can govern only the next contiguous readable paragraph.
    # Blank spacers are ambiguous, never jump through them to find a claim.
    if u.pos + 1 >= len(doc.units):
        return None
    nxt = doc.units[u.pos + 1]
    if nxt.boundary or nxt.level or nxt.table or not nxt.eligible or nxt.section != u.section:
        return None
    text = nxt.text.strip()
    if _MARK.match(text) or _REFERENCES.match(text) or len(text) < 12:
        return None
    return nxt


_FORWARD = re.compile(r"\bfollowing\b|\bas follows\b|\bbelow\b|如下|下列|以下|详见下文|[:：]\s*$", re.I)
_NOTE = re.compile(r"^(?:notes?\b|exceptions?\b|备注|说明|注[：:]|例外|但[是，、：:]|除外)", re.I)
_LIST_PREFIX = re.compile(
    r"^(?:[-•‣*]\s+|\(?\d{1,3}[).、]\s*|[A-Za-z][.)]\s+|[一二三四五六七八九十]+、|选项\s*\w+|(?:option|alternative)\s+\w+)",
    re.I,
)


def _inside(parent: Unit, row: Unit) -> bool:
    text = row.text.strip()
    return bool(
        row.eligible
        and text
        and not row.boundary
        and not row.level
        and not row.table
        and row.section == parent.section
        and not _MARK.match(text)
        and not _REFERENCES.match(text)
    )


def _declaration_only(doc: Document, item: Unit) -> bool:
    """Avoid a proposal lead-in displacing an actual proposed action."""
    if not _FORWARD.search(item.text) or item.pos + 1 >= len(doc.units):
        return False
    nxt = doc.units[item.pos + 1]
    if not nxt.eligible or nxt.section != item.section or not _MARK.match(nxt.text.strip()):
        return False
    return not topic_labels(item.text) and not re.search(r"[。！？]|[.!?]\s+\w", item.text)


def _details(doc: Document, item: Item) -> Item:
    """Retain a closed, authored run, or a single dependent clause and notes.

    Never expand past a new declaration, paper, unreadable object or section.
    If a group cannot fit intact, explicitly report the missing detail.
    """
    if item.kind not in ("decision", "proposal", "summary", "finding", "observation") or not item.signal:
        return item
    parent = item.body
    wants_more = bool(_FORWARD.search(parent.text))
    rows = doc.units[parent.pos + 1 : parent.pos + 14]
    first = rows[0] if rows else None
    group = []
    incomplete = False
    if (
        first
        and _inside(parent, first)
        and first.numbering is not None
        and parent.numbering != first.numbering
        and (wants_more or not re.search(r"[。.!?？！]\s*$", parent.text))
    ):
        sequence, level = first.numbering
        for row in rows:
            if not row.numbering or row.numbering[0] != sequence or row.numbering[1] < level:
                break
            if not _inside(parent, row):
                incomplete = not row.eligible or row.boundary
                break
            group.append(row)
    elif wants_more and first and _inside(parent, first):
        # For unauthored text keep the direct answer with explicit notes and
        # sibling list markers only. A prose neighbour is not a list member.
        explicit = _LIST_PREFIX.match(first.text.strip())
        group.append(first)
        for row in rows[1:]:
            if not _inside(parent, row):
                break
            if not (_NOTE.match(row.text.strip()) or explicit and _LIST_PREFIX.match(row.text.strip())):
                break
            group.append(row)
    elif wants_more:
        incomplete = True
    if not group and not incomplete:
        return item
    if len(group) > 12 or sum(len(x.text) for x in group) > 1800 or incomplete:
        return replace(item, qualifiers=(*item.qualifiers, "清单未完整解析"))
    combined = "\n".join(x.text for x in group)
    tags = list(item.qualifiers)
    for q in _status(combined):
        if q == "待定":
            q = "含待定项"
        if q not in tags:
            tags.append(q)
    return replace(item, details=tuple(group), qualifiers=tuple(tags))


def _scope_of_note(doc: Document, line: Unit) -> tuple[Unit, ...]:
    """For a short caveat in a list, include the list introduction if provable."""
    if not line.numbering:
        return ()
    i = line.pos - 1
    while (
        i >= max(0, line.pos - 12)
        and (numbering := doc.units[i].numbering)
        and numbering[0] == line.numbering[0]
    ):
        if not _inside(line, doc.units[i]):
            return ()
        i -= 1
    if i < 0:
        return ()
    intro = doc.units[i]
    return (intro,) if _inside(line, intro) and _FORWARD.search(intro.text) else ()


def candidates(doc: Document, focus: ReadingFocus):
    return _collect(doc, focus, doc.units)


def section_units(doc: Document, head: Unit) -> tuple[Unit, ...]:
    stop = head.pos + 1
    while stop < len(doc.units):
        u = doc.units[stop]
        if u.level and u.level <= head.level:
            break
        stop += 1
    return doc.units[head.pos : stop]


def chapter_candidates(doc: Document, focus: ReadingFocus, head: Unit) -> list[Item]:
    """Limit classification to an exact heading without rebasing any source position.

    The caller keeps only entries with this heading as their first anchor. A
    detached label cannot consume a heading, and an equal or shallower heading
    ends its authority. The complete document still supplies neighbours, attached
    conditions, list numbering and tables. No global hit count escapes this view.
    """
    rx = pattern(focus.terms)
    if not (
        doc.source.kind == "MEETING_RECORD"
        and head.eligible
        and head.level
        and not head.table
        and not head.boundary
        and 0 <= head.pos < len(doc.units)
        and doc.units[head.pos] is head
        and rx.fullmatch(head.text.strip())
        and rx.search(head.text)
    ):
        return candidates(doc, focus)[0]
    return _collect(doc, focus, section_units(doc, head))[0]


def _collect(doc: Document, focus: ReadingFocus, units: tuple[Unit, ...]):
    direct, sections, title = _membership(doc, focus, units)
    scoped = bool(focus.terms)
    if scoped and not direct:
        return [], 0
    vendor = doc.source.kind in ("VENDOR_CONTRIBUTION", "RESEARCH_PROPOSAL")
    result = []
    consumed = set()
    # A named assignment can be complete in six Chinese characters.
    minimum = 5 if focus.target in {"assignments", "deadline"} else 8
    for line in units:
        txt = line.text.strip()
        if not line.eligible or not txt or line.pos in consumed or line.table or _REFERENCES.match(txt):
            continue
        pos = line.pos
        tag = _MARK.match(txt)
        anchors = []
        body = line
        kind: Category = "mention"
        if tag:
            if tag.lastgroup not in _CUES:
                raise ValueError("reading_marker_unknown")
            kind = cast(Category, tag.lastgroup)
            if not txt[tag.end() :].strip():
                next_line = _after(doc, line)
                if not next_line:
                    continue
                anchors.append(line)
                body = next_line
                consumed.add(body.pos)
        elif line.level:
            continue
        elif _OPEN.search(txt):
            kind = "open"
        elif _PROPOSE.search(txt):
            kind = "proposal"
        if kind == "proposal" and _declaration_only(doc, body):
            continue
        if vendor and kind == "decision":
            continue
        actual = body.text.strip()
        direct_hit = body.pos in direct or pos in direct
        section = sections.get(pos)
        if scoped and sections and not section and not title:
            continue
        if scoped and not (direct_hit or section or title):
            continue
        if section:
            anchors.insert(0, section)
        elif title and not direct_hit:
            anchors.insert(0, title)
        elif body.section is not None and body.section != body.pos and doc.units[body.section].eligible:
            anchors.insert(0, doc.units[body.section])
        if kind == "mention" and (
            len(actual) < (minimum if direct_hit or focus.target else 30) or len(actual) > 820
        ):
            continue
        if kind == "open" and len(actual) < 48 and pos > 0:
            anchors.extend(_scope_of_note(doc, body))
            prior = doc.units[pos - 1]
            if (
                prior.eligible
                and not prior.table
                and not prior.level
                and prior.section == body.section
                and len(prior.text.strip()) >= 12
                and not _REFERENCES.match(prior.text.strip())
            ):
                anchors.append(prior)
        qualifiers = _status(actual)
        if focus.target and unapproved(actual):
            kind = "unapproved"
        elif kind == "decision" and ("待定" in qualifiers or _PROPOSE.search(actual)):
            kind = "open" if "待定" in qualifiers else "proposal"
        if kind == "mention" and not direct_hit and not section and scoped:
            continue
        if len(actual) < minimum:
            continue
        # A terse open note can refer to the immediately preceding option.
        subject = (
            anchors[-1].text + " "
            if kind == "open" and anchors and not anchors[-1].level and anchors[-1].pos == pos - 1
            else ""
        ) + actual
        topics = topic_labels(subject) if kind != "mention" or direct_hit else ()
        result.append(
            Item(kind, body, tuple(dict.fromkeys(anchors)), qualifiers, topics, direct_hit, bool(tag))
        )
    return result, len(direct)


def _diverse(choices: list[Item], cap: int) -> list[Item]:
    """Take one representative per section before repeating. Deduplicate statements
    without collapsing distinct qualifications or swapping sources.
    """
    if len(choices) <= cap:
        return choices
    tokens = [_words(p.body.text) for p in choices]
    frequencies = Counter(w for row in tokens for w in row)
    coverage: set[str] = set()
    chosen = []
    seen = set()
    representation: Counter[int | None] = Counter()
    for _ in range(cap):

        def key(i: int):
            p = choices[i]
            terms = tokens[i]
            gain = sum((log(1 + frequencies[t]) for t in sorted(terms - coverage)), 0.0)
            return (
                p.direct,
                -representation[p.body.section],
                p.signal,
                bool(p.topics),
                gain / (1 + len(terms)) ** 0.5,
                -p.body.pos,
            )

        i = max((j for j in range(len(choices)) if j not in seen), key=key)
        selected = choices[i]
        chosen.append(selected)
        coverage.update(tokens[i])
        representation[selected.body.section] += 1
        seen.add(i)
    return chosen


def _across_sections(
    doc: Document, areas: tuple[Area, ...], groups: dict[str, list[Item]]
) -> tuple[Item, ...]:
    """Locate representative authored statements from different sections.

    A document's own abstract remains first. Do not summarize an unresolved
    marker as a decision. Reserve space for an outstanding question.
    """
    meeting = doc.source.kind == "MEETING_RECORD"
    order = (
        ("decision", "finding", "observation", "proposal", "mention")
        if meeting
        else ("finding", "decision", "observation", "proposal", "mention")
    )
    selected: list[Item] = []
    if groups.get("summary"):
        selected.append(_details(doc, groups["summary"][0]))
    seen = {x.body.pos for x in selected}
    # Mix the largest child of a long chapter with independent sections.
    roots = {s.heading.pos for s in areas}
    targets = sorted(areas, key=lambda s: (-s.body, s.heading.pos))
    parents = {a.parent for a in areas if a.parent in roots}
    for area in targets:
        if len(selected) >= 4 or area.heading.pos in parents:
            continue
        for k in order:
            rows = [i for i in groups.get(k, ()) if i.body.pos not in seen and area.contains(i.body.pos)]
            if not rows or k == "mention" and meeting:
                continue
            options = [_details(doc, i) for i in rows]
            ready = [i for i in options if "清单未完整解析" not in i.qualifiers]
            if not ready:
                continue
            # A whole-document lead should stand on its own. Prefer an
            # authored single statement over a long, dependent checklist.
            # Keep the latter intact when no such statement exists.
            standalone = [
                i
                for i in ready
                if not i.details
                and not i.body.numbering
                and not re.search(
                    r"\b(?:above|below|following|follows|figure|table|annex|previous|these|those|same as|further details|[a-z]+\d+-\d{5,})\b|如上|下表|参见|如下|上述|下述",
                    i.body.text,
                    re.I,
                )
            ]
            chosen = _diverse(standalone or ready, 1)[0]
            selected.append(chosen)
            seen.add(chosen.body.pos)
            break
    if groups.get("open"):
        covered = {x for entry in selected for x in entry.positions()}
        explicit = [
            i
            for i in groups["open"]
            if i.body.pos not in covered and not i.body.numbering and len(i.body.text.strip()) >= 30
        ]
        if explicit:
            selected.extend(_diverse(explicit, 1))
    return tuple(selected)


def _passages(
    doc: Document, focus: ReadingFocus, groups: dict[str, list[Item]], areas: tuple[Area, ...]
) -> tuple[Item, ...]:
    """Find evidence inside a chapter before comparing or ranking passages.

    Only candidates which passed the ordinary source and language safeguards
    enter here. The order is the author's order inside a section. A
    follow-up about a measurement needs evidence of that measurement.
    """
    assert focus.target is not None
    rows = sorted(
        (p for k, values in groups.items() for p in values if not focus.category or k == focus.category),
        key=lambda p: p.body.pos,
    )
    if focus.purpose == "compare" and not focus.terms and not focus.category and focus.target == "passage":
        # A filename printed at the start is an identity, not a finding.
        # Prefer scoped prose when the other source uses different headings.
        title = re.sub(r"[.](?:docx|pdf)$", "", doc.source.filename, flags=re.I).strip()
        rows = [p for p in rows if p.body.text.strip() != title]
        rows.sort(key=lambda p: p.body.section is None)
    taken: list[Item] = []
    covered: set[int] = set()

    def add(p: Item):
        if p.body.pos not in covered:
            full = _details(doc, p)
            covered.update(full.positions())
            taken.append(full)

    if focus.target == "study":
        seen: set[int] = set()
        for p in rows:
            role = section_role(doc.heading(p.body))
            if role is not None and role not in seen:
                add(p)
                seen.add(role)
        for p in rows:
            if p.body.pos not in covered and caution(p.body.text):
                add(p)
                break
        return tuple(taken)
    if (
        focus.purpose == "overview"
        and not focus.terms
        and not focus.category
        and focus.target == "passage"
        and areas
    ):
        for p in groups.get("summary", [])[:1]:
            add(p)
        for a in sorted(areas, key=lambda a: a.heading.pos):
            if len(taken) >= 4:
                break
            if any(a.contains(p.body.pos) for p in taken):
                continue
            area_rows = [p for p in rows if a.contains(p.body.pos) and p.kind != "open"]
            lead = subject(a.heading.text)
            first = next(
                (
                    p
                    for p in area_rows
                    if doc.source.format == "PDF" and len(lead) >= 2 and lead in p.body.text
                ),
                area_rows[0] if area_rows else None,
            )
            if first:
                add(first)
        for p in groups.get("open", []):
            if len(taken) >= 6:
                break
            if len([t for t in taken if t.kind == "open"]) >= 2:
                break
            add(p)
        if taken:
            return tuple(taken)
    if focus.amount_terms:
        # Require evidence of each requested charge or its explicit status.
        # Preserve adjacent conditions and one independent anchor per role.
        for term in focus.amount_terms:
            for p in rows:
                if matching_ranges(p.body.text, (term,), ""):
                    add(p)
                    break
        return tuple(taken)
    if focus.target != "passage":
        measured = [p for p in rows if measurement(focus.target, p.body.text)]
        if not measured and focus.target in {"clock", "duration"} and focus.terms:
            # A focused proposal can still be pending. Surface that status
            # rather than turning a planned event into a numeric schedule.
            measured = [p for p in rows if p.kind == "open" and p.direct]
        rows = measured
    if focus.aspects:
        for facet in focus.aspects:
            eligible = [p for p in rows if facet in p.body.text]
            if eligible:
                add(eligible[0])
        return tuple(taken)
    if focus.purpose == "status" and not focus.terms and not focus.category:
        rows = [p for p in rows if p.kind != "mention"]
    if focus.purpose == "status" and not focus.category:
        for k in ("decision", "unapproved", "open", "proposal"):
            if groups.get(k) and groups[k][0] in rows:
                add(groups[k][0])
    # A hit in the body is preferable to another sentence under the title.
    # Among equal signals, keep document order and cover multiple sections.
    represented = {t.body.section for t in taken}
    for p in sorted(rows, key=lambda p: not p.direct):
        if len(taken) >= 4:
            break
        if p.body.section not in represented:
            add(p)
            represented.add(p.body.section)
    for p in rows:
        if len(taken) >= 5:
            break
        add(p)
    return tuple(taken)


def _alternative(item: Item, focus: ReadingFocus, question: str) -> bool:
    if not question or not item.details or "清单未完整解析" in item.qualifiers:
        return False
    # Consider only the immediate restatement of a complete rule.
    # A value mentioned in a sibling note cannot bridge missing evidence.
    rule = item.details[0].text
    bound = source_limit(rule)
    if not bound:
        return False
    test_value = ask(question, focus.refinements, rule, discovery=True)
    return test_value is not None and relation(test_value, bound) is not None


def select(
    doc: Document, focus: ReadingFocus, areas: tuple[Area, ...] = (), *, question: str = ""
) -> Selection:
    label, identity_line = identity(doc)
    if focus.purpose == "clarify":
        return Selection(label, identity_line, 0, (), {}, 0)
    possible, hits = candidates(doc, focus)
    groups = defaultdict(list)
    alternatives: list[Item] = []
    allow_related = bool(
        question
        and focus.purpose == "find"
        and not focus.category
        and not focus.target
        and focus.origin in {"continued", "returned"}
    )
    used = set()
    for item in possible:
        if focus.refinements:
            item = _details(doc, item)
            context = "\n".join(line.text for line in (item.body, *item.details))
            if not all(clause_matches(facet, context) for facet in focus.refinements):
                if allow_related and _alternative(item, focus, question):
                    alternatives.append(item)
                continue
        # A repeated lead can introduce two different conditions in adjacent
        # sections. Only suppress duplicates within the same declared scope.
        value = re.sub(r"\s+", " ", item.body.text.strip()).casefold()
        key = (
            item.kind,
            value,
            item.body.section,
            item.body.pos if _FORWARD.search(item.body.text) else None,
        )
        if key not in used:
            groups[item.kind].append(item)
            used.add(key)
    if not groups and len(alternatives) == 1:
        alternative = alternatives[0]
        groups[alternative.kind].append(alternative)
    vendor = doc.source.kind in ("VENDOR_CONTRIBUTION", "RESEARCH_PROPOSAL")
    if focus.target:
        chosen = _passages(doc, focus, groups, areas)
        counts = {k: len(v) for k, v in groups.items() if v}
        if (
            chosen
            and chosen[0].kind == "mention"
            and (linked := companion(doc, focus, question, chosen[0].body))
        ):
            title, body, *more = linked
            support = Item("mention", body, (title,), (*_status(body.text), RELATED), details=tuple(more))
            positions = set(support.positions())
            if body.pos not in {p.body.pos for p in possible}:
                counts["mention"] = counts.get("mention", 0) + 1
            # Keep the ordinary lead. Do not count an already selected
            # passage twice or let it be truncated by the display limit.
            chosen = tuple(p for p in chosen if p.body.pos not in positions) + (support,)
        excluded = None
        if not chosen and focus.amount_terms and focus.purpose == "find":
            excluded = next(
                (
                    p.body
                    for p in possible
                    if p.direct
                    and p.body != identity_line
                    and measurement("money", p.body.text)
                    and not matching_ranges(p.body.text, focus.amount_terms, "")
                ),
                None,
            )
        return Selection(label, identity_line, hits, chosen, counts, sum(counts.values()), excluded)
    if areas and not vendor and not focus.category and not focus.terms and focus.purpose == "overview":
        mapped = _across_sections(doc, areas, groups)
        if len(mapped) >= 2:
            counts = {k: len(v) for k, v in groups.items() if v}
            return Selection(label, identity_line, hits, mapped, counts, sum(counts.values()))
    order: tuple[str, ...] = (
        ("proposal", "observation", "open", "finding", "summary", "mention")
        if vendor
        else ("decision", "open", "unapproved", "finding", "summary", "observation", "proposal", "mention")
    )
    if focus.purpose == "overview" and not focus.terms and not vendor:
        order = ("summary", "finding", "decision", "open", "observation", "proposal", "mention")
    if focus.purpose == "find" and not focus.refinements:
        order = (
            ("mention", "decision", "open", "finding", "summary", "observation", "proposal")
            if not vendor
            else ("proposal", "mention", "observation", "open", "finding", "summary")
        )
    if focus.category:
        order = (focus.category,)
    take: list[Item] = []
    # Allocate by kind, then by authored section. An isolated status label
    # cannot consume every slot. Keep the comparison legible per document.
    slots = 5 if focus.purpose == "compare" else 6
    for kind in order:
        if not groups[kind] or len(take) >= slots:
            continue
        if kind == "mention" and take and (len(take) >= 3 or focus.purpose == "status"):
            continue
        if focus.refinements and take and kind == "mention":
            continue
        cap = slots if focus.category else 3 if kind in ("decision", "proposal") else 2
        if kind == "mention" and not take:
            cap = 4
        take.extend(_diverse(groups[kind], min(slots - len(take), cap)))
    counts = {k: len(v) for k, v in groups.items() if v}
    return Selection(
        label,
        identity_line,
        hits,
        tuple(take) if focus.refinements else tuple(_details(doc, i) for i in take),
        counts,
        sum(counts.values()),
    )
