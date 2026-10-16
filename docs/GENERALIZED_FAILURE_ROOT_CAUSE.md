# Generalized failures and causal evidence

Base: `a530c23`; engineering branch `codex/v03-human-grounded-quality-repair`.
Historical 33-task pilot remains immutable: 20 Accepted, 4 Failed, 8 Unknown,
1 Blocked. The eight Run UNKNOWNs followed completed Provider observations and
invalid interpretation drafts; they are distinct from the later unresolved
Judge transport, which is never resent.

| Observed failure | Root cause and evidence | General invariant / implementation | Verification boundary |
| --- | --- | --- | --- |
| Five signal_conflict UNKNOWNs | Raw interpretation outputs split current compound questions into multiple persistent task facts. The core correctly rejects competing signals. The actual pilot used relevance-v1. | Reuse separate current turn_task and literal history catalogue; relevance-v5 explicitly preserves the full compound instruction, limits persistent signals and avoids redundant current task facts. Existing conflict guards remain. | Compound protocol/material questions, true competing signals and existing role/provenance controls; real verification ongoing. |
| Two quote_occurrence UNKNOWNs | GOAWAY draft adds a word absent from the question; source governance draft requests a nonexistent third occurrence. Neither is safe to repair by guessing meaning. | Exact literal/occurrence instructions, omit unsupported redundant facts. No fuzzy quote matching or semantic rewriting of rejected drafts. | Existing exact origin/occurrence tests and new compound instruction tests; new actual outputs required. |
| Correction unavailable UNKNOWN | Draft refers to a correction item when the required active StateItem identity is unavailable. Current instruction and persistent StateItem correction were conflated. | Reuse typed turn instruction and explicit correction namespaces/catalogue. Current task changes need not fabricate state corrections. | Unavailable correction, forged origin, superseded state and scope controls remain rejecting. |
| Stream-limit prefix Blocked | Raw draft labels a topic shift while inheriting the obsolete direction it is meant to discard. | Distinguish independent restatement from actual inherited dependency; retain rejection of true shift/inheritance conflicts. | Original prefix retained; real closed-loop regression must verify current behavior. |
| Two Agent tool_scope_denied | Existing read-only replay independently identifies agent_context_serialization_bound. Adapter catches all CoreConflict as scope rejection. Compact table still repeats exact quote hashes/audit material under an unrelated per-observation limit. | Measure the actual derived-hash observation, retain quote/atom/window/token bounds and complete-request headroom. Classify internal bounds as ERROR. Roll back remembered citations on failed reads. | Budget vs authorization negative controls and exact observation reconstruction; tool success alone is not final completion. |
| Two Agent CITATION_ID_INVALID | Raw final answers use parenthesized E-label groups while declaring actual observed IDs; strict inline parser rejects presentation. | Opt-in normalization of whole, unambiguous label groups within the actually observed and currently visible whitelist. Preserve raw text, replacements and immutable evidence/version identities. | Unknown, malformed, ambiguous, wrong-version and omitted-label controls. Final trace replay checks observed excerpt identity. |
| Evidence present before RRF but missing in Pack | Previous exact trace attribution establishes RRF pool truncation for several necessary ranges, plus distinct initial-union gaps. | Evaluate existing pool60 candidate without changing defaults or injecting Gold into selection. Whole atoms and existing physical/semantic boundaries remain authoritative. | New actual Pack coverage is diagnostic; coverage is not semantic support. Initial-union gaps are not fixed merely by enlarging the pool. |
| Ten fixed refusals and RTT contradiction | Several actual Packs support subsets despite whole-question refusal. RTT opening and explanation contradict. | Reuse versioned consistency prompt: preserve supported subsets, state specific gaps, reconcile conclusion/conditions/strength before output. No extra reflection loop or forced guessing. | Actual answer comparison required; test counts and Accepted do not establish correctness. |
| Judge blocked/length-invalid | Redundant bounding boxes dominate inputs; full metric × claim output exceeds 4096 tokens. Historical first geometry-reduced call reaches output length and remains UNKNOWN. | Reversible geometry projection and disjoint bounded metric/unit batches with full output/context/source references. Preserve missing batches in the denominator and source-reference vs actual-context separation. | Deterministic denominator/immutability tests; new actual scoring stability remains separate from Human calibration. |
| Gold scope/role problems | Five Owner decisions distinguish question scope, sender/receiver direction and disputed source rules. | Five versioned candidates through existing contracts; no wholesale dataset rebuild or invented Human approval. | See OWNER_DECISION_IMPLEMENTATION; disputed normative precedence remains Human pending. |

The new grant is independent and bound to the new Owner request, using a
conservative 24-hour issuance window. Old grant validation, journals, reservations,
UNKNOWNs and safety stops remain unchanged. New unresolved transport still stops
the campaign. New code never treats a supplied source excerpt as a tool permission.

Initial verification: 120 focused checks, 16 current quality controls, 29 latest
closure/quality checks and 43 real owned-PG checks passed. These use original
synthetic fixtures for deterministic logic; they do not establish semantic quality.
Configured nine gates passed with 1506 offline tests and 74 frontend tests;
492 integration tests were deselected, including the protected readers. The extra
check_release invocation hit a pre-existing obsolete release identity in
FINAL_OWNER_GOLD_DECISION; that failed receipt is retained.

Real campaign status at initial authoring: 8/8 sources READY, fresh grant issued,
10 targeted + frozen 33 tasks in progress. This document does not yet mark any
P0 real-E2E exit condition complete.
