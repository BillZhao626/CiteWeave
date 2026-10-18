# ADR 0073 — Unique-anchor complete-unit selection

Status: accepted for opt-in controlled retrieval, 2026-10-19. Defaults off;
actual retrieval and answer effectiveness remain unverified until new receipts.

Actual frozen and controlled navigation traces show that six selected derived
units can refer to fewer than six real child anchors and leave substantial seed
byte/token headroom. A complete RTT conjunction can reach BGE rank four in its
route and combined rank ten, then be rejected solely by the six-unit count. The
durable citation contract instead limits actual child anchors to six.

Add explicit seed-only selection parameters allowing at most twelve complete
derived units over at most six actual published child anchors. The caller must
declare the profile and each unit's anchor must exactly match its actual row ID.
Reject fabricated/missing anchors, a seventh anchor and an unbounded unit limit.
Independent seed byte, atom and token checks remain authoritative: 64 seed atoms,
3200 original characters, 1024 seed token proxy; 96 final atoms, 6400 serialized
characters and 2048 final token proxy. Do not truncate an over-budget unit.

The existing default selector keeps its four/six-unit behavior and unchanged
selection ordering. Existing BGE pool, pair limits, route scopes and source quota
ordering remain unchanged. No new score or case/Gold heuristic chooses evidence.
After selection, derived units bind back to actual children through the existing
identity-checked unit projection. Assert at most six final durable anchors and
record the separate derived-unit and actual-anchor limits in the Pack trace.

The explicit `navigation-v4` profile binds route-only v10, conjunct grouping and
unique-anchor selection. Earlier profiles and all released flags remain unchanged.
Allowing twelve units requires the explicit anchor profile and disables Parent
expansion; ordinary callers cannot silently widen their selection cap.

Alternatives rejected: raising the durable six-anchor limit; increasing bytes or
tokens to hide inefficient unit accounting; treating multiple groups on one child
as unrelated anchors; question-specific selection; accepting clipped fragments;
reclassifying prior count-limit omissions as successful actual context.

Tests cover default behavior, complete extra units over shared anchors, sixth/
seventh-anchor boundaries, derived-unit ceiling, seed/final byte/token limits,
forged row identity, caller enablement and real-child trace binding. The controlled
retrieval comparison must keep grouping and routes fixed, varying only the anchor
selection mode, and retain failures. Neither synthetic tests nor source-range
counts establish task-level semantic success. Fresh generation is separately
required. No old output or final33 score is rewritten.

No business schema, public operation or default activation. The existing persistent
paid authority and narrower per-task ceiling remain in force; this profile does
not grant any additional budget or release approval.
