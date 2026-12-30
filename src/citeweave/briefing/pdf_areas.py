"""A visual check never promotes locator text or a reader annotation into an answer."""

from datetime import datetime
from uuid import UUID

from fastapi import HTTPException

from citeweave.blobs import LocalBlobStore
from citeweave.document_profiles import content_hash, page_review
from citeweave.settings import settings

from .contract import Reading, ReadingFocus, ReadRequest, SourceBrief
from .research_contract import EvidenceGroup, PageHits, PageLeads, PageQuery, PdfArea, ResearchMaterial
from .research_evidence import selection_hash
from .sources import Binding, require


def begin(request: ReadRequest, bound: tuple[Binding, ...], kb: UUID, turn: UUID, at: datetime) -> Reading:
    require(
        len(bound) == 1
        and request.version_ids == (bound[0].source.version_id,)
        and page_review(bound[0].profile)
        and bound[0].source.format == "PDF"
        and bound[0].source.review_pages
        and not (request.study or request.revision_columns or request.header_checks or request.reply_to),
        "pdf_area_single_version",
    )
    return Reading(
        id=turn,
        thread_id=request.thread_id or turn,
        kb_id=kb,
        created_at=at,
        request=request,
        title="核对 PDF 原页",
        guidance="此版本只提供原页核查。查找可能漏掉公式和图表，请以原页为准。",
        documents=(SourceBrief(source=bound[0].source, points=()),),
        references=(),
        suggestions=(),
        focus=ReadingFocus(topic="", terms=(), origin="none", turn_id=None, purpose="clarify"),
        claims=(),
    )


def verified(reading: Reading, bound: tuple[Binding, ...]) -> Binding:
    require(
        begin(reading.request, bound, reading.kb_id, reading.id, reading.created_at) == reading,
        "pdf_area_source_changed",
    )
    return bound[0]


def _load_blob(sha: str) -> bytes:
    try:
        return LocalBlobStore(settings().blob_root).get(sha)
    except (OSError, ValueError):
        raise HTTPException(409, "pdf_area_source_changed") from None


def _fold(text: str) -> str:
    return "".join(text.casefold().split())


def locate(reading: Reading, bound: tuple[Binding, ...], query: PageQuery) -> PageHits:
    """Use whole, individually validated bands for page numbers only. Never join rows."""
    from .sources import _blocks

    doc = verified(reading, bound)
    source = doc.source
    term = _fold(query.term)
    require(term and query.version_id == source.version_id, "pdf_area_invalid_search")
    body = _load_blob(source.canonical_sha256)
    require(len(body) == doc.size)
    pages: set[int] = set()
    for row in _blocks(doc, body):
        if term not in _fold(row["text"]):
            continue
        page = row["boxes"][0]["page_index"] + 1
        require(1 <= page <= (source.review_pages or 0), "pdf_area_source_changed")
        pages.add(page)
    return PageHits(version_id=query.version_id, pages=tuple(sorted(pages)))


def leads(reading: Reading, bound: tuple[Binding, ...]) -> PageLeads:
    from .pdf_leads import locate_lines

    doc = verified(reading, bound)
    source = doc.source
    body = _load_blob(source.canonical_sha256)
    require(len(body) == doc.size, "pdf_area_source_changed")
    return PageLeads(
        reading_id=reading.id,
        version_id=source.version_id,
        source_sha256=source.source_sha256,
        locations=locate_lines(doc, body, reading.request.question),
    )


def restore(reading: Reading, bound: tuple[Binding, ...], area: PdfArea) -> ResearchMaterial:
    source = verified(reading, bound).source
    require(
        area.version_id == source.version_id
        and area.source_sha256 == source.source_sha256
        and area.page <= (source.review_pages or 0),
        "pdf_area_source_changed",
    )
    # Recheck the authoritative original, not just the locator representation.
    _load_blob(source.source_sha256)
    # One physical selection, made by a person. No reconstructed text, synthetic
    # citation, screenshot or browser-reported title is admitted as a source.
    label = "area-" + content_hash(area.model_dump(mode="json"))
    group = EvidenceGroup(
        key=label,
        title=f"第 {area.page} 页",
        role="pdf_area",
        labels=(label,),
        area=area,
        source=source,
    )
    return ResearchMaterial(
        kb_id=reading.kb_id,
        reading_id=reading.id,
        question=reading.request.question,
        title=reading.title,
        groups=(group,),
        originals=(),
        evidence_digest=selection_hash(reading.id, (group,), ()),
    )
