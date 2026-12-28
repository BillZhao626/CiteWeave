"""A short first answer from one existing, verifiable point.

These projections cannot open another document or promote a suggestion
to an agreement. Failure leaves the full comparison available.
"""

from __future__ import annotations

import re

from .focus import pattern
from .guide_decisions import _CONFIRMATION, _NEGATED, _NOTE, _SCHEDULED
from .guide_register import Record, Submission
from .guide_units import Answer, Pick, sentences
from .review import _NUMBERED, _units
from .submission_argument import _QUALIFIED, Argument, _phrases

_WHY = re.compile(r"为什么|为何|理由|原因|出于什么|依据|\b(?:why|reason|rationale)\b", re.I)
_SIDE = re.compile(
    r"哪(?:一)?(?:边|档|组|侧|类)|算[在入哪]|[分归]到|包括|包含|\bwhich (?:side|group|class)\b", re.I
)
_OPEN = re.compile(r"前提|没定|未定|待[定确]|确认|哪些条件|未决|\b(?:pending|unresolved|confirm)\b", re.I)
# Project explicit discourse moves, never score neighbouring clauses. A
# missing or qualified purpose is preferable to a manufactured rationale.
_DEGREE = re.compile(
    r"\bwith ((?:low(?:er)?|high(?:er)?|less|more|shorter|longer|reduced|increased) "
    r"[A-Za-z-]+(?: [A-Za-z-]+){0,3})(?=[,.])",
    re.I,
)
_GOAL = re.compile(
    r"\b(?:can|may|could|should) be (?:considered|used|adopted|retained|applied|chosen) (?:in order )?to "
    r"((?:improve|reduce|increase|raise|lower|avoid|support|limit|preserve|enable|maintain) "
    r"[A-Za-z-]+(?: [A-Za-z-]+){0,6})(?:, which also [^.!?]+)?\.$",
    re.I,
)
_RESULT = re.compile(r"^(?:thus|hence|therefore|consequently|accordingly|as a result)\b", re.I)
_AMBIGUOUS = re.compile(
    r"(?:(?<!是)不是|别看|不看|不含|不用看|略过|其他(?:人|厂商|公司)|\b(?:not|except|excluding)\b)", re.I
)
_VALUE = re.compile(r"\d+(?:\.\d+)?")
_SIGN = re.compile(r"(?:(?:[~+\-−–—<>≤≥≈]|正负|负|至少|超过|少于|不到|至多|大于|小于)\s*\d)|\d\s*[%％]")


def subject_issue(q: str, pages: tuple[Submission, ...]) -> str | None:
    """An unmatched name cannot select a previously active author."""
    if _AMBIGUOUS.search(q):
        return "这次提问排除了部分对象。请勾选要保留的原稿，再写明要核对的主题。"
    rest = _NUMBERED.sub(" ", q)
    for paper in pages:
        for name in paper.authors:
            rest = pattern((name,)).sub(" ", rest)
    if re.search(
        r"[A-Za-z][A-Za-z0-9.-]*\s*(?:公司|团队|提出|的|具体|为什么|呢)|\b(?:by|from)\s+[A-Z]", rest
    ):
        return "没能把这次点名的对象和原稿署名对应起来。请核对作者和所选文件。"
    return None


def boundary_issue(q: str, argument: Argument) -> str | None:
    if not argument.cut or not _SIDE.search(q) or not _VALUE.search(q):
        return None
    error = "数字、单位或比较条件和原稿的分界值未能逐项对应。请按原文给出一个数值及单位。"
    number, unit = argument.cut.split()
    if _SIGN.search(q) or _VALUE.findall(q) != [number]:
        return error
    # A bare value may refer to the one explicit cut. Any attached unit
    # must either match literally or have the same established alias.
    stated = _NUMBERED.search(q)
    if stated is not None:
        if _units(stated[0]) != _units(argument.cut):
            return error
        suffix = q[stated.end() :]
    else:
        suffix = q.split(number, 1)[1].lstrip()
        if suffix.startswith(unit):
            suffix = suffix[len(unit) :]
    # Require a question boundary after the scalar. A denominator, a
    # second unit, or an inequality changes its meaning.
    if suffix.strip() and not re.match(
        r"^(?:本身|这|算|属于|归|是|应|落|在|的|哪|[，,？?。])", suffix.lstrip()
    ):
        return error
    return None


