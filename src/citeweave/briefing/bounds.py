"""Compare one explicit measurement with one restated, source-bound limit.

The question is a test value, not a replacement for a number in the source.
No unit conversion, inferred endpoints or joining across paragraphs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from .clauses import restatement
from .focus import _QUANTITY, clause_matches

_SIGNS = {
    "≤": r"不超过|不多于|不高于|不大于|最多|至多|小于等于|[＜<]=|≤|\b(?:up to|at most|no more than|not exceeding|less than or equal to)\b",
    "≥": r"不少于|不小于|不低于|最少|至少|大于等于|[＞>]=|≥|\b(?:at least|no fewer than|not less than|greater than or equal to)\b",
    ">": r"超过了?|多于|高于|大于|[＞>]|\b(?:more than|over|above|greater than)\b",
    "<": r"少于|不足|低于|小于|[＜<]|\b(?:less than|under|below)\b",
    "=": r"正好是?|恰好是?|等于|只有|是|为|=|\bexactly\b",
}
_AFTER = {"及以上": "≥", "及以下": "≤", "以内": "≤", "或更少": "≤", "或更多": "≥"}
_UNCLEAR = re.compile(
    r"近似|约|左右|将近|差不多|不到|并非|不是|不等于|不止|以外|以上|以下|之外|之间|多一点|[±~～]|\d\s*至|(?:\d\s*[-、—,，/和或到]\s*(?:\d|$))|\b(?:not|about|around|approximately|between|roughly)\b",
    re.I,
)
_TRANSLATE = {"≤": "不超过", "≥": "不少于", ">": "超过", "<": "低于", "=": ""}


@dataclass(frozen=True)
class Bound:
    number: Decimal
    unit: str
    sign: str

    def text(self) -> str:
        return f"{_TRANSLATE[self.sign]}{self.number}{self.unit}"


def _parse(text: str, *, rule: bool = False) -> tuple[Bound, str] | None:
    numbers = list(_QUANTITY.finditer(text))
    if len(numbers) != 1:
        return None
    n = numbers[0]
    before, after = text[: n.start()].rstrip(), text[n.end() :].lstrip()
    prefix = next(
        (
            (op, m.start())
            for op, pattern in _SIGNS.items()
            if (m := re.search("(?:" + pattern + ")$", before, re.I))
        ),
        None,
    )
    suffix = next((s for s in _AFTER if after.startswith(s)), None)
    if prefix and suffix:
        return None
    if prefix:
        sign, cut = prefix
        before = before[:cut].rstrip()
    elif suffix:
        sign = _AFTER[suffix]
        after = after[len(suffix) :]
    else:
        sign = "="
    if rule and sign == "=":
        return None
    if re.search(
        r"(?:[不非未没无约≈<>=≤≥正负+±~～−—\-./\d]|(?:不超过|至少|至多|最多|低于|超过|少于|小于|大于|以上|以下))$",
        before,
    ) or re.match(r"^(?:半|多|余|左右|上下|[+\-~～±/])", after):
        return None
    if not rule and (_UNCLEAR.search(before) or _UNCLEAR.search(after)):
        return None
    return Bound(Decimal(n[1]), n[2], sign), before


def relation(asked: Bound, limit: Bound) -> str | None:
    """Subset, disjoint, or straddling the boundary for two real intervals."""
    if asked.unit.casefold() != limit.unit.casefold() or limit.sign == "=":
        return None
    upper = limit.sign in {"<", "≤"}
    delta = (asked.number > limit.number) - (asked.number < limit.number)
    side = delta if upper else -delta
    includes = limit.sign in {"≤", "≥"}
    if asked.sign == "=":
        return "inside" if side < 0 or (side == 0 and includes) else "outside"
    closed = asked.sign in {"≤", "≥"}
    if (asked.sign in {"<", "≤"}) == upper:
        return "inside" if side < 0 or (side == 0 and (includes or not closed)) else "mixed"
    return "outside" if side > 0 or (side == 0 and (not includes or not closed)) else "mixed"


def paired(pair: tuple[str, str]) -> Bound | None:
    left, right = (_parse(s, rule=True) for s in pair)
    return left[0] if left and right and left[0] == right[0] else None


def source_limit(text: str) -> Bound | None:
    parts = restatement(text)
    return paired(parts) if parts else None


def ask(question: str, facets: tuple[str, ...], clause: str, *, discovery: bool = False) -> Bound | None:
    """Require current scope and a matching attribute or a bare follow-up."""
    parsed = _parse(question)
    if not parsed:
        return None
    value, before = parsed
    amounts = [k for k in facets if _QUANTITY.fullmatch(k)]
    if len(amounts) != 1 or not clause_matches(amounts[0], question):
        return None
    if any(not _QUANTITY.fullmatch(k) and not clause_matches(k, clause) for k in facets):
        return None
    # While discovering candidates, a translation may not be available.
    # A quote can be retrieved, but a tailored answer still requires the
    # attribute check against the verified rendition.
    if discovery:
        return value
    # A common unit is not a common property. A named measurement must
    # agree with the restatement. Do not turn an average into a maximum.
    head = re.split(r"[，,。；;：:？?]", before)[-1].strip()
    if re.search(r"(?:最小|平均|总计|合计|累计|单次|每天|每月|每人|最大)", head):
        if any(
            x not in clause for x in re.findall(r"最小|平均|总计|合计|累计|单次|每天|每月|每人|最大", head)
        ):
            return None
    if re.search(r"[\u4e00-\u9fff]{2}$", head) and head[-2:] not in clause:
        if not re.fullmatch(r"(?:那|那么|如果|要是|假如|只有|改成|我说的|我问的|比如|换成)+", head):
            return None
    return value
