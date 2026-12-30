"""Find places to inspect in a single source. The locator text never leaves this module."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import TypedDict, cast

from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError

from .research_contract import PageLead
from .sources import Binding, _verified_blocks, require


class _Band(TypedDict):
    block_id: str
    scope: dict[str, str]
    source_sha256: str
    text: str
    boxes: list[dict]


_bands = TypeAdapter(list[_Band])


def verified_bands(doc: Binding, body: bytes) -> list[dict]:
    """Skip per-glyph arrays only after reading the hash-verified canonical blob."""
    try:
        bands = _bands.validate_json(body, strict=True)
    except ValidationError:
        raise HTTPException(409, "pdf_area_source_changed") from None
    # The same count, uniqueness, scope and source checks as full projections.
    return _verified_blocks(doc, cast(list[dict], bands))


def line_position(b: dict, pages: int) -> tuple[int, int]:
    require(len(b["boxes"]) == 1, "pdf_area_source_changed")
    box = b["boxes"][0]
    index, top, bottom = box.get("page_index"), box.get("top"), box.get("bottom")
    require(
        type(index) is int
        and 0 <= index < pages
        and type(top) in (int, float)
        and type(bottom) in (int, float)
        and 0 <= top < bottom <= 1,
        "pdf_area_source_changed",
    )
    p = box["page_index"] + 1
    return p, round((box["top"] + box["bottom"]) * 5000)


def locate_lines(doc: Binding, body: bytes, question: str) -> tuple[PageLead, ...]:
    return locations(question, verified_bands(doc, body), doc.source.review_pages or 0)


# Same literal fragments as the existing page search shortcuts. An explicit
# numbered reference is useful even without such a fragment ("图 3").
_FRAGMENT = re.compile(r"[A-Za-z0-9]+(?:[-._/][A-Za-z0-9]+)*")
# Printed runs can lack spaces ("...inFig.2"). Keep the capitalized form
# there, but do not treat the end of "config" or "stable" as an abbreviation.
_LABEL = re.compile(
    r"(?:(?P<fig>图|圖|Fig(?:ure)?\.?|(?<![a-zA-Z])(?i:fig(?:ure)?\.?))"
    r"|表|Tab(?:le)?\.?|(?<![a-zA-Z])(?i:tab(?:le)?\.?))"
    r"(?P<id>[0-9]{1,5}(?:\.[0-9]{1,5})?)(?![0-9]|\.[0-9])"
)


def _labels(s: str) -> tuple[str, ...]:
    return tuple(("图" if m["fig"] else "表") + m["id"] for m in _LABEL.finditer(s))


def _compact(s: str) -> str:
    return "".join(unicodedata.normalize("NFKC", s).split())


@dataclass(frozen=True)
class _Line:
    words: tuple[str, ...]
    labels: tuple[str, ...]
    y: int


def _focus(lines: list[_Line], wanted: set[str], rarity: dict[str, float]):
    # Only the hit line determines the scroll target. A nearby number
    # helps choose where to look, but never labels a value as belonging to it.
    linked: set[str] = set()
    best = None
    focus = None
    for i, row in enumerate(lines):
        direct = next((label for label in row.labels if label in wanted), None)
        if not (direct or row.words):
            continue
        label = direct or next(
            (item for j in (i, i - 1, i + 1) if 0 <= j < len(lines) for item in lines[j].labels),
            None,
        )
        if label:
            linked.update(row.words)
        rank = (
            bool(direct),
            len(row.words),
            label in row.labels,
            bool(label),
            sum(rarity[w] for w in row.words),
        )
        if best is None or rank > best:
            best = rank
            focus = row, label
    return len(linked), focus


def locations(question: str, blocks: list[dict], pages: int) -> tuple[PageLead, ...]:
    words = list(dict.fromkeys(w for w in _FRAGMENT.findall(question) if 2 <= len(w) <= 32))[:5]
    terms = {w.casefold(): w for w in reversed(words)}
    wanted = set(_labels(_compact(question)))
    if not (wanted or terms):
        return ()
    groups: dict[int, list[_Line]] = defaultdict(list)
    frequencies: dict[int, Counter] = defaultdict(Counter)
    df: Counter = Counter()
    for b in blocks:
        p, y = line_position(b, pages)
        text = _compact(b["text"])
        folded = text.casefold()
        matched = tuple(w for w in terms if w in folded)
        for w in matched:
            frequencies[p][w] += folded.count(w)
        groups[p].append(_Line(matched, _labels(text), y))
    for tf in frequencies.values():
        df.update(tf.keys())
    rarity = {w: math.log1p((pages - n + 0.5) / (n + 0.5)) for w, n in df.items()}
    candidates = []
    for page, lines in groups.items():
        linked, focus = _focus(lines, wanted, rarity)
        if focus is None:
            continue
        line, label = focus
        explicit = wanted.intersection(tag for z in lines for tag in z.labels)
        counts = frequencies[page]
        weight = sum(rarity[w] * n / (1 + n) for w, n in counts.items())
        key = (-len(explicit), -len(counts), -linked, -weight, page)
        candidates.append(
            (
                key,
                PageLead(
                    page=page,
                    y=line.y,
                    terms=tuple(w for w in words if w == terms[w.casefold()] and w.casefold() in line.words),
                    label=label,
                ),
            )
        )
    # The reader already has a current page. Keep two other candidates
    # without letting a caller influence the ordering by supplying a page.
    return tuple(place for _, place in sorted(candidates, key=lambda x: x[0])[:3])
