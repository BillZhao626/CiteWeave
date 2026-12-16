"""Warn about false joins in the final PDF evidence seen by the Writer."""

import json
import re
from hashlib import sha256

BLOCK = re.compile(r"page-(\d+)-line-(\d+)-part-0")


def coordinates(citation, row, span):
    proof = citation.span
    if not (
        citation.evidence_id == proof.id
        and span.evidence_id == str(proof.id)
        and proof.scope.revision_id == citation.document_version_id
        and str(citation.document_version_id) == span.version_id
        and citation.label == span.label == row["label"]
        and row["text"] == proof.quote
        and sha256(proof.quote.encode()).hexdigest() == proof.quote_sha256
    ):
        raise ValueError("physical_context_identity")
    if (
        proof.locator_kind != "pdf_bbox"
        or proof.normalizer_revision != "pdfplumber-structural-glyph-v2"
        or proof.start_offset != 0
        or proof.end_offset != len(proof.quote)
        or proof.canonical_text_sha256 != proof.quote_sha256
    ):
        return None
    parsed = BLOCK.fullmatch(proof.block_id)
    if not parsed or {box.page_index for box in proof.boxes} != {int(parsed[1])}:
        return None
    return proof.scope, proof.source_sha256, int(parsed[1]), int(parsed[2])


def line_links(evidence):
    """A line number locates a neighbour, never a premise or a missing predicate."""
    rows = json.loads(evidence.pack.prompt_json)["evidence"]
    citations = {c.label: c for c in evidence.citations}
    if (
        len(citations) != len(rows)
        or len(evidence.citations) != len(rows)
        or len({r["label"] for r in rows}) != len(rows)
        or set(citations) != {r["label"] for r in rows}
    ):
        raise ValueError("physical_context_size")
    if any(r.get("source") != "S1" for r in rows):
        return None
    coords = [
        coordinates(citations[row["label"]], row, span)
        for row, span in zip(rows, evidence.pack.spans, strict=True)
    ]
    if (
        any(c is None for c in coords)
        or len({p[:2] for p in coords}) != 1
        or len(set(coords)) != len(coords)
        or len({s.evidence_id for s in evidence.pack.spans}) != len(rows)
    ):
        return None
    by_coord = {coord: r["label"] for coord, r in zip(coords, rows, strict=True)}
    # Only a misplaced continuation that is actually present can activate the hint.
    links = []
    for i, ((scope, source, page, line), row) in enumerate(zip(coords, rows, strict=True)):
        left = row["text"].strip()
        if not left.endswith((",", "，")):
            continue
        nxt = by_coord.get((scope, source, page, line + 1))
        if not nxt or (i + 1 < len(rows) and rows[i + 1]["label"] == nxt):
            continue
        if max(box.bottom for box in citations[row["label"]].span.boxes) > min(
            box.top for box in citations[nxt].span.boxes
        ):
            continue
        links.append([row["label"], nxt])
    if not links:
        return None
    if len(links) > 8:
        return None
    return dict(
        physical_next_line=links,
        meaning="Each pair gives the next PDF line after a comma, in actual source order. Labels alone "
        "do not show continuity. Never attach a different preceding or following fragment to these lines. "
        "Read the two together, cite both if used, and verify scope. Omit unrelated side conditions. "
        "Location alone does not prove a claim.",
    )
