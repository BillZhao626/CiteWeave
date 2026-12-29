"""Order by one explicit date in the opening, never by a filename or upload time."""

from __future__ import annotations

import re
from datetime import date

from sqlalchemy.orm import Session

from .covers import _UNSAFE
from .guide_origins import opening
from .guide_units import Paragraph, paragraphs
from .research_contract import DatedOpening
from .research_sections import originals
from .sources import Document

_OPENING = 12

# Locale-independent English full/short dates and unambiguous year-first dates.
_NAMES = (
    "January February March April May June July August September October November December".lower().split()
)
_MONTH = {name[:n]: i for i, name in enumerate(_NAMES, 1) for n in (3, len(name))}
_M = r"(?P<m>" + "|".join(_MONTH) + r")\.?"
_D = r"(?P<d>\d{1,2})(?:st|nd|rd|th)?"
_TO = r"(?:\s*(?:-|–|—|~|～|to|至)\s*(?P<to>\d{1,2})(?:st|nd|rd|th)?)?"
_Y = r"(?P<y>[12]\d{3})"
_MDY = re.compile(_M + r"\s+" + _D + _TO + r",?\s+" + _Y, re.I | re.ASCII)
_DMY = re.compile(_D + _TO + r"\s+" + _M + r",?\s+" + _Y, re.I | re.ASCII)
_YMD = re.compile(_Y + r"-(?P<m>\d{1,2})-(?P<d>\d{1,2})")
_YMD_CJK = re.compile(_Y + r"年(?P<m>\d{1,2})月(?P<d>\d{1,2})" + _TO + r"日")
_LABEL = re.compile(
    r"^(?:session date(?:/time)?|meeting date|event date|会议日期|会议时间|活动日期)\s*[:：]\s*(.+)$", re.I
)
_PLACE = re.compile(r"^(?:[^\d,():：]{1,64},\s*){2,3}(.+)$")
_AMBIGUOUS = re.compile(r"(?<!\d)[12]\d{3}(?!\d)")


def _interval(value: str):
    value = re.sub(r"\s+\d{1,2}:\d{2}(?:\s+(?:UTC|GMT))?$", "", value, flags=re.I)
    m = _MDY.fullmatch(value) or _DMY.fullmatch(value) or _YMD.fullmatch(value) or _YMD_CJK.fullmatch(value)
    if not m:
        return
    try:
        month = int(m["m"]) if m["m"].isdecimal() else _MONTH[m["m"].lower()]
        start = date(int(m["y"]), month, int(m["d"]))
        end = date(start.year, month, int(m["to"])) if m.groupdict().get("to") else start
        if start <= end:
            return start, end
    except ValueError:
        return


def dated_rows(rows: tuple[Paragraph, ...]):
    first = tuple(r for r in rows if r.start < _OPENING)
    head = opening(first)
    # An unlabeled date is allowed only as a complete location + date line in
    # a document with all three masthead fields. Require two place fields to
    # distinguish it from a single unlabelled caption followed by a date.
    last = max(head.by.start, head.title.start, head.purpose.start) if head else 4
    front = [r for r in first if r.start <= last]
    found = []
    for row in front:
        text = row.clean.replace("**", "").strip()
        labelled = _LABEL.fullmatch(text)
        if labelled:
            value = labelled[1]
        elif head and row not in (head.by, head.title, head.purpose):
            unwrapped = text[1:-1] if text.startswith("(") and text.endswith(")") else text
            where = _PLACE.fullmatch(unwrapped)
            if not where:
                continue
            if re.search(
                r"\d|[:：]|\b(deadline|until|closing|due|issued|submitted|created|revised|revision|publication)\b",
                unwrapped[: where.start(1)],
                re.I,
            ):
                continue
            value = where[1]
        else:
            continue
        period = _interval(value)
        if period:
            found.append((row, period))
        elif labelled:
            return
    if len(found) != 1:
        return
    when, span = found[0]
    if any(r != when and _AMBIGUOUS.search(r.clean) for r in front):
        return
    lines = (head.by, head.title, head.purpose, when) if head else (when,)
    if any(len(r.at) != 1 or len(r.text) > 280 or _UNSAFE.search(r.text) for r in lines):
        return
    return span, when.start, tuple(sorted({r.start for r in lines}))


def stamp(db: Session, doc: Document, index: int) -> DatedOpening | None:
    result = dated_rows(paragraphs(doc, start_before=_OPENING))
    if not result:
        return None
    (start, end), when, positions = result
    prefix = f"M{index}-"
    return DatedOpening(
        version_id=doc.source.version_id,
        start=start,
        end=end,
        when=f"{prefix}{when}",
        lines=originals(db, doc, positions, prefix),
    )
