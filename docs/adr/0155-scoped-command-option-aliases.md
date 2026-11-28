# ADR 0155 Scope-bound command option aliases

## Status

Development candidate. The setting is off by default.

## Decision

For a normal query with several explicit short options and a single authorized
version, resolve exact case-sensitive declarations written as a long option
followed by its short option. Require one immutable declaration per option.
The optional retrieval runs the original query with only those bound aliases
appended when the original Pack has none of the declaration rows. Accept the
fallback only when the new Pack contains every original declaration. The
original question, generation intent, ranking contracts and budgets stay intact.

The receipt binds the exact query projection and each declared source atom.
Publication rechecks the alias mapping against the same current scope and
immutable artifact. Literal declaration presence is only a retrieval coverage
criterion. Semantic support and the actual response require separate review.

## Alternatives and migration

A translation can supply useful foreign-language words but can also change
the intended subject and its evidence. Raising the rerank or Pack limit changes
the cost and affects unrelated tasks. Literal scoped alias lookup is bounded
and uses existing stores without a migration or a new index format.
