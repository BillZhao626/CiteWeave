# ADR 0089: Opt-in state writes from declared contextual facts

Status: implemented, default OFF; real E2E and answer benefit NOT_VERIFIED.
2026-10-22. No durable schema migration or new memory platform.

## Actual cause and ownership

In quality31's fact-ID TCP persistence probe, the actual Interpreter returned
`facts=[]` but proposed topic and constraint `put` objects with invented UUIDs.
The domain correctly rejected `interpretation_state_provenance_missing`.
The other interaction omitted explicit persistence altogether. An originless
state write cannot supply its own factual authority, even if its text occurs
in the question. Original raw replies and failed Runs remain unchanged.

The application owns state identities and conversion. Requiring the model to
repeat fact kind/value in another free object and supply a UUID adds an avoidable
cross-field consistency task. This independent root differs from inherited
fact selection, evidence retrieval and generation correctness.

## Decision

Add `interpretation_state_writes=false`, initially restricted to relevance-v10.
Under the opt-in only, `put` uses `{fact_index, key, replaces}`. The index refers
only to this reply's explicit `facts` array, never `turn_task`, references or
ambiguity candidates. Facts retain their complete current origin or existing
inherited-fact representation. The separate fact-ID opt-in may compose with it:
existing F-ids materialize first, state-write references second.

Validate referenced fact shape and exact current occurrence or existing typed
catalogue identity. Derive the original state kind/value from that fact and use
a turn-scoped UUID5 over its complete identity, key and replacement IDs. Indices
are zero-based strict integers; out-of-range, absent facts, unknown origins,
additional kind/value/UUID fields and legacy free writes are rejected. A put
never creates or repairs a fact. Empty facts with any put remains invalid.

Generated IDs are proposed draft identities, not writes. The original relevance,
scope, Head, provenance, active state, correction/replaces, return and ambiguity
guards still run; original reduce_state validates identity/key conflicts before
the acceptance transaction may persist anything. Duplicate puts are not silently
deduplicated. The original mapping permits only topic/entity/constraint state
kinds. State IDs and correction IDs remain distinct namespaces. Raw Provider
output remains retained separately from the materialized domain draft.

An explicit wire contract and closed Schema communicate this representation
change. The existing Prompt, validators and opt-out messages remain unchanged.
No default promotion follows from deterministic tests or Runtime ACCEPTED.

## Alternatives and boundaries

Inferring facts from put, silently dropping invalid puts, auto-correcting
relations, relaxing provenance and asking for additional free UUIDs are rejected.
A broad memory redesign and unrelated Agent/framework changes are unnecessary.
The adapter cannot guarantee that a model will declare the intended facts or
request persistence, nor that the final documentary answer is correct.

Targeted regression checks cover current occurrence, empty/invalid references,
inherited origin and source selection, corrected-source rejection, explicit
partial correction/replaces, unresolved competing entities, return, stable IDs,
duplicate writes and unchanged opt-out wire. Real small-sample E2E must establish
actual retained history, final answers and protective behavior before promotion.
Rollback is disabling the opt-in; accepted historical state remains immutable.

## Quality32: precise current partial-correction guard (2026-10-22)

The state/control candidate actually retained two entity StateItems and a typed
RFC-version constraint at T1, then correctly published a two-candidate CLARIFY
at T2. T3 selected the still-active client StateItem, explicitly corrected the
server StateItem and old ambiguity, and retained the actual T1 version constraint
as a typed history fact. The original guard rejected
`corrected_binding_cannot_reactivate`: it treated every history fact without a
StateItem ID as reactivation whenever any item from that source was corrected.
The constraint was not the corrected entity. Its value/kind/source had already
passed the unchanged provenance validator.

Correct this general predicate: an explicit StateItem binding still matches its
exact corrected ID; a verified history fact without a StateItem ID matches only
a corrected entry of the same derived state kind and exact value from the same
source. A different item correction does not revoke every fact supplied by that
source in the current draft. Same-kind/value history reactivation remains denied.
No correction, relation, fact or origin is inferred, rewritten or auto-added.

This applies to the core guard rather than one wire profile, since it corrects
the identity comparison for all already-validated drafts. The independent guard
for previously committed superseded sources remains unchanged, including its
requirement for explicit active StateItem identity on partially corrected older
sources. Scope, Head, correction availability, ambiguity, source closure and
reducer checks remain authoritative. Exact original quality32 context/raw replay
and synthetic positive/negative state transitions establish domain behavior;
they do not create a new Run, final answer or formal quality score.
