"""A signed opening can help select a file without ever assigning its catalogue role."""

from __future__ import annotations

import re

from citeweave.settings import settings

from .contract import CoverLine, CoverPreview
from .guide_origins import opening
from .guide_scopes import Paper
from .guide_units import Paragraph, paragraphs
from .header_sources import _MASTHEAD, _UNKNOWN, eligible, headers_enabled
from .sources import Document

# Preserve real tabs (including those in Word field labels). No multiline,
# hidden-direction, contact or URL text in the list of files.
_UNSAFE = re.compile(r"[\x00-\x08\x0a-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]|://|@|[<>]")
_FIELD = re.compile(
    r"^(?:document for|purpose|submitting organization|提交单位|提案方|提交目的|用途)\s*[:：]", re.I
)


def covers_enabled() -> bool:
    cfg = settings()
    return headers_enabled() and cfg.reading_source_roles_enabled and cfg.reading_contribution_trace_enabled


def signed_opening(doc: Document) -> Paper | None:
    """Read exactly one local, complete masthead. Do not authorize or infer a role."""
    s = doc.source
    if not eligible(doc):
        return None
    rows = paragraphs(doc)
    head = opening(rows)
    if head is None or _UNKNOWN.fullmatch(head.name):
        return None
    fields = (head.title, head.by, head.purpose)
    if any(len(r.at) != 1 or len(r.text) > 280 or _UNSAFE.search(r.text) for r in fields):
        return None
    end = max(r.start for r in fields)
    if any(
        not u.eligible or u.level or u.table or u.boundary or u.verbatim_only or u.pos != i
        for i, u in enumerate(doc.units[: end + 1])
    ):
        return None
    if any(doc.units[r.start].text != r.text for r in fields):
        return None
    # A second byline/subject in a combined packet is not a single-file signature.
    if any(r not in fields and (_FIELD.match(r.clean) or _MASTHEAD.match(r.clean)) for r in rows):
        return None
    return Paper(s.version_id, doc.units, head, rows, frozenset())


def inspect_cover(doc: Document) -> CoverPreview | None:
    paper = signed_opening(doc)
    if paper is None:
        return None

    def line(row: Paragraph) -> CoverLine:
        return CoverLine(text=row.text, location=doc.units[row.start].location)

    return CoverPreview(
        version_id=paper.version,
        source_sha256=doc.source.source_sha256,
        title=line(paper.head.title),
        byline=line(paper.head.by),
        purpose=line(paper.head.purpose),
    )


# Only a request to identify the whole selection. A residual name, topic,
# negation or qualification belongs to a different reading task.
_FIELD_REQUEST = re.compile(
    r"署名|撰写者|作者|提交单位|提交方|提交人|谁(?:写|提交|起草|撰写)|(?:提交)?用途|提交目的|题名|标题|"
    r"\b(?:authors?|submitted by|who (?:wrote|submitted)|titles?|purposes?)\b",
    re.I,
)
_FILES = re.compile(r"文(?:档|件|稿)|资料|材料|稿件|原件|每份|各份|几份|\b(?:files|documents|papers)\b", re.I)
_COUNT = re.compile(r"([三四34])\s*份")
_CONNECTORS = re.compile(
    r"[\s，,、.。？?]|请|列出|查看|核对|给出|告诉我|帮我|选中|所选|分别|都是|什么|哪些|这批|这些|这|各|每|的|是|由|与|和|及|了|谁|吗|呢|"
    r"\b(?:please|list|the|these|each|all|selected|what|of|for|are|and|were|who)\b",
    re.I,
)


def asks_for_openings(question: str, count: int) -> bool:
    if count not in (3, 4) or not _FIELD_REQUEST.search(question) or not _FILES.search(question):
        return False
    stated = _COUNT.findall(question)
    if stated and (len(stated) != 1 or stated[0] not in ("三3" if count == 3 else "四4")):
        return False
    remainder = _FIELD_REQUEST.sub(" ", question)
    remainder = _COUNT.sub(" ", remainder)
    remainder = _FILES.sub(" ", remainder)
    return not _CONNECTORS.sub("", remainder)
