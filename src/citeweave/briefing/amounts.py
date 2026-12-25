"""Check the requested financial term in the same clause as its evidence.

This is a conservative reader for ordinary Chinese prose, not a price
calculator. All highlights are local offsets within one rehydrated quote.
"""

from __future__ import annotations

import re

from citeweave.retrieval import tokenize

from .contract import QuoteMark

_MONEY = re.compile(
    r"(?:\d+(?:[.,]\d+)*|[零一二三四五六七八九十百千万两]+)\s*(?:万|亿)?(?:元|块钱|美元)|[¥￥]\s*\d+"
)
_ASK = re.compile(r"多少钱|多少|几[元块]|金额|价格")
_MARKERS = re.compile(r"费|金|价|款|赔|报销|补贴|充值")
_SPECIFIC = {"赔", "赔付", "赔偿", "报销", "补贴", "充值"}
_GENERIC = {
    "费",
    "金",
    "价",
    "款",
    "免费",
    "收费",
    "付费",
    "缴费",
    "支付",
    "代价",
    "多少",
    "花费",
    "经费",
    "现金",
}
_QUALIFIED = re.compile(
    r"无需|未定|待定|免收|免除|免交|免付|不收|免(?!受)|另行|尚未|待确认|待协商|未公布|不退|不赔|不予|不再|暂未|协商确定"
)
_CLAUSE = re.compile(r"[^，。；！？;!?\n]+")
_CHINESE = re.compile(r"[\u3400-\u9fff]{2,12}")


def amount_terms(q: str) -> tuple[str, ...]:
    if not _ASK.search(q) or not _MARKERS.search(q):
        return ()
    return _roles(q)


def _roles(q: str) -> tuple[str, ...]:
    words = tokenize(q)
    found = []
    for i, w in enumerate(words):
        if (
            w in {"费", "款", "价", "金"}
            and i
            and _CHINESE.fullmatch(words[i - 1])
            and words[i - 1] not in _GENERIC
        ):
            w = words[i - 1] + w
        if w in _SPECIFIC or (
            _CHINESE.fullmatch(w) and w.endswith(("费", "款", "金", "价")) and w not in _GENERIC
        ):
            found.append(w)
    return tuple(dict.fromkeys(found))


def matching_ranges(text: str, terms: tuple[str, ...], label: str) -> tuple[QuoteMark, ...]:
    """Never attach a figure from a neighboring clause to a missing role."""
    out = []
    if not any(term in text for term in terms):
        return ()
    for piece in _CLAUSE.finditer(text):
        clause = piece[0]
        names = [v for v in terms if v in clause]
        if not names or not (_MONEY.search(clause) or _QUALIFIED.search(clause)):
            continue
        # A clause mentioning another fee (e.g. one offset against the
        # other) is insufficient to attribute a figure to this one.
        if any(not any(name in other or other in name for name in names) for other in _roles(clause)):
            continue
        # Preserve the whole local clause including negation, conditions and
        # status. No isolated number is promoted to an asserted scalar.
        out.append(QuoteMark(label=label, start=piece.start(), end=piece.end()))
    return tuple(out)
