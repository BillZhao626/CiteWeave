"""Explicit offline parser projection; never confuses it with a durable index hit."""

from citeweave.evaluation.telecom_dataset import SourceRange
from citeweave.evidence import digest

GLYPH_EXPANSIONS = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}


def expanded(text):
    # The page adapter's pdfplumber extraction expands these seven typographic
    # ligatures. No general Unicode normalization, case folding or edit matching.
    return "".join(GLYPH_EXPANSIONS.get(c, c) for c in text)


def project_clause(original, source_block, product_blocks, *, source, parser_revision, canonical_sha256):
    """Map every non-whitespace codepoint, with no fuzzy or case normalization.

    The page extractor synthesizes whitespace; product glyph blocks retain glyph
    codepoints. This explicit derivative projection keeps original Gold intact.
    It is not evidence of PG ownership/READY, Qdrant membership or semantic truth.
    """
    if (
        original.source_id != source.id
        or original.source_version != source.version
        or original.source_sha256 != source.sha256
        or original.block_id != source_block.id
        or original.page_number != source_block.page
    ):
        raise ValueError("projection_original_source_identity_mismatch")
    quote = source_block.text[original.start_offset : original.end_offset]
    if digest(quote) != original.quote_sha256 or original.end_offset > len(source_block.text):
        raise ValueError("projection_original_quote_mismatch")
    selected = [
        b for b in product_blocks if {box.page_index + 1 for box in b.boxes} == {original.page_number}
    ]
    if any(b.source_sha256 != source.sha256 for b in selected):
        raise ValueError("projection_product_source_mismatch")
    # Only parser-inserted/retained whitespace differs. All other characters,
    # including punctuation, case, line labels and negations must match exactly.
    target = "".join(c for c in expanded(quote) if not c.isspace())
    positions = [
        (b, i, part)
        for b in selected
        for i, c in enumerate(b.text)
        if not c.isspace()
        for part in expanded(c)
    ]
    glyph_text = "".join(c for _, _, c in positions)
    if not target or glyph_text.count(target) != 1:
        raise ValueError("projection_exact_unique_glyph_sequence_unavailable")
    first = glyph_text.index(target)
    matched = positions[first : first + len(target)]
    result = []
    for block in selected:
        offsets = [offset for candidate, offset, _ in matched if candidate.block_id == block.block_id]
        if not offsets:
            continue
        start, end = min(offsets), max(offsets) + 1
        result.append(
            SourceRange(
                source_id=source.id,
                source_version=source.version,
                source_sha256=source.sha256,
                parser_revision=parser_revision,
                canonical_sha256=canonical_sha256,
                block_id=block.block_id,
                page_number=original.page_number,
                start_offset=start,
                end_offset=end,
                quote_sha256=digest(block.text[start:end]),
            )
        )
    if (
        "".join(
            c
            for span in result
            for b in selected
            if b.block_id == span.block_id
            for c in expanded(b.text[span.start_offset : span.end_offset])
            if not c.isspace()
        )
        != target
    ):
        raise ValueError("projection_codepoint_proof_failed")
    return result
