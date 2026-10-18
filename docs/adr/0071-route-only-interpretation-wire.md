# ADR 0071 — Route-only interpretation wire

Status: accepted for opt-in Development, 2026-10-18. Default interpretation remains
`relevance-v1`; natural-language format effectiveness is not yet verified.

Both frozen cohorts contain product UNKNOWN results caused by a redundant
`lexical_hint` exceeding 120 characters. The actual Provider responses completed;
the old strict parser correctly rejected them. When published-node routes are
present, this second representation is not used by retrieval, yet it can prevent
the whole original task from reaching retrieval. Old runs and raw bytes remain
unchanged, with no resend, truncation or reclassification.

Add explicit `relevance-v10`, whose closed wire contract contains the same current
instruction, history/provenance, ambiguity/correction and navigation route fields,
but no `lexical_hint`. Search vocabulary exists only inside at most three route
objects. Each query retains its ASCII/120-character bound and offered-alias guard.
If routes are empty, use the complete original question with the existing authorized
structural retrieval fallback. An internal empty hint preserves the existing
Navigation interpretation DTO without representing invented model output. The raw
v10 wire and prompt schema have no hint field; undeclared hints are rejected.

Reuse all existing typed history fact catalogue and exact current literal checks.
Selecting old context still requires declared origins; absent historical facts
cannot be invented. Scope and immutable source authority do not come from routes.
The runtime explicitly loads the published catalogue for v10, and the opt-in
`navigation-v3` campaign binds v10 plus conjunct-list selection in its manifest.
The released default and v8/v9 raw schemas remain unchanged.

Alternatives rejected: silently truncating an old hint; ignoring arbitrary extra
fields; accepting malformed old responses as new results; increasing hint length
without addressing duplicated representation; translating the original fallback
question through an unrecorded heuristic. An explicit new wire version makes the
behavior and its limitations reviewable.

Synthetic tests verify the closed schema, exact original instruction/scope,
empty-route original-question fallback, offered aliases, route limits, rejection
of legacy/extra keys and unchanged strict v9 length rejection. These are contract
tests, not model-quality or format adherence scores. Fresh real execution under
the same persistent grant is required before claiming the format failure fixed.

No business schema or public API migration, default activation, paid authority
reset, Human approval or release authorization. Hash-bind prompts/configuration
and new actual outputs separately from the already verified frozen review pack.
