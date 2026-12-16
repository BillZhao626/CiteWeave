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


def located_rows(evidence):
    """Validate the binding before using coordinates in either presentation."""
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
    return rows, citations, coords


def excerpt_text(evidence, *, examples=False):
    """One immutable PDF, full glyph lines only. Keep every citation label.

    The published pack remains in retrieval order. Only its presentation in the
    Writer request changes. A gap splits an excerpt even in a single parent.
    """
    original = evidence.pack.prompt_json
    body = json.loads(original)
    if (
        set(body) != {"sources", "source_gaps", "evidence"}
        or len(body["sources"]) != 1
        or body["source_gaps"]
    ):
        return original
    located = located_rows(evidence)
    if located is None:
        return original
    rows, citations, coords = located
    if any(set(r) != {"label", "source", "text"} for r in rows):
        return original
    source = body["sources"][0]
    if source.get("source") != "S1" or source.get("version") != str(coords[0][0].revision_id):
        return original
    groups = []
    last = None
    for (_, _, page, line), row in sorted(zip(coords, rows, strict=True), key=lambda pair: pair[0][2:]):
        boxes = citations[row["label"]].span.boxes
        if last is not None and last[0] == page and last[2] > min(b.top for b in boxes):
            return original
        if last is None or last[:2] != (page, line - 1):
            groups.append(dict(source="S1", page=page + 1, from_line=line + 1, lines=[]))
        groups[-1]["lines"].append([row["label"], row["text"]])
        last = (page, line, max(b.bottom for b in boxes))
    if examples:
        links = [labels for group in groups for labels in example_starts(group["lines"])]
        if not links:
            return original
        body.update(evidence=groups, layout=EXAMPLE_LAYOUT, example_starts=links)
    else:
        if len(groups) == 1 and [r["label"] for r in rows] == [k for k, _ in groups[0]["lines"]]:
            return original
        body.update(evidence=groups, layout=EXCERPT_LAYOUT)
    payload = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return payload if len(payload.encode()) < len(original.encode()) else original


EXCERPT_LAYOUT = (
    "Each excerpt lists consecutive PDF lines as [label, original text]. "
    "Labels are citation IDs, not source order. Cite like [E1]. Excerpts may have gaps. "
    "Keep each rule or output with its own subject or command. Do not fill gaps from another example."
)


EXAMPLE_LAYOUT = (
    "Consecutive PDF lines [label, original text]. Each example_starts triple locates "
    "the program, input and first output line of one example."
)


def example_starts(lines):
    """Locate labelled records within a single verified run. Never execute text."""
    for a, b, c in zip(lines, lines[1:], lines[2:]):
        if (
            re.match(r"^(?:program|command|expression):\s+\S", a[1], re.I)
            and re.match(r"^input:\s+\S", b[1], re.I)
            and re.match(r"^output:\s+\S", c[1], re.I)
        ):
            yield [a[0], b[0], c[0]]


def line_links(evidence):
    """A line number locates a neighbour, never a premise or a missing predicate."""
    located = located_rows(evidence)
    if located is None:
        return None
    rows, citations, coords = located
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
