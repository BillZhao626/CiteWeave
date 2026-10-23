# ADR 0096: explicit existing-state actions in the Interpreter wire

Status: default-OFF Development candidate; no final-answer quality claim.

The real quality38 partial-correction draft simultaneously selected the withdrawn
server as a contextual fact and declared a correction of the same state item.
Rejecting that conflicting draft was correct. The active-choice operation in
ADR 0095 cannot legally recover it: that operation first requires a valid draft,
then proves that explicit withdrawals leave one existing choice. Filtering out
the conflicting fact would change the actual model decision and hide the defect.

Introduce the opt-in `existing-state-actions-v1` wire interface. Each offered,
active topic/entity/constraint StateItem ID has at most one declared action:
`retain` or `withdraw`, together with an exact current-question mention and its
occurrence. An action carries neither a model-authored value nor source. The
application resolves those fields from the same validated bounded working-state
projection. `retain` appends that exact fact; `withdraw` appends that exact item
correction. The original response stays unchanged in its existing raw receipt.

In this interface, `retain` can select an active-state fact without repeating
its source and value. Existing legal state-origin facts remain accepted, including
an identical fact also materialized from retain; all original declarations stay
in the draft and the unchanged core validates each before its own deduplication.
Duplicate corrections move into `withdraw` actions. Current facts and independent
historical typed signals keep their original representation. Reference
and ambiguity candidate sets stay explicit, including multi-candidate sets. A
state ID repeated across actions, a duplicate legacy correction, or a withdrawn
binding in any actual fact/candidate is rejected. This includes same-ID bindings,
same-kind/value aliases from the introducing historical source, and a current
declaration of the withdrawn value. Nothing is silently removed or deduplicated
to manufacture a valid interpretation. The helper does not add `relevant_sources`.

Materialize after optional fact-ID selection, so aliases are resolved before
conflict checks, and before declared-fact state writes. Existing model-authored
facts retain their array positions. A `put.fact_index` must refer to an original
fact: appending a retained fact cannot legalize an otherwise invalid index.
With no active state a reply can use `state_actions=[]`, current facts and the
unchanged indexed writes. The feature is disabled by default; disabled calls
return the same raw input without parsing or adding guards.

This conversion does not decide topic transitions, retire ambiguity, infer a
correction from prose, or assign documentary truth. Every materialized reply
still passes the unchanged relevance, source, scope, head, core interpretation
and acceptance checks. A remaining genuine ambiguity still returns CLARIFY.
Only the separate ADR 0095 closed-set proof may produce its audited active-choice
operation. True inactive-topic return remains governed by the original core.

Rejected alternatives: deleting the withdrawn fact from an invalid reply,
relaxing source/conflict checks, treating all prior questions as verified facts,
automatically selecting one reference candidate, or adding a Memory service.
No API/database schema change or migration is required. Roll back by disabling
the new wire capability. Source material, Gold, historical Runs, grant limits
and release gates do not change. Synthetic tests prove only representation and
state invariants. Actual original three-turn execution, a correct third-turn
answer, and ambiguity/return protection remain required before promotion.

The quality41 real ambiguity turn exposed an unnecessary compatibility failure:
the first implementation rejected every direct state-origin fact, even when its
identity/source/value were legal. Remove that new blanket restriction and its
Schema ban; keep all raw facts, append actual retain facts, and keep rejection of
all withdrawn-ID/state/history/current aliases. The frozen actual wire and exact
history/outline replay now reach genuine CLARIFY without new calls. This proves
only compatibility, not a recovered third-turn answer. Its actual stored
ambiguity candidates have history origins without state IDs. The separate
ADR 0095 proof can resolve such an alias only by a unique actual active
source/kind/value match in the authoritative previous state, retaining the raw
bundle and revalidating its original typed fact provenance. Each resolved
identity is recorded in that proof; zero/multiple matches stay unresolved.

The completed quality42 protection sequence exposed a second representation issue: an original correction and a withdraw action named the identical existing ID with the exact same current mention. Treat this specific duplication as one idempotent withdrawal. Preserve the original correction and every raw fact, validate both declarations against the active identity and current quote, and retain rejection of different mentions, retain/correction conflicts, duplicate actions and withdrawn fact aliases. Before application use, persist a separate raw-bound conversion receipt. This does not invent a correction, clear conflicting facts, or change source/Scope/return authority. The original quality42 UNKNOWN stays immutable; only a new uniquely authorized real sequence can establish final-answer recovery.

The quality47 original H3 task stopped before retrieval because an otherwise
independent legacy reply omitted the extension's empty action container. Permit
that omission only when `shift` and `none` are explicit, the complete current
question is the current-origin turn task, and sources, facts, references,
ambiguities, writes and corrections are all explicitly empty. No action identity
or fact is added. The unchanged core still validates scope, head, navigation
and the declared topic transition. Contextual/return/correction replies, missing
controls and null or malformed arrays remain rejected. This is not a new fact
selection or partial-correction rule. The offered Prompt and Schema still ask
for an explicit array; keep the original reply and fsync a separate
`validated-independent-empty-actions-v1` conversion receipt before use. A local
conversion does not repair the historical UNKNOWN or prove a correct final
answer; fresh normal product execution is still required.
