"""Extract a submission's own argument from an already bound subject.

No meeting status is inferred here. A table of contents, an observation by
someone else, a repeated recap and a sibling proposal are different sources.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .focus import pattern
from .guide_decisions import Interval
from .guide_origins import _LIST, _WITHDRAWN
from .guide_positions import _positions
from .guide_scopes import Paper
from .guide_units import Paragraph, Pick, Rows, excerpt, sentences, words

# These grammars name relations, not the units, technologies or authors.
_LIMIT = re.compile(
    r"\b(?:(?:below|less than)\s+(\d{1,10})\s+([a-zA-Z]{1,16})|"
    # "x units and above" is a cut. "a–b units and above b units"
    # restates a set of ranges, not a second cut at b.
    r"(?<![-.−~–—])(\d{1,10})\s+([a-zA-Z]{1,16})\s+"
    r"(?:and above|or more|or higher)(?!\s*\d))\b",
    re.I,
)
_QUALIFIED = re.compile(
    r"\b(?:if|unless|until|except|without|never|not|only|instead|provided|replaced|obsolete|cannot)\b"
    r"|撤销|不应|不得|取消|仅限|除非|如果",
    re.I,
)
_CAUSE = re.compile(r"\b(?:due to|because|owing to|as a result of)\b|由于|因为", re.I)
_DECLARATION = re.compile(r"\bwe (?:propose|recommend) (?:to |that )|我们(?:提议|建议)", re.I)
_BREAK = re.compile(r"^(?:however|except|unless|only|but|provided that)\b|^(?:但是|除外|条件是)", re.I)


@dataclass(frozen=True)
class Argument:
    picks: tuple[Pick, ...]
    lead: str
    mode: str
    cut: str = ""
    upper: str = ""


def _reason(paper: Paper, pair: Rows, name: str, bound: str) -> Paragraph | None:
    """Require the complete preceding rationale, including opposing tradeoffs."""
    index = paper.rows.index(pair[0])
    if not index:
        return None
    prev = paper.rows[index - 1]
    if prev.heading or not pair[0].follows(prev) or prev.section != pair[0].section:
        return None
    if not (
        _CAUSE.search(prev.clean)
        and pattern((name,)).search(prev.clean)
        and bound in prev.clean
        and not _LIST.match(prev.clean)
    ):
        return None
    if any(paper.units[n].verbatim_only for n in prev.at):
        return None
    # Both recommendations must have an anchor beyond the topic and number.
    for item in pair:
        if not (_phrases(item.clean) & _phrases(prev.clean) - _phrases(bound)):
            return None
    return prev


def _method(item: Paragraph) -> str:
    """Only restate a simple, positive modal clause. Keep the author's noun phrase."""
    text = item.clean.rstrip(".")
    m = re.search(r"\bcan be (reused|adopted|retained|applied)$", text, re.I)
    if not m:
        return ""
    what = text[: m.start()].rstrip(" ,").rsplit(",", 1)[-1].strip()
    if not re.fullmatch(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){0,7}", what):
        return ""
    verb = {"reused": "复用", "adopted": "采用", "retained": "保留", "applied": "使用"}[m[1].casefold()]
    return verb + " " + re.sub("^an? ", "", what)


def _split(paper: Paper, rows: Rows, name: str, interval: Interval) -> Argument | None:
    """Two adjacent explicit proposals must meet at exactly one inclusive cut."""
    pairs = []
    for low, high in zip(rows, rows[1:], strict=False):
        if not high.follows(low) or low.section != high.section:
            continue
        limits = [_LIMIT.findall(x.clean) for x in (low, high)]
        if not all(len(a) == 1 for a in limits):
            continue
        left, right = limits[0][0][:2], limits[1][0][2:]
        if (
            not left[0]
            or left != right
            or left[1] != interval.unit
            or not interval.low < int(left[0]) <= interval.high
        ):
            continue
        if any(_QUALIFIED.search(x.clean) for x in (low, high)):
            return None
        pairs.append((low, high, " ".join(left)))
    if len(pairs) != 1:
        return None
    a, b, bound = pairs[0]
    notes = [
        excerpt("低于 " + bound, a, kind="proposal"),
        excerpt("从 " + bound + " 起，含分界值", b, kind="proposal"),
    ]
    if reason := _reason(paper, (a, b), name, bound):
        notes.append(excerpt("分界前的理由与取舍", reason, kind="observation"))
    lead = f"按 {bound} 分两档，分界值本身归入后一档。"
    lower, upper = _method(a), _method(b)
    if lower and upper:
        lead = f"建议低于 {bound} 时{lower}，从 {bound} 起（含）{upper}。"
    return Argument(tuple(notes), lead, "split", bound, upper)


