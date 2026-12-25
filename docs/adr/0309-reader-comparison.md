# 0309 · Comparing ordinary documents by complete sections

## Problem

For an open question about what changed, two independently ranked snippets
can return the two document titles. A matching title alone says very little
about time, conditions or unresolved decisions. Picking a sentence in each
file can also silently discard a qualification in the next paragraph.

## Decision

For exactly two selected, unclassified PDF or DOCX versions and an unscoped
passage comparison, try the authored section structure before excerpt
selection. Require an exact, unique, trimmed heading in each document.
Retain complete paragraphs, including short exceptions. Reject nested or
partial sections, table boundaries, hidden content and ambiguous headings.
Reordering does not break the match. Prefer changed wording. Limit the
quick comparison to six sections of at most six paragraphs and 3,200 body
characters per document in total. Skip whole sections and report the count
outside the selection. Other tasks use the existing selection routes.

Each pair is a reference to two immutable headings. Each body paragraph
retains its own original and conditions. Reconstruct the pairs, claims,
ordering, equality and any supported arithmetic from resolved excerpts
before returning a saved result. The UI keeps the two selection labels
stable. They express neither priority nor chronology. Numerical differences
use the existing checked operands. The viewer can switch between those
operands and inspect their respective originals.

The compact navigation may show one pair of whole, short paragraphs per
section. It requires a unique shared sentence opening and a single possible
paragraph pair, or a validated calculation. This is a reading shortcut.
The detailed view retains every selected paragraph even when the shortcut
is ambiguous or absent. Do not treat a shared prefix or textual difference
as a semantic judgment, a new policy or an approval.

## Alternatives and rollback

A token edit script helps locate changed text but cannot establish whether
an exception now applies to a different subject. Semantic matching across
renamed headings would need evidence for both the subject and scope.
Dedicated re-ranking and extra generation are unnecessary for this route.

The API adds an empty-by-default list to the saved JSON model. There is no
new index, duplicated document body or database column. Old answers retain
their original evidence. To stop producing new section comparisons, bypass
the alignment call in compose while retaining deserialization, integrity
checks and rendering for existing answers. Do not silently down-convert a
saved comparison to independent snippets.
