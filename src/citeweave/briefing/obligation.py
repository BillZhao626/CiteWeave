"""Identify mixed obligations in a single evidence group."""

import re

from .contract import ReadPoint, ReadResult
from .gloss import paragraph

_MANDATORY = re.compile(r"\b(?:mandatory|required|must)\b|必须|强制", re.I)
_OPTIONAL = re.compile(r"\boptional\b|可选", re.I)
_EXCEPT = re.compile(
    r"\b(?:except|excepting|unless|other than|excluding)\b|例外|除外|除非|(?:^|[，,：:；;]\s*)除[^，,。；;\n]{1,96}外",
    re.I,
)


def eligible(result: ReadResult) -> tuple[ReadPoint, ...]:
    text = {e.label: e.text for e in result.excerpts}

    def applies(p):
        if p.note or "清单未完整解析" in p.qualifications:
            return False
        v = paragraph(p, text)
        return any(
            _MANDATORY.search(x) and _OPTIONAL.search(x) and _EXCEPT.search(x)
            for x in (v["entry"], *v["clauses"])
        )

    return tuple(p for d in result.reading.documents for p in d.points if applies(p))
