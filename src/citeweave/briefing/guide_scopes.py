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


def check_only(request: ReadRequest, middle: Reading | None) -> bool:
    """One immediately preceding identity check, not a new technical task."""
    return bool(
        middle
        and middle.guide_revision == "sources-v6"
        and middle.request.expected_head
        and request.thread_id == middle.thread_id
        and request.expected_head == middle.id
        and not (
            request.reply_to
            or middle.request.reply_to
            or request.header_checks
            or middle.request.header_checks
        )
        and len(request.version_ids) == 1
        and request.version_ids == middle.effective_ids
        and middle.documents
        and all(p.category == "identity" for d in middle.documents for p in d.points)
    )


def resumable(request: ReadRequest, middle: Reading | None, parent: Reading | None) -> bool:
    return bool(
        check_only(request, middle)
        and middle
        and parent
        and middle.request.expected_head == parent.id
        and parent.thread_id == middle.thread_id
        and not parent.request.header_checks
        and parent.effective_ids == middle.effective_ids
        and parent.guide_revision in ("scopes-v4", "scopes-v5", "sources-v6", "topic-return-v1")
        and parent.focus.terms
        and parent.focus.purpose in ("overview", "status")
    )


def scoped_read(
    docs: tuple[Document, ...],
    request: ReadRequest,
    prior: Reading | None,
    *,
    legacy_choices: bool = False,
    sources: bool = False,
    resume: Reading | None = None,
    after_check: bool = False,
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
    if sources and not prior:
        from .guide_identity import wants_cover

        if not wants_cover(q):
            return None
    if not (
        prior
        and (
            prior.guide_revision == "scopes-v4"
            or (sources and prior.guide_revision in ("sources-v6", "topic-return-v1"))
            or (not legacy_choices and prior.guide_revision == "scopes-v5")
        )
        and request.thread_id == prior.thread_id
        and request.context_id == prior.id
        and not prior.request.header_checks
        and frozenset(request.version_ids).intersection(prior.effective_ids)
    ):
        prior = None
    direct = prior
    if resume is not None:
        if not sources or not resumable(request, direct, resume):
            return None
        prior = resume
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
    if sources:
        from .guide_identity import identity
        from .guide_mentions import mentioned

        if answer := identity(tuple(pages), request, direct):
            return answer
        if answer := mentioned(tuple(pages), q, prior):
            return answer
        # Only an attested interruption or a new source-role answer can
        # re-enter the technical resolver. Ordinary turns retain old routing.
        if not direct or direct.guide_revision not in ("sources-v6", "topic-return-v1"):
            return None
        return decisions(tuple(pages), q, names, prior, after_check=after_check)
    return decisions(tuple(pages), q, names, prior, legacy_choices=legacy_choices) or positions(
        tuple(pages), q, names, prior
    )
