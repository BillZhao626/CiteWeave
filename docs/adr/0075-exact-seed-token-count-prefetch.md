# ADR 0075 — Opt-in exact seed token-count prefetch

Status: experimental navigation-v6, 2026-10-19. Default off. Actual controlled
selection equivalence verified; pre-selection binding failure and answer-quality
gaps remain. NOT_READY for paid/final33 validation.

V5 controlled retrieval reaches the existing binding/selection deadline. One
actual GOAWAY position spends1.656seconds binding evidence, leaving344ms for
selection; eight successive count probes exhaust it. Lower-memory instrumentation
still records five failures across36 positions. Do not raise the2-second limit,
drop source validation, estimate token counts or publish a partial unit as full.

Add `select_seed_batched` only for complete seed-only material and at most60
candidate units. Explore the existing greedy selector on copies of candidate
state, using an optimistic internal count only to discover possible exact prefix
texts. The exploration always raises a private stop at finalization, before any
EvidencePack construction. Its counts have no receipt or scoring authority.
Bound this plan to128 unique strings/512KiB. Failure to establish this boundary
rejects the operation; no speculative Pack can become visible or durable.

Fetch real counts through the existing ContextTokenizer, which verifies the
pinned contract/tokenizer identities, complete text hashes and nonnegative integer
counts. Existing20-text/128KiB HTTP batching remains. Rerun the ordinary selector
on actual candidates, using only these verified exact-text counts. A real token
rejection can change the explored path; count every missing exact text normally.
Cache exact strings only within this selection, at most128 entries/512KiB, with
bounded eviction. Preserve duplicate request order. Never cache an optimistic
count, mask a transport/protocol failure or assume one prefix fits another.

The selected Pack, source gaps, citation identities, candidate reasons, byte/atom/
token limits and original failure propagation stay authoritative. The unchanged
deadline includes exploration and prefetch overhead. No Provider request, source
evidence or final answer is invented. Actual count work/cache reuse is separately
recorded in a local stage, not in an altered source quote or semantic grade.

The new explicit navigation-v6 profile combines v5 with this counting strategy.
`structural_navigation_batch_seed_counts` defaults false, requires explicit unit
retrieval, is recorded in evaluation configuration and reset on exit. Existing
profiles retain their old behavior. No business schema, public API, migration,
upstream circuit bypass, new infrastructure, publication or budget authority.

The private prototype had24 authored pairs yielding48 completed exact Pack outputs,
including token rejection/backtracking, plus a no-output failure control. Its
original48-controls label is corrected in a separate hash-bound receipt. Nine
actual pinned local Tokenizer pairs preserve Pack/candidate state and reduce
token-count HTTP requests64to14. Direct local transport in that check did not
exercise the product Circuit or prove latency. Applied tests additionally cover
state isolation, no speculative Pack construction, actual invalid/failed counts,
prefetch bounds, empty material and unchanged navigation/anchor observations.

Real corpus controls must hold actual prior queries and v5 retrieval limits fixed,
vary only batching, alternate arm execution order, retain every failure and
compare exact selector input commitments. Only equal-input pairs can establish
exact selection equivalence; independent Dense/BM25 tie changes are separate.
No small authored control or fewer HTTP calls establishes complete task quality.
Necessary-aspect tradeoffs, geometry cost, Agent behavior, fresh33x2, actual Human
decisions and isolated Test remain outstanding. This ADR does not approve release.

Actual control12 alternates arm order over36 prior real navigation turns. Baseline
v5 completes36/36 and v6 completes35/36; the failed first v6 arm exceeds the2-second
binding budget before entering the selector. Deeper cache/memory attribution is
not established. All35 complete pairs commit to identical selector inputs and
produce identical full Packs/candidate states. Their selector-level count()
invocations total403to35 (median11to1) and measured selector-stage medians437ms to
141ms. Actual HTTP attempt totals were not captured in this corpus control;
ContextTokenizer batching/ModelGateway retries must not be inferred away. This
does not establish improved end-to-end success or task quality. See the complete
36-position table and explicit missing assessments in
`docs/V030_SEED_TOKEN_BATCHING_CONTROL_REPORT.md`. All425 runtime source files
remain byte-identical through execution; original process exit is NOT_AVAILABLE
after its handle expired, with actual terminal/cleanup receipts retained.
