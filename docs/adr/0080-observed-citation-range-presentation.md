# ADR 0080: Versioned presentation of observed citation ranges

Status: Opt-in deterministic repair; fresh E2E effect NOT_VERIFIED (2026-10-20).

The actual control14 cache must-understand first turn returned single-bracket ranges
such as `[E1–E11]`. All members existed in its actual EvidencePack, but the existing
groups-v1 adapter did not recognize ranges. Final citation validation rejected the
answer and blocked the remaining conversation. The original raw response and BLOCKED
run remain immutable. Existing accepted answers using `[E6]-[E12]` also bound only
the endpoints; other source text must not retroactively be counted as cited support.

Add the explicit `observed-groups-and-ranges-v2` presentation setting. It recognizes
inclusive ranges inside one bracket pair or between two bracket pairs, using ASCII,
en or em dashes. Before expanding, require a positive ascending length no greater
than the observed whitelist size; then require every intermediate label. Each label
retains its exact evidence/version identity. Unknown, reversed, ambiguous or mixed
malformed references still fail closed. No quote, scope or semantic acceptance guard
is weakened, and no Gold or unobserved source supplies a missing label.

The adapter records raw text, normalized text hash, exact offsets, replacement and
all original evidence/version identities. Citation syntax validity does not certify
semantic support. The original model output is retained separately from rendered
accepted output. Normalization still requires the existing explicit diagnostic
observer before dispatch. Provider input, model, prompt, tokens, attempts and deadline
are unchanged; this is an output representation change, not an LLM Judge rewrite.

Legacy groups-v1 and production strict-inline defaults remain unchanged. Existing
Agent profiles still call the old default normalizer. The release runner permits
explicit v2 selection for a future frozen candidate. No business schema migration.

Alternatives: a new model retry costs an additional dispatch without fixing the
deterministic parser gap; accepting only range endpoints silently drops referenced
middle spans; treating missing labels as available invents evidence. A broader citation
grammar or rendering framework is unnecessary for these two unambiguous observed forms.

Validation must include the original failed response replay, exact identities for all
range members, missing-middle/huge/reversed rejection, unchanged old behavior and raw
audit preservation. Fresh multi-turn execution and final-answer quality remain required
before claiming E2E recovery or promoting a release candidate.
