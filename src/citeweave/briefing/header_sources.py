"""Reading-only descriptions of exact opening lines in user-selected originals.

A label is never a registration or a grant of document access. The server
reconstructs it from the authorized original before interpreting a question.
"""

from __future__ import annotations

import re
from dataclasses import replace
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from citeweave.document_profiles import content_hash
from citeweave.settings import settings

from .approval import _ISSUER, _TITLE
from .contract import HeaderCheck, HeaderPreview
from .extract import _TITLE_NUMBER, identity
from .sources import Binding, Document, ProjectionCache, project

_OPENING_FORMATS = {"DOCX", "TEXT", "MARKDOWN"}
_MASTHEAD = re.compile(
    r"^\s*(?:title|subject|标题|题目|source|submitted by|来源|提案单位|提交方)\s*[:：]", re.I
)

_REPORT = re.compile(
    r"(?:会议(?:报告|记录|纪要)|例会纪要|会议简报)(?:草案|初稿)?\s*$"
    r"|\b(?:(?:draft )?(?:minutes|report) of|meeting (?:minutes|report))\b",
    re.I,
)
_PROPOSAL = re.compile(r"提案|建议书|方案建议|\b(?:proposal|contribution|recommendations?)\b", re.I)
_UNSAFE = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]|://|@")
_UNKNOWN = re.compile(r"^(?:unknown|anonymous|pending|tbd|待定|未知|不详|匿名|无)$", re.I)


def headers_enabled() -> bool:
    cfg = settings()
    return cfg.reading_proceedings_enabled and cfg.reading_proposals_enabled


def eligible(b: Binding) -> bool:
    s = b.source
    return (
        s.format in _OPENING_FORMATS
        and s.kind == "UNCLASSIFIED"
        and not (s.publisher or s.version_label or s.catalogue_status)
    )


def inspect_header(doc: Document) -> HeaderPreview | None:
    s = doc.source
    if (
        s.format not in _OPENING_FORMATS
        or s.kind != "UNCLASSIFIED"
        or s.publisher
        or s.version_label
        or s.catalogue_status
    ):
        return None
    visible = [x for x in doc.units[:24] if x.eligible and not x.table and not x.boundary and x.text.strip()]
    if (
        not visible
        or visible[0].pos > 2
        or any(
            x.boundary or x.table or (x.text.strip() and not x.eligible) for x in doc.units[: visible[0].pos]
        )
    ):
        return None
    first = visible[0]
    title = first.text.strip()
    if len(title) > 140 or _UNSAFE.search(title):
        return None
    reports = [
        x
        for x in visible
        if len(x.text) <= 150 and _REPORT.search(x.text.strip()) and _TITLE_NUMBER.search(x.text)
    ]
    titles = [x for x in visible if _TITLE.fullmatch(x.text.strip())]
    signatures = [(x, m[1]) for x in visible if (m := _ISSUER.fullmatch(x.text))]
    # Never promote the opening of a concatenated packet. A second labelled
    # source, a broken byline or a later numbered meeting may change attribution.
    if any(
        x.eligible
        and not x.table
        and not x.boundary
        and (
            (_MASTHEAD.search(x.text) and x not in titles and not any(x == unit for unit, _ in signatures))
            or (
                x.pos >= 24
                and len(x.text) <= 150
                and _REPORT.search(x.text.strip())
                and _TITLE_NUMBER.search(x.text)
            )
        )
        for x in doc.units
    ):
        return None
    author = None
    byline = None
    if reports == [first] and not titles and not signatures and not _PROPOSAL.search(title):
        kind = "MEETING_RECORD"
        trial = replace(doc, source=s.model_copy(update={"kind": kind}))
        if identity(trial)[1] != first:
            return None
    elif not reports and len(signatures) == 1 and titles == [first] and _PROPOSAL.search(title):
        kind = "VENDOR_CONTRIBUTION"
        byline, author = signatures[0]
        author = author.strip()
        if (
            not 2 <= len(author) <= 96
            or _UNSAFE.search(byline.text)
            or _UNKNOWN.fullmatch(author)
            or byline.pos >= 12
            or any(x.boundary or x.table or x.level for x in doc.units[first.pos + 1 : byline.pos])
        ):
            return None
    else:
        return None
    witness = [[row.block_id, row.pos, row.location, row.text] for row in (first, byline) if row is not None]
    return HeaderPreview(
        version_id=s.version_id,
        digest=content_hash(
            [
                "confirmed-opening-v1",
                str(s.version_id),
                s.source_sha256,
                s.canonical_sha256,
                s.format,
                kind,
                author,
                witness,
            ]
        ),
        kind=kind,
        title=first.text,
        title_location=first.location,
        publisher=author,
        byline=byline.text if byline else None,
        byline_location=byline.location if byline else None,
    )


def confirm_headers(
    db: Session,
    raw: tuple[Binding, ...],
    checks: tuple[HeaderCheck, ...],
    cache: ProjectionCache | None,
    *,
    prepared: dict[UUID, Document] | None = None,
) -> tuple[Binding, ...]:
    if not checks:
        return raw
    lookup = {x.version_id: x.digest for x in checks}
    result = []
    for b in raw:
        digest = lookup.get(b.source.version_id)
        if not digest:
            result.append(b)
            continue
        if not eligible(b):
            raise HTTPException(409, "reading_header_changed")
        doc = project(db, b, cache, with_markers=True)
        card = inspect_header(doc)
        if card is None or card.digest != digest:
            raise HTTPException(409, "reading_header_changed")
        # An ephemeral description. Never update the version, source manifest,
        # the original units, their order or the generation permissions.
        fields = {"kind": card.kind, "publisher": card.publisher, "version_label": card.title}
        result.append(replace(b, source=b.source.model_copy(update=fields)))
        if prepared is not None:
            # Only the description changes. Retain the fully verified units and
            # coverage counters in this transaction. Never cache a caller's label.
            prepared[b.source.version_id] = replace(doc, source=doc.source.model_copy(update=fields))
    return tuple(result)
