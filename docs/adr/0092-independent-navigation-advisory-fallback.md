# ADR 0092: independent-question navigation advisory fallback

Status: opt-in Development challenger; default OFF, no quality promotion.

The quality35 cache-auth-stale and control-stream real provider replies contain
four and five routes despite the actual v10 schema and system instructions
limiting navigation to three. Both replies are valid in every other schema
field. The provider calls completed; application validation correctly rejected
the original wire. This is a model contract-adherence failure, not a missing
schema parameter or a proved transport failure.

`interpretation_route_fallback` permits one separate application decision only
for v10, a unique route-count error, and an independent current question. Every
proposed route is still checked for shape, offered alias, ASCII query, length
and duplication, including items beyond the third. The original and materialized
JSON must have unique keys and stay within the existing history byte bound.
Sources, corrections, references, ambiguity, return, state writes and non-current
facts cannot use this recovery. Existing intent, literal, provenance, head,
scope and domain checks remain authoritative; the final decision must be
`USE_ORIGINAL` with the complete original question and unchanged scope.

The original provider wire remains rejected. A distinct receipt records its
hash, schema error, all rejected routes and the application fallback; raw text
remains unchanged in the context receipt. The application uses the existing
empty-navigation behavior. That means ordinary whole-question structural
Dense/BM25/BGE retrieval, rather than selecting the first three routes or
running scoped NavigationRetriever queries. It can lose useful retrieval
vocabulary; runtime recovery does not prove answer recovery.

Rejected alternatives: expand the route cap; truncate to the first three;
repeat the prompt; retry the paid request; silently accept a repaired provider
wire. None is required to apply this explicit advisory-unavailable policy.

There is no durable schema migration, source identity change, prompt change or
new service. Disable the flag to restore the original rejection behavior.
Before promotion, compare actual complete answers on the failures and existing
correct tasks. Do not treat local guard tests, an accepted runtime or Citation
Hit as final-answer quality improvement.
