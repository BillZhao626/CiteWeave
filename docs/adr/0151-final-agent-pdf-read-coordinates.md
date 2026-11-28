# ADR 0151 Final Agent PDF read coordinates

## Status

Experimental and explicitly enabled through `JointPdfReadReceiptTools`.

## Decision

When tools have closed, try the ordinary working set and the closed locator
projection from ADR 0150 first. If neither admits all completed read groups,
allow a smaller final representation for exact PDF lines across at least two
authorized source versions. Require a strict superset of the previously
selected evidence and all observed rows of every completed bound read group.
Keep the existing complete request limit and headroom.

Use the same `E` label, source identity, offsets and exact quote. Encode the
existing physical PDF block identity as its zero-based page index, line and
optional part. The raw receipt and full trace projection retain each evidence
UUID. Bind it to the exact label during verification, and reproduce the full
projection from its tool results. Citation validation and source access still
use the same original evidence identities. Other block types use the existing
working set. This projection leaves source acquisition and semantic grading
under their existing contracts.

## Alternatives and migration

Increasing the cap would affect the same model's latency and comparability.
Dropping the larger read group would leave out already-observed clauses.
Compressing the PDF coordinates retains the exact locator data within the
original cap. No database migration or API schema change is required. Existing
traces retain their original projection versions and remain readable.
