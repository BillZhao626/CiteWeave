# Preserve independent citation spans inside a complete reading context

2026-12-13. UI/source-reading change, separate from the CW-01 model experiment.
No durable schema migration or generation/retrieval/state change.

The original1280×720 workspace gave the answer238px and placed part of the input
below the viewport. Condense routine headings/configuration while preserving
the existing design system, identity, source-scope controls and inspection views.
The verified final reading region is428px with a visible composer. Evidence stays
closed by default and opens as a non-modal reader with resize, original PDF zoom,
page navigation, keyboard close and originating-citation focus restoration.

First implementation evidence: actual E21 is a91-codepoint line block. Showing
its full canonical block still omits the sentence continuation in E22. Do not
rename that fragment a complete paragraph. The final read-only endpoint uses
the authorized READY version, its durably PUBLISHED index and PUBLISHED structure,
then reads the parent membership in its existing order. It validates every
original block/span with the same source/version/scope/hash/quote/geometry
identity checks. It returns at most160 original blocks, an explicit boundary
and independent canonical block identities. Corrupt/missing members fail closed.
Unstructured READY sources retain the block/original-file fallback. No index or
partial canonical representation is exposed before the durable READY commit.
Previously PUBLISHED indexes now marked SUPERSEDED remain eligible for their
authorized immutable version, preserving older accepted citations. BUILDING is
rejected; a superseded index is not treated as an unpublished attempt.

The browser only colors exact intervals from this accepted answer's citation
list. Nearby source text is reading context, never a newly supported assertion.
Source line breaks are retained as separate blocks. E21 and E22 keep their own
offsets and PDF boxes. Unicode codepoint slicing avoids UTF-16 offset drift.
Multiple/overlapping citations retain all identities. Clicking a passage mark
returns to its actual original location; it does not manufacture a broad quote.

Alternatives rejected: joining PDF.js extracted strings would create another
normalization/offset scheme; joining quotes alone would omit unquoted conditions;
using a retrieval/gold pack as surrounding original text would substitute a
different object for source reading. The existing immutable published membership
already provides the appropriate bounded order without a new index or model.
Cross-page prose is not automatically merged; the original full PDF remains
available for reading beyond the bounded parent/window.

API impact: one authenticated GET with a Pydantic/OpenAPI response; regenerated
frontend types. No persistent writes, new citation identities, provider request,
new infrastructure or change to document/version authorization. Local/UI checks
include wrong-version404, unauthenticated401, non-READY rejection, member order,
missing/foreign member rejection and exact source text after emoji. Actual GUI01
shows54 blocks/2538 codepoints and six independently retained actual citations.
Its full answer and citation JSON remain unchanged. This is reading-interaction
adoption evidence, not model answer-quality or independent semantic grading.
