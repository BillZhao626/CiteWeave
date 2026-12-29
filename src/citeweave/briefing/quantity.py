"""Find one literal measurement. Never convert units or infer which side won."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

# These are spellings, not a conversion table. Unit case can change the scale.
_UNITS = {
    "bits": "bit",
    "比特": "bit",
    "位": "bit",
    "毫秒": "ms",
    "秒": "s",
    "分钟": "min",
    "小时": "h",
    "天": "days",
    "米": "m",
    "毫米": "mm",
    "千米": "km",
    "公里": "km",
    "千克": "kg",
    "克": "g",
    "摄氏度": "°C",
    "分贝": "dB",
    "％": "%",
}
_UNIT = "|".join(
    sorted(
        (
            *_UNITS,
            *set(_UNITS.values()),
            "Hz",
            "kHz",
            "MHz",
            "GHz",
            "µs",
            "ns",
            "dBm",
            "V",
            "mV",
            "W",
            "kW",
            "mW",
            "A",
            "mA",
            "GB",
            "MB",
            "KB",
            "kB",
            "元",
            "万元",
        ),
        key=lambda s: (-len(s), s),
    )
)
_NUMBER = r"[0-9]{1,18}(?:\.[0-9]{1,18})?"
# For example "2–8 packet bits". An intervening word is legal only if
# it is the very subject in view (below), never a wildcard for any noun.
_MEASURE = re.compile(
    rf"(?<![0-9A-Za-z_.+/\-–~±])(?<![0-9],)(?P<lo>{_NUMBER})"
    rf"(?:\s*(?:[-–—~～到至]|to\b)\s*(?P<hi>{_NUMBER}))?"
    rf"\s*(?:(?P<infix>[A-Za-z][A-Za-z0-9_-]{{0,30}})\s+)?"
    rf"(?P<unit>{_UNIT})(?![a-zA-Z0-9_/²³^])"
)
_BOUND = re.compile(
    r"(?:(?P<ge>>=|≥|至少|不小于|不低于|不少于|\bat least)|"
    r"(?P<le><=|≤|最多|不大于|不高于|不超过|\bat most|\bup to)|"
    r"(?P<gt>>|大于|多于|超过|高于|\b(?:more|greater|larger|higher) than|\bover|\babove|\bbeyond)|"
    r"(?P<lt><|小于|少于|低于|\b(?:less|lower|smaller) than|\bunder|\bbelow)|"
    r"(?P<eq>=|等于|\bexactly))\s*$",
    re.I,
)
_UNCERTAIN = re.compile(
    r"(?:[0-9]\s*(?:至|到|\bto|[-~–～])|[~≈±≠=<>+/\-–−]|[不未非无][\u3400-\u9fff]{0,3}|第|约|大概|"
    r"\b(?:no|not|never|approximately|around|nearly|about))\s*$",
    re.I,
)


@dataclass(frozen=True, slots=True)
class Quantity:
    low: Decimal
    high: Decimal | None
    unit: str
    bound: str | None


@dataclass(frozen=True, slots=True)
class Mention:
    raw: str
    quantity: Quantity


def _parse(text: str, hit: re.Match[str], topic: re.Pattern[str] | None) -> Mention | None:
    if hit["infix"] and (not topic or not topic.fullmatch(hit["infix"])):
        return None
    # Avoid interpreting an ordinal, classifier or one side of a compound unit.
    tail = text[hit.end() :].lstrip()
    if (hit["unit"] == "位" and re.match(r"[\u3400-\u9fff]", tail)) or re.match(
        r"(?:/|[-~–～到至±]\s*[0-9]|\bper\b)", tail, re.I
    ):
        return None
    op = _BOUND.search(text, max(0, hit.start() - 32), hit.start())
    start = op.start() if op else hit.start()
    if _UNCERTAIN.search(text, max(0, start - 32), start):
        return None
    lo = Decimal(hit["lo"])
    hi = Decimal(hit["hi"]) if hit["hi"] else None
    if hi is not None and (op or hi <= lo):
        return None
    unit = _UNITS.get(hit["unit"], hit["unit"])
    return Mention(text[start : hit.end()], Quantity(lo, hi, unit, op.lastgroup if op else None))


def criterion(question: str) -> Mention | None:
    """Ambiguous or multiple requested measures stay on the ordinary path."""
    hits = list(_MEASURE.finditer(question))
    return _parse(question, hits[0], None) if len(hits) == 1 else None


_SENTENCE = re.compile(r"[。！？!?;；\n]|\.(?=\s+)")


def matches(text: str, topic: re.Pattern[str], need: Quantity) -> bool:
    """Co-occurrence in a sentence, not a semantic relationship."""
    if not topic.search(text):
        return False
    for part in _SENTENCE.split(text):
        if topic.search(part) and any(
            (m := _parse(part, hit, topic))
            and m.quantity == need
            and (hit["infix"] or topic.search(part[: hit.start()]) or topic.search(part[hit.end() :]))
            for hit in _MEASURE.finditer(part)
        ):
            return True
    return False


# This locator has no relation semantics. A phrase such as "below 5 mA" is
# a place to read, never a statement that a current of 5 mA was achieved.
_SMALL = {w: Decimal(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())}
_WRITTEN = "|".join(_SMALL)
_TOKEN = re.compile(
    rf"(?<![0-9A-Za-z_.+\-/^~–−±×])(?<![0-9],)"
    rf"(?:(?P<number>{_NUMBER})|(?P<word>(?i:{_WRITTEN}))(?=\s))"
    rf"\s*(?P<unit>{_UNIT})(?![A-Za-z0-9_²³^])(?!\s*[/⁄∕·⋅∙×*^⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹])"
)
# Reject a suffix of a range, signed number, fractional expression or
# written compound instead of turning it into an independent measurement.
_PREFIX = re.compile(
    rf"(?:[+\-−±/^×–]|[0-9]\s*[–~—～到至]|\b(?:{_WRITTEN}|point|hundred|thousand|million|"
    r"billion|trillion|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety))\s*$",
    re.I,
)


@dataclass(frozen=True, slots=True)
class Value:
    amount: Decimal
    unit: str
    expression: str

    def location(self, text: str) -> tuple[int, int] | None:
        return next(
            (
                span
                for other, span in _locations(text)
                if (other.amount, other.unit) == (self.amount, self.unit)
            ),
            None,
        )


def _locations(text: str):
    for hit in _TOKEN.finditer(text):
        if _PREFIX.search(text, max(0, hit.start() - 45), hit.start()):
            continue
        n = Decimal(hit["number"]) if hit["number"] else _SMALL[hit["word"].lower()]
        yield Value(n, _UNITS.get(hit["unit"], hit["unit"]), hit.group()), hit.span()


def asked_value(question: str) -> Value | None:
    values = [value for value, _ in _locations(question)]
    return values[0] if len(values) == 1 else None
