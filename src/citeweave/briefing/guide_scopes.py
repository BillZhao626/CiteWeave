"""Read a continuous argument within its selected, immutable source versions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from .contract import Reading, ReadRequest
from .focus import _QUOTED, _UNSUPPORTED, _names
from .guide_origins import Opening, opening
from .guide_units import Guide, Rows, paragraphs
from .sources import Document, Unit

# Unlike a request to compare two passages, reassigning a document, undoing a
# selection or discussing a counterfactual cannot be inferred from its header.
_OTHER = re.compile(
    r"忽略|排除|不要|别看|撤回|取消|改成|纠正|换成|假设|假如|如果|假定|不看|只查|"
    r"表格|第\s*\d+\s*[页行表段]|(?:新|旧|上一?)版|instead of|ignore\b|hypothetical|what if|previous version",
    re.I,
)


@dataclass(frozen=True)
class Paper:
    version: UUID
    units: tuple[Unit, ...]
    head: Opening
    rows: Rows
    # Positions are local to this version. Never carry the ordinal across files.
    cited: frozenset[int]


def scoped_read(
    docs: tuple[Document, ...], request: ReadRequest, prior: Reading | None, *, legacy_choices: bool = False
) -> Guide | None:
    from .guide_decisions import decisions
    from .guide_positions import positions

    q = request.question
    if (
        len(docs) not in (1, 2)
        or request.header_checks
        or tuple(d.source.version_id for d in docs) != request.version_ids
        or any(d.source.kind != "UNCLASSIFIED" or d.source.format != "DOCX" for d in docs)
        or _QUOTED.search(q)
        or _UNSUPPORTED.search(q)
        or _OTHER.search(q)
    ):
        return None
    if not (
        prior
        and (
            prior.guide_revision == "scopes-v4"
            or (not legacy_choices and prior.guide_revision == "scopes-v5")
        )
        and request.thread_id == prior.thread_id
        and request.context_id == prior.id
        and not prior.request.header_checks
        and frozenset(request.version_ids).intersection(prior.effective_ids)
    ):
        prior = None
    pages = []
    for doc in docs:
        # Scanning the front of a long file is sufficient to reject sheets,
        # research articles, directories and documents without an attribution.
        if not any(re.match(r"^\s*(?:title|题目|标题)\s*[:：]", u.text, re.I) for u in doc.units[:12]):
            return None
        rows = paragraphs(doc)
        by = opening(rows)
        if not by:
            return None
        vid = doc.source.version_id
        cited = (
            frozenset(r.ordinal for r in prior.references if r.version_id == vid) if prior else frozenset()
        )
        pages.append(Paper(vid, doc.units, by, rows, cited))
    names = tuple(dict.fromkeys(_names(q)))
    return decisions(tuple(pages), q, names, prior, legacy_choices=legacy_choices) or positions(
        tuple(pages), q, names, prior
    )