def _phrases(t: str) -> set[tuple[str, ...]]:
    tokens = re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", t.casefold())
    kept = words(t)
    # One exact phrase such as "vary the fee" is a witness. Its
    # function word must be identical, not removed to bridge a gap.
    phrases: set[tuple[str, ...]] = {
        (a, b) for a, b in zip(tokens, tokens[1:], strict=False) if a in kept and b in kept
    }
    return phrases | {
        (a, mid, b)
        for a, mid, b in zip(tokens, tokens[1:], tokens[2:], strict=False)
        if a in kept and b in kept and mid in {"the", "a", "an", "of", "for", "to"}
    }


def _action(line: str) -> str:
    """Mirror a simple first-person recommendation. Keep its exact scope and purpose.

    Unknown clauses stay in the quoted sentence. Do not derive new names,
    thresholds or translations of technical terms.
    """
    match = _DECLARATION.search(line)
    fallback = "的原稿在下方标出了建议原句。"
    if not match or not match[0].endswith("to "):
        return fallback
    before = line[: match.start()].strip(" ,")
    after = line[match.end() :].rstrip(".")
    lead = ""
    if before:
        # An introduction may describe the problem. Other qualifiers
        # cannot safely be moved around the verb.
        context = re.fullmatch(r"(?:\w+, )?to address (?:the )?([\w -]+)", before, re.I)
        if not context:
            return fallback
        lead = f"针对 {context[1]}，"
    action, split, goal = after.partition(", for ")
    action_match = re.fullmatch(r"(\w+) (?:the )?([\w -]+)", action)
    if not action_match:
        return fallback
    verbs = {
        "optimize": "优化",
        "increase": "提高",
        "extend": "扩展",
        "improve": "改善",
        "reduce": "减少",
        "modify": "调整",
        "introduce": "引入",
        "replace": "替换",
        "use": "使用",
        "reuse": "复用",
    }
    verb = verbs.get(action_match[1].lower())
    if not verb:
        return fallback
    lead += f"建议{verb} {action_match[2]}"
    if split:
        if not goal or not re.fullmatch(r"\w+ing [\w -]+", goal):
            return fallback
        lead += f"，目的是 {goal}"
    return lead + "。"


def _statement(paper: Paper, name: str, detail: Paragraph) -> Argument | None:
    """Keep a full first-person sentence in its actual topic section.

    Require a shared content phrase in the attributed option, before the
    contributor list. No word score, time decay or neighbouring option.
    """
    ref = _phrases(detail.clean.split(" (", 1)[0])
    if not ref:
        return None
    headings = {r.start: r for r in paper.rows if r.heading and pattern((name,)).search(r.clean)}
    found = []
    for r in paper.rows:
        if r.heading or r.section not in headings or not _DECLARATION.search(r.text):
            continue
        if any(paper.units[n].verbatim_only for n in r.at):
            continue
        first = next(sentences(r.text), None)
        if not first:
            continue
        start, end, line = first
        if not (_DECLARATION.search(line) and line.endswith((".", "。")) and ref & _phrases(line)):
            continue
        if _QUALIFIED.search(line) or _BREAK.search(r.text[end:].strip()):
            continue
        found.append((headings[r.section], r, start, end))
    if len(found) != 1:
        return None
    heading, r, start, end = found[0]
    picks = [
        excerpt("提案所讨论的范围", heading, kind="identity"),
        excerpt("作者在正文中的建议和目的", r, start, end, kind="proposal"),
    ]
    line = " ".join(r.text[start:end].split())
    return Argument(tuple(picks), _action(line), "voice")


def argument(
    paper: Paper, name: str, *, interval: Interval | None, detail: Paragraph | None
) -> Argument | None:
    """Do not infer a boundary from a single example or unfold an open list."""
    if any(_WITHDRAWN.search(u.text) for u in paper.units):
        return None
    groups = [x.rows for x in _positions(paper) if x.key == name and x.proposal]
    if interval:
        result = _split(paper, tuple(x[0] for x in groups if len(x) == 1), name, interval)
        if result:
            return result
        return _statement(paper, name, detail) if detail else None
    if not groups or any(paper.units[i].verbatim_only for item in groups for row in item for i in row.at):
        return None
    # A genuine numbered sublist remains one proposal with all its children.
    if len(groups) == 1 and len(groups[0]) > 1:
        n = len(groups[0]) - 1
        return Argument(
            (Pick("整组建议及适用条件", groups[0], "proposal"),), f"给出了 {n} 项可考虑的改动。", "list"
        )
    if any(len(item) != 1 for item in groups):
        return None
    return Argument(
        tuple(excerpt("原稿中的建议", item[0], kind="proposal") for item in groups),
        f"有 {len(groups)} 项明确建议。",
        "numbered",
    )