def correction_matches(amount: str, item: Argument) -> bool:
    """After a unit error require the whole quantity, never another bare number."""
    if not item.cut:
        return False
    number, unit = item.cut.split()
    return bool(
        re.fullmatch(re.escape(number) + r"\s*" + re.escape(unit), amount)
        or (_NUMBERED.fullmatch(amount) and _units(amount) == _units(item.cut))
    )


def _contrast(item: Argument, author: str) -> Answer | None:
    """Two explicit in-order conclusions, each anchored to its own proposal."""
    low, high, *extra = item.picks
    if len(extra) != 1 or extra[0].kind != "observation":
        return None
    (row,) = extra[0].rows
    parts = [s for _, _, s in sentences(row.clean)]
    pivots = [i for i, s in enumerate(parts) if _RESULT.match(s)]
    if len(pivots) != 2 or not pivots[0] or pivots[1] != len(parts) - 1 or pivots[1] != pivots[0] + 2:
        return None
    a, b = pivots
    if not (
        pattern((item.cut,)).search(parts[a])
        and _phrases(low.rows[0].clean) & _phrases(parts[a]) - _phrases(item.cut)
        and _phrases(high.rows[0].clean) & _phrases(parts[b]) - _phrases(item.cut)
    ):
        return None
    premise = parts[a - 1]
    goal = _GOAL.search(parts[b])
    # A complete purpose and the two original conditions stay in the
    # quoted block below. The shortcut shows only factors and an aim.
    factors = _DEGREE.findall(premise)
    if not (
        goal
        and 1 <= len(factors) <= 3
        and _phrases(low.rows[0].clean) & _phrases(premise) - _phrases(item.cut)
    ):
        return None
    if (
        _NEGATED.search(premise)
        or _NEGATED.search(parts[a])
        or _QUALIFIED.search(premise)
        or _QUALIFIED.search(parts[a])
        or re.search(r"\b(?:no|except|if|but|unless|nor|rather|without|unlikely|despite)\b", parts[b], re.I)
        or re.search(r"\bnot\b(?! (?:smaller|less|lower) than )", parts[b], re.I)
        or re.search(r"\b(?:except|only|unless|if|before|after|rather than|without)\b", goal[1], re.I)
    ):
        return None
    reasons = "、".join("“" + word + "”" for word in factors)
    return Answer(
        f"{author} 在讨论低于 {item.cut} 的做法时，提到了{reasons}。"
        f"从 {item.cut} 起（含），另一档方案的目标是“{goal[1]}”。",
        row,
    )


def _pending(item: Pick) -> Answer | None:
    note = item.rows[-1]
    proof = _CONFIRMATION.fullmatch(note.clean)
    condition = _SCHEDULED.fullmatch(item.rows[1].clean)
    if not proof or not condition:
        return None
    subject, field, gloss = condition["subject"], condition["field"], condition["gloss"]
    # An unrelated note next to an option must not be paraphrased as
    # referring to the numeric range in that option.
    if gloss and proof["requirement"] == f"{subject} {field} larger than {gloss}":
        reviewer = proof["reviewer"]
        who = "由其他议题" if reviewer in {"other agenda(s)", "other agendas"} else ""
        text = f"{subject} 的 {field} 是否需要超过 {condition['value']} {condition['unit']}，还要{who}确认。"
    else:
        text = "附注中待确认的条件是“" + note.clean + "”"
    return Answer(text, note)


def _exception(q: str, point: Pick) -> Answer | None:
    rows = point.rows[1:]
    notes = [p for p in rows if _NOTE.match(p.clean)]
    if len(notes) != 1 or len(rows) < 2:
        return None
    note = notes[0]
    body = _NOTE.sub("", note.clean).strip()
    named = bool(
        set(re.findall(r"(?=([\u3400-\u9fff]{2}))", q)) & set(re.findall(r"(?=([\u3400-\u9fff]{2}))", body))
    )
    if not (named or re.search(r"例外|除外|\bexception", q, re.I)):
        return None
    if note is rows[0] or len(body) > 180:
        return None
    return Answer("会议记录写明“" + note.clean + "”", note)


def first_answer(q: str, author: str, item: Argument, record: Record) -> Answer | None:
    if item.cut and _WHY.search(q):
        return _contrast(item, author)
    if item.cut and _SIDE.search(q) and _VALUE.search(q) and item.upper:
        return Answer(f"{item.cut} 本身算在后一档。{author} 建议这一档{item.upper}。", item.picks[1].rows[0])
    if len(record.items) == 1:
        point = record.items[0]
        if point.kind == "decision":
            return _exception(q, point)
        if point.kind == "open" and len(point.rows) >= 4 and _OPEN.search(q):
            return _pending(point)
    return None
