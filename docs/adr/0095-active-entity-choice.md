# ADR 0095: verified active entity choice after partial correction

Status: opt-in Development candidate; real final answer verification required.

The actual partial-correction sequence retained two entities, then correctly
asked for clarification of a pronoun. On the next turn, the user explicitly
withdrew one entity and the Interpreter selected the surviving existing state
identity. Its original draft still returned CLARIFY because it did not name the
stored ambiguity as a correction. Merely clearing that ambiguity would also
misapply the raw `return` operation to active partial state and retire unrelated
constraints. The original model response and all original Runs remain unchanged.

Add an application operation behind `interpretation_active_choice=False`.
First validate the original draft using every existing source, fact, scope and
state guard. Only a durable typed multiple-candidate ambiguity whose alternatives
are current active entity identities can be narrowed. Explicit current
corrections must leave exactly one verified existing identity in every pending
bundle. The draft must select that same identity; its value must occur exactly
once in the current question. Revalidate every stored alternative, including
the withdrawn identity, under the original provenance validator. Mixed intent,
unresolved references, legacy free text, missing or multiple survivors, new state
writes, topic/task changes and actual inactive-topic returns are ineligible.

For an eligible operation, retain the exact facts, rewrite, navigation and scope.
Apply an active-state `continue` operation and retire only the explicitly
withdrawn entities and the proven resolved ambiguity identities. This is an
application decision, not a claim that the Provider declared these corrections
or that contextual intent proves protocol truth. The unchanged interpreter and
state reducer validate the effective draft; PostgreSQL acceptance revalidates
and publishes the same draft used for retrieval and generation.

Before using the effective draft, persist an exclusive, fsynced operation receipt
containing original/effective drafts, original response hash, context identity
and the exact candidate-reduction proof. Audit failure stops publication. The
raw Provider wire and optional full context receipt remain unchanged. The
receipt is ignored local evidence; PostgreSQL remains business authority.

Rejected alternatives: relaxing corrected-fact/source checks, automatically
clearing all ambiguity, interpreting arbitrary natural-language corrections in
application code, and applying `return` bulk deactivation to this active choice.
No Memory service, framework, database/API schema or migration is added.
Disable the flag to restore the original behavior. No prompt change or extra
Provider call is introduced. Deterministic success does not establish complete
answer quality; fresh multi-turn execution and ambiguity/return protection are
required before promotion. Gold, Grant, historical records and release gates
are unchanged.

The real quality41 ambiguity reply used legal history-origin aliases rather
than StateItem IDs for its two candidates. Preserve that original bundle. A
history-origin entity candidate may participate in the closed-set proof only
when its already core-validated source/kind/value resolves to exactly one current
active entity entry in the same scope, also present in the authoritative previous
state. Zero or multiple matches remain unresolved. Explicit state-ID validation
is unchanged. Record each alias source/value and resolved existing StateItem ID
in the operation proof; do not rewrite raw candidates, add facts, choose sources,
or fabricate corrections. Local proof is not a recovered real third-turn answer.

The actual quality43 response declared the same existing client fact directly
and through a retain action. The core validates both original facts and then
deduplicates equal identities in first-occurrence order. The operation's final
preservation check uses that same canonical sequence instead of rejecting the
core's normal deduplication. Original/effective drafts retain both declarations;
different values, source identities, StateItem IDs and withdrawn facts still
undergo every original validation. This changes no authority, schema, migration
or default flag. The observed third-turn clarification remains historical fact;
local replay alone does not establish a recovered final answer.

In quality44, the model selected the stored ambiguity's actual source as well
as the retained entity's source. The early relevance check rejected that choice
before the existing application operation could prove its use. With the same
opt-in capability enabled, defer only unexplained selected-source checks until
the complete original draft has been decoded and the closed-set operation has
been proved under core validation. Every selected source must be accounted for
by an actual fact origin or an actual correction relation in that operation's
validated delta. Missing origin selections, unrelated sources, mixed ambiguity
and ineligible operations remain errors. Return the original draft; the runtime
still must fsync its raw-bound operation receipt before applying any change.
The existing validated-provenance clarification profile is unchanged. This is
provenance phase ordering, not permission to fabricate a fact or drop a source;
no prompt, schema, database migration or default change is involved.
