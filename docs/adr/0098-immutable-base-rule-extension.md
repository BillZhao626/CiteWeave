# ADR 0098: Opt-in immutable-base rule extension

Status: Proposed; default unchanged; real final-answer comparison required.

## Problem and evidence

The frozen quality35 H3 0-RTT Pack omitted a complete remembered/default/new SETTINGS rule at the character boundary. The cross-stream Pack omitted HTTP/3 ordered-delivery context at its actual Anchor boundary. Two fixed greedy capacity replays showed why simply raising capacity is insufficient: newly admitted earlier units can displace previously selected late evidence. The second envelope lost original GOAWAY and Probe Window bound quotations. Both greedy profiles failed protection and are closed.

## Decision

Add explicit `rule-extension-v1` only. Keep existing `legacy-v1` and `whole-rules-v1` behavior and defaults unchanged. First execute the exact current `whole-rules-v1` selector against the same actual pool, rank, source versions, atoms and pinned tokenizer. Freeze its complete unit membership, actual anchors, evidence IDs, original text and relative source order. Only then inspect the unchanged rank order for appendable whole units. Never replace an accepted evidence identity, including replacement by a larger overlapping span. Retain original base lineage.

The single fixed envelope is 12 actual anchors, 14 derived units, 80 seed atoms, 4800 seed characters, 1536 seed BGE tokens, 3072 final BGE tokens and 9000 serialized characters. Final atoms remain 96. Per-unit 318-token admission, retrieval pools, BGE scores, source scope and whole-unit derivation are unchanged. This profile adds no model prompt, Judge, new route or quota search. The same global runtime deadline, binding budget and full provider input-byte admission continue to apply.

Store a distinct selector receipt with the original base prompt hash, ordered evidence IDs, unit IDs and actual anchors. Validate it against final immutable citations and selected-unit lineage; documentary and durable PostgreSQL validation must recognize the explicit new profile before its 12-anchor envelope can be accepted. The marker itself grants no setting or source authority. All spans still resolve to the authorized immutable source and exact original offsets. A larger quote cannot silently replace a frozen base ID.

## Current scope and promotion condition

The original two-target criterion was **not passed**. The one local extension replay retained all base evidence and 208/208 originally bound citations across eight actual navigation positions, and recovered the complete H3 rule. Cross-stream still missed its target because the fixed 14-unit extension filled earlier in the unchanged order. This is an unresolved defect; no claim of general impossibility or restored cross-stream answer is made.

The new, narrower hypothesis is H3 final-answer recovery while protecting all existing complete answers and citations. It requires real H3, cross-stream, GOAWAY and authentication product answers and explicit assessment of correctness, completeness, Claim Support, runtime and cost. Pack coverage and synthetic tests cannot establish task PASS or default promotion. Do not add capacity, ordering, member-selection or prompt variants merely because this policy leaves cross-stream unresolved.

## Alternatives and limits

Keeping the old profile retains known omissions. Greedy widening is rejected due demonstrated non-monotonic evidence loss. Gold-aware targeting, rank replacement and further quota tuning are not adopted. Extension may require extra exact-text tokenizer acquisitions because the existing optimistic batching pass stops at the nested base finalization; the verified cache still measures exact missing texts under its original 128-text/512KiB bounds. No latency or cost improvement is asserted.

## Migration and rollback

No durable schema, source normalization, evidence offset, task semantics or data migration changes; no Alembic migration is required. New receipts remain ordinary Pack decisions. Roll back by selecting the existing profile and its matching Anchor setting. Historical runs are not rewritten, and existing citations and Provider requests are not replayed.
