"""Candidate-only deterministic quote protocol. Does not assess semantic support."""

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from citeweave.agent_tools import unique_object


class ExactQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    labels: list[str] = Field(min_length=1, max_length=8)
    text: str = Field(min_length=1, max_length=6000)
    complete_sentence: bool = Field(strict=True)
    page_kind: Literal["page_index", "physical_pdf", "printed"]
    pages: list[StrictInt] = Field(min_length=1, max_length=2)


class NativeQuote(ExactQuote):
    """Same exact-span contract, using a native source position instead of a page."""

    page_kind: Literal["native_source"]
    pages: list[StrictInt] = Field(default_factory=list, max_length=0)


class ResearchFinal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=20000)
    quotes: list[ExactQuote | NativeQuote] = Field(max_length=16)


def validate_final(raw, citations, *, allow_pdf_boundary=False):
    json.loads(raw, object_pairs_hook=unique_object)
    final = ResearchFinal.model_validate_json(raw)
    by = {c.label: c for c in citations}
    receipts = []
    for q in final.quotes:
        if len(set(q.labels)) != len(q.labels):
            raise ValueError("agent_quote_repeated_line")
        if any(label not in by for label in q.labels):
            raise ValueError("agent_quote_unobserved")
        selected = [by[label] for label in q.labels]
        if len({c.span.scope for c in selected}) != 1:
            raise ValueError("agent_quote_version_or_scope")
        pages = sorted({b.page_index for c in selected for b in c.span.boxes})
        native_location = None
        source_text = selected[0].span.quote
        native_ranges = None
        if isinstance(q, NativeQuote):
            from citeweave.source_locations import native_span_location

            locations = [native_span_location(c.span) for c in selected]
            if len({(loc["part"], loc["path"], loc["source_sha256"]) for loc in locations}) != 1 or any(
                a["source_unit_end"] != b["source_unit_start"] for a, b in zip(locations, locations[1:])
            ):
                raise ValueError("agent_quote_cross_block_or_parent_unproven")
            native_location = dict(locations[0])
            source_text = "".join(c.span.quote for c in selected)
            native_ranges = locations
        elif len(pages) != 1:
            raise ValueError("agent_quote_cross_page_unproven")
        # There is no durable cross-block sentence-continuity proof in the current
        # citation contract. Fail closed instead of inferring it from UUID/order.
        if len(selected) != 1 and not isinstance(q, NativeQuote):
            raise ValueError("agent_quote_cross_block_or_parent_unproven")
        c = selected[0]
        start = source_text.find(q.text)
        if (
            start < 0
            or q.text not in final.answer
            or any("[" + label + "]" not in final.answer for label in q.labels)
        ):
            raise ValueError("agent_quote_not_verbatim_visible")
        if q.page_kind == "printed":
            raise ValueError("agent_quote_printed_page_unverified")
        expected = pages if q.page_kind in {"page_index", "native_source"} else [p + 1 for p in pages]
        if q.pages != expected or any(type(p) is not int for p in q.pages):
            raise ValueError("agent_quote_page_kind_mismatch")
        if q.complete_sentence:
            prefix = source_text[:start].rstrip()
            text = q.text.strip()
            internal_boundary = bool(prefix and re.search(r"[.!?。！？][\"'”’)]*$", prefix))
            paragraph_start = c.span.locator_kind == "paragraph" and c.span.start_offset == 0 and not prefix
            if native_location is not None:
                paragraph_start = paragraph_start and native_location["source_unit_start"] == 0
            previous_pdf_boundary = False
            location = re.fullmatch(r"page-(\d+)-line-(\d+)-part-0", c.span.block_id)
            if allow_pdf_boundary and location and not prefix and c.span.start_offset == 0:
                page, line = map(int, location.groups())
                previous_pdf_boundary = any(
                    other.span.scope == c.span.scope
                    and other.span.source_sha256 == c.span.source_sha256
                    and other.span.block_id == f"page-{page}-line-{line - 1}-part-0"
                    and f"[{other.label}]" in final.answer
                    and pages == [page]
                    and {b.page_index for b in other.span.boxes} == {page}
                    and re.search(r"[.!?。！？][\"'”’)]*$", other.span.quote.rstrip())
                    for other in citations
                )
            if (
                not re.search(r"[.!?。！？][\"'”’)]*$", text)
                or not text[0].isupper()
                or not (internal_boundary or paragraph_start or previous_pdf_boundary)
            ):
                raise ValueError("agent_quote_sentence_boundary_unproven")
        receipt = dict(
            labels=q.labels,
            quote=q.text,
            page_kind=q.page_kind,
            pages=q.pages,
            complete_sentence=q.complete_sentence,
            evidence_id=str(c.evidence_id),
            block_id=c.span.block_id,
            start_offset=c.span.start_offset + start,
            end_offset=c.span.start_offset + start + len(q.text),
            verification="EXACT_OBSERVED_SUBSTRING; sentence boundary conservative; semantic support NOT_ASSESSED",
        )
        if native_location is not None:
            origin = native_location["source_unit_start"]
            native_location.update(
                start_offset=c.span.start_offset + start,
                end_offset=c.span.start_offset + start + len(q.text),
                source_unit_start=origin + start,
                source_unit_end=origin + start + len(q.text),
            )
            receipt["native_location"] = native_location
            if len(selected) > 1:
                ranges = []
                for item, location in zip(selected, native_ranges, strict=True):
                    begin, end = (
                        max(origin + start, location["source_unit_start"]),
                        min(origin + start + len(q.text), location["source_unit_end"]),
                    )
                    if begin >= end:
                        raise ValueError("agent_quote_unused_span_label")
                    ranges.append(
                        dict(
                            label=item.label,
                            evidence_id=str(item.evidence_id),
                            block_id=item.span.block_id,
                            source_unit_start=begin,
                            source_unit_end=end,
                        )
                    )
                receipt["span_ranges"] = ranges
                receipt["verification"] = (
                    "EXACT_CONTIGUOUS_NATIVE_SPANS; no inserted characters; semantic support NOT_ASSESSED"
                )
        receipts.append(receipt)
    # Quoted passages must be explicitly declared. Code fences/blockquotes are
    # intentionally not accepted by this finite candidate output protocol.
    if "```" in final.answer or re.search(r"(?m)^\s*>", final.answer):
        raise ValueError("agent_quote_undeclared_block")
    affirmative = re.search(
        r"(?<![不非])(?:是|为|称为|属于)(?:一个|一条|一句)?完整句子|完整句子(?:如下|为|是)", final.answer
    )
    if affirmative and not any(q.complete_sentence for q in final.quotes):
        raise ValueError("agent_quote_undeclared_complete_sentence")
    return final.answer, receipts
