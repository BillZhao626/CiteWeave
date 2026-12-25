# 0307 · Read a named section and verify the physical PDF

## Why

A user can ask for two properties of one subject within one file. In the
original handbook example a request for separate retention periods either
asked for another document or returned only the first period. The version
already contained both requested lines. Another failure was visible only
after inspecting the actual page. A browser could place every highlight on a
blank canvas while the server returned a successful HTML fallback for a
missing CMap.

## Decision

Preserve the existing canonical block text, ID, offsets, order, evidence and
version. Use the authored heading where available. For an unclassified PDF
without headings, a single-column page template may provide a reading
boundary. Every page must start with a distinct, short, uniformly positioned
heading taller than all subsequent nonoverlapping lines. Reject incomplete,
nonmonotonic and ambiguous layouts. This projection does not alter ingestion
or search ranking.

Separate a named scope from the requested attributes. An owner must occur in
its own body. Bind an unambiguous lead in the question or inherit the active
scope of the exact source on a referring follow-up. Seek each attribute in
that section. Keep heading and original lines visible together. Report gaps.
Changing a heading must never rewrite a saved answer.

Resolve the stored spans on the server, then check the coordinates against the
canonical block. Send boxes only when a reader opens a reference. Use the
shared PDF component with the authenticated content endpoint. In reading mode
check SHA-256 against the document snapshot before rendering. Keep the loaded
file for the lifetime of that viewer only. Paging, zoom and resize re-render
from those bytes. Suppress stale or uniform citation regions. Always offer
continuous text as an alternative. Checking pixel variation detects a blank
render only. It cannot establish glyph identity or semantic support.

Both web build entry points verify the pinned local PDF.js resources. Sync
only changed files, including the license. Missing assets return a 404 from
the API host. A separate renderer or a remote font CDN would create a second
trust and deployment boundary.

## Consequences

No migration or reindex. Optional reading fields have empty defaults for old
turns. Existing chat uses the shared renderer and retains its existing citation
contract. Reverting the reading entry points leaves audited records intact.
Regression checks include a repeated running header, missing clause, scope
change, historical return, wrong coordinate digest, clipped regions and a
uniform canvas. The original synthetic handbook supports independent manual
inspection of the two source pages. Complex columns, image-only pages and
arbitrary paraphrases remain outside the inference guarantee.
