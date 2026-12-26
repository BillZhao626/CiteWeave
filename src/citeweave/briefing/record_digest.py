"""Short, reproducible answers over checked rows of an authored meeting record.

No new retrieval or inference of effective rules. A comparison requires two
verified series titles. A shared axis by itself proves neither a change nor the
equivalence of named variants. Omit any unsupported relation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .contract import Excerpt, ReadClaim, Reading, ReadPoint, RecordDigest, RecordFinding
from .focus import _DIRECTIONS
from .proceedings import _ORDER, mentions
from .record_notes import roster_labels
from .record_view import Fact, _keys, _sequence

_MIXED = re.compile(r"共识|明确|哪些.{0,6}(?:没定|未定|还有争议|确定)|待定|未决|讨论中|悬而未决|没敲定")
_NUMBER = re.compile(
    r"(?P<series>[\w -]{2,80}?)\s*(?:#|第)\s*(?P<n>[1-9]\d{0,4})(?![\dA-Za-z])(?:\s*[次届])?"
)
_BASELINE = re.compile(r"([a-zA-Z0-9][a-zA-Z0-9+ /.-]{1,48})\s*\(baseline\)", re.I)
_CHOICES = re.compile(
    r"\bcan choose one or more (?:of the |of these )?(?:candidates|options|alternatives)\b", re.I
)
_CONSIDER = re.compile(r"\bagreed to (?:at least )?consider\s+", re.I)
_COUNT = re.compile(r"(?<![\d.])(\d{1,6})\s*(?:~|–|to|至|～|-)\s*(\d{1,6})\s*([A-Za-z]{1,10})\b", re.I)
_STRICT = re.compile(r"\b(?:larger|more|greater) than\s+(\d{1,6})\s*([A-Za-z]{1,10})\b", re.I)
_UNSET = re.compile(r"(?:FFS|For further study)\s*:\s*(?:the\s+)?value of ([A-Za-z]\w{0,14})[ .]?", re.I)
_OPTION = re.compile(r"\s*Option ([A-Za-z0-9_.-]{1,16})\s*(?:\([^()]*\))?\s*:", re.I)
_NEG = re.compile(r"\b(?:not|no|unless|if|subject to|except|would|might|only if|cannot)\b", re.I)


@dataclass(frozen=True, slots=True)
class Row:
    number: int | None
    fact: Fact
    claim: ReadClaim

    @property
    def p(self) -> ReadPoint:
        return self.fact.point

    @property
    def key(self) -> str:
        return self.p.labels[-1 - len(self.p.continuation)]

    @property
    def scope(self) -> str:
        return f"第 {self.number} 次会议" if self.number else "报告"


def _ordinal(b: Reading, text: dict[str, str]) -> dict[int, int]:
    verified = {}
    same = set()
    for i, document in enumerate(b.documents):
        title = text.get(document.source.identity or "", "")
        matches = list(_NUMBER.finditer(title))
        if len(matches) != 1:
            return {}
        m = matches[0]
        same.add(" ".join(m["series"].casefold().split()))
        verified[i] = int(m["n"])
    if len(same) != 1 or len(set(verified.values())) != len(verified):
        return {}
    return verified


def _rows(b: Reading, text: dict[str, str]) -> list[Row]:
    ids = _ordinal(b, text)
    output = []
    for i in _sequence(b, text):
        for p in b.documents[i].points:
            c = next((c for c in b.claims if c.labels == p.labels), None)
            if c is not None:
                group = p.labels[-1 - len(p.continuation) :]
                output.append(
                    Row(ids.get(i), Fact(i, p, text[group[0]], "\n".join(text[k] for k in group)), c)
                )
    return output


def _measure(v: str, unit: str) -> str:
    u = "比特" if unit.lower() in {"bit", "bits"} else unit
    return f"{v} {u}"


def _bounds(row: Row) -> tuple[int, int, str] | None:
    spans = list(dict.fromkeys(_COUNT.findall(row.fact.body)))
    if len(spans) != 1:
        return None
    first, last, unit = spans[0]
    lo, hi = int(first), int(last)
    return (lo, hi, unit) if lo <= hi else None


def _separate(earlier: list[Row], later: Row, subject: str) -> tuple[str, tuple[str, ...]] | None:
    """Do not equate a broad subject and a named subtype in a disjoint range."""
    interval = _bounds(later)
    if not interval:
        return None
    low, high, unit = interval
    pairs = []
    for other in earlier:
        if other.fact.role not in {"后续不再推进", "研究计划"} or not mentions(subject, other.fact.body):
            continue
        values = _STRICT.findall(other.fact.body)
        if len(values) != 1:
            continue
        start, scale = values[0]
        if high <= int(start) and unit.lower() == scale.lower():
            pairs.append((other, int(start)))
    if not pairs or len({v for _, v in pairs}) != 1:
        return None
    first = pairs[0]
    return (
        f"{first[0].scope}关于 {subject} 的研究计划涉及大于 {_measure(str(first[1]), unit)}的范围。"
        f"{later.scope}的这项评估针对 {_measure(f'{low} 至 {high}', unit)}。"
        "适用范围不同，不能据此推断原计划已改变。",
        tuple(x.key for x, _ in pairs[:4]) + (later.key,),
    )


def _roster(row: Row, previous: list[Row], text: dict[str, str]) -> list[RecordFinding]:
    options = roster_labels(row.p, text)
    if not options:
        return []
    results = []
    match = next(((term, k) for term in row.p.matches for k in options if mentions(term, text[k])), None)
    baseline = [(k, m[1].strip()) for k in options if (m := _BASELINE.fullmatch(text[k].strip()))]
    choice = next(
        (
            k
            for k in row.p.continuation[row.p.continuation.index(options[-1]) + 1 :]
            if _CHOICES.search(text[k]) and not _NEG.search(text[k])
        ),
        None,
    )
    name = match[0] if match else row.claim.axis or "评估安排"
    keys = [row.key]
    message = ""
    earlier = None
    if match and (measure := _bounds(row)):
        lo, hi, unit = measure
        entity = next((key.split(" · ")[0] for key in _keys(row.fact) if " · " in key), "")
        scope = f" {entity} " if entity else ""
        message = f"在 {_measure(f'{lo} 至 {hi}', unit)}{scope}的评估中，"
    if len(baseline) == 1:
        k, original = baseline[0]
        earlier = next(
            (
                x
                for x in previous
                if x.fact.role == "阶段记录"
                and x.claim.axis == row.claim.axis
                and _bounds(x) == _bounds(row)
                and _bounds(row)
                and row.claim.axis in _keys(x.fact)
                and row.claim.axis in _keys(row.fact)
                and re.search(_CONSIDER.pattern + re.escape(original) + r"(?!\w)", x.fact.body, re.I)
                and not _NEG.search(x.fact.body.split("consider", 1)[0])
            ),
            None,
        )
        if earlier:
            least = "至少" if re.search(r"\bat least consider\b", earlier.fact.body, re.I) else ""
            message = f"{earlier.scope}同意{least}考虑 {original}。"
            keys.insert(0, earlier.key)
        message += f"{row.scope}以 {original} 为基线，评估名单共 {len(options)} 项"
        keys.append(k)
    else:
        message += f"{row.scope}列出 {len(options)} 项供评估"
    if match and match[1] not in keys:
        message += f"，包括 {text[match[1]].strip()}"
        keys.append(match[1])
    message += "。"
    if choice:
        message += "可以选一项或多项进行比较。"
        keys.append(choice)
    results.append(
        RecordFinding(
            subject=name,
            text=message,
            anchors=tuple(keys),
            kind="pair" if earlier else "evaluation",
        )
    )
    if match and (boundary := _separate(previous, row, match[0])):
        results.append(
            RecordFinding(subject="适用范围", text=boundary[0], anchors=boundary[1], kind="boundary")
        )
    return results


def _supported(row: Row, previous: list[Row], text: dict[str, str]) -> RecordFinding | None:
    # This describes the status of the exception. Its complete conditional
    # wording is displayed in the source row, without inventing a new rule.
    fields = row.p.continuation
    axis = row.claim.axis
    if not axis or axis not in _keys(row.fact):
        return None
    exception = next(
        (
            k
            for k in fields
            if re.search(r"\bmandatory\b.*\bexcept\b.*\boptional\b", text[k], re.I)
            and not re.search(r"\bnot mandatory\b", text[k], re.I)
        ),
        None,
    )
    decision = next(
        (
            k
            for k in fields
            if re.search(
                r"\bwhether (?:any )?additional exceptions?\b.{0,60}\bis up to\b.+\bdecision\b", text[k], re.I
            )
        ),
        None,
    )
    if not exception or not decision:
        return None
    prefix = ""
    keys = []
    earlier = next(
        (
            x
            for x in previous
            if x.fact.role == "待定"
            and x.claim.axis == axis
            and axis in _keys(x.fact)
            and re.search(r"\bapplication conditions?\b", x.fact.body, re.I)
        ),
        None,
    )
    if earlier:
        prefix = f"{earlier.scope}将适用条件列为待定。"
        keys.append(earlier.key)
    keys.extend((row.key, exception, decision))
    subject = next(
        (
            k
            for k in _keys(row.fact)
            if k not in _DIRECTIONS and " · " not in k and mentions(k, text[exception])
        ),
        "",
    )
    qualification = f"对 {subject} " if subject else ""
    owner = "需另行决定"
    if row.p.note:
        who = re.search(r"由([^，。；]{2,30})决定[。.]?$", row.p.note.text)
        if who and "是否" in row.p.note.text:
            owner = f"由{who[1]}决定"
    return RecordFinding(
        subject=axis,
        kind="pair" if earlier else "support",
        anchors=tuple(keys),
        text=prefix + f"{row.scope}{qualification}给出带例外的支持意见，是否还要增加例外{owner}。",
    )


def _pending(row: Row, text: dict[str, str]) -> RecordFinding | None:
    body = row.fact.body
    axis = row.claim.axis
    if not axis or axis not in _keys(row.fact):
        return None
    values = [(k, m[1]) for k in row.p.continuation if (m := _UNSET.fullmatch(text[k].strip()))]
    options = [(k, m[1]) for k in row.p.continuation if (m := _OPTION.match(text[k]))]
    if len(values) != 1:
        return None
    label, name = values[0]
    if (
        len(options) == 1
        and re.search(r"\bsupport the following option\b", body, re.I)
        and not _NEG.search(body)
    ):
        key, option = options[0]
        qualifier = f"支持选项 {option}"
        if row.p.note and (
            scope := re.match(
                r"支持([^，。；（]{1,30})选项\s*" + re.escape(option) + r"(?=[（，。])", row.p.note.text
            )
        ):
            if axis in scope[1]:
                qualifier = f"支持{scope[1]}选项 {option}"
        return RecordFinding(
            subject=axis,
            kind="open",
            anchors=(row.key, key, label),
            text=f"{row.scope}{qualifier}，但 {name} 的取值仍未确定。",
        )
    return RecordFinding(
        subject=axis, kind="open", anchors=(row.key, label), text=f"{row.scope}将 {name} 的取值列为待定。"
    )


def digest(b: Reading, excerpts: tuple[Excerpt, ...]) -> RecordDigest | None:
    if b.focus.target != "proceedings" or not b.claims:
        return None
    text = {e.label: e.text for e in excerpts}
    question = b.request.question
    comparison = len(b.documents) > 1
    if comparison and not _ordinal(b, text):
        return None
    rows = _rows(b, text)
    if any(len("、".join(row.p.matches)) > 96 or len(row.claim.axis or "") > 96 for row in rows):
        return None
    summary = []
    title_terms = {m for x in rows if x.fact.role == "题录" for m in x.p.matches}
    if b.focus.report_view and title_terms:
        for row in rows:
            common = tuple(t for t in row.p.matches if t in title_terms)
            if (
                common
                and row.p.note
                and row.fact.role in {"阶段记录", "请求指导", "研究计划", "后续不再推进"}
            ):
                summary.append(
                    RecordFinding(
                        subject="、".join(common),
                        text=f"{row.scope} · {row.fact.role}　{row.p.note.text}",
                        anchors=(row.key,),
                        kind="support",
                    )
                )
    for row in rows:
        previous = [other for other in rows if row.number and other.number and other.number < row.number]
        if row.fact.role == "评估候选":
            summary.extend(_roster(row, previous, text))
        if row.fact.role == "支持意见" and (change := _supported(row, previous, text)):
            summary.append(change)
        if row.fact.role == "含未决项" and (pending := _pending(row, text)):
            summary.append(pending)
        if row.fact.role == "题录" and row.p.matches:
            summary.append(
                RecordFinding(
                    subject="、".join(row.p.matches),
                    kind="boundary",
                    anchors=(row.key,),
                    text=(f"{row.scope}的本节中" if b.focus.report_view else "")
                    + "只定位到来稿题录，无法从标题确认会议结论。",
                )
            )
    if not summary:
        return None
    ordinary: dict[str, int] = {"pair": 0, "evaluation": 1, "boundary": 2, "support": 3, "open": 4}
    if _ORDER.search(question):
        mode = "authority"
    elif _MIXED.search(question):
        mode = "status"
        ordinary = {"open": 0, "support": 1, "pair": 2, "evaluation": 3, "boundary": 4}
    else:
        mode = "comparison" if comparison else "progress"
    if b.focus.report_view and comparison and title_terms:
        ordinary["support"] = -1
    findings = sorted(summary, key=lambda f: ordinary[f.kind])
    if any(len(item.subject) > 100 for item in findings) or len(findings) > 8:
        return None
    return RecordDigest(mode=mode, order=_sequence(b, text), findings=tuple(findings))
