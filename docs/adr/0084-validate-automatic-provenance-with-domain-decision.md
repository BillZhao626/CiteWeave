# 0084 — Validate automatic provenance with the authoritative domain decision

Date: 2026-10-20. Status: opt-in local repair, not promoted and not paid-E2E verified.

Clarify18 used the frozen clarification-v2 candidate in three real multi-turn
pairs. Baseline completed three tasks; candidate completed two and failed the
cache positive with `interpretation_relevance_origin_conflict`. Its raw reply
selected the previous clarification source but declared no facts, corrections or
ambiguities. Two references had empty candidate lists. The domain interpreter
turns those references and unresolved previous state into ambiguity and retires
the old ambiguity with a validated correction relation. The early relevance
guard ran before that domain interpretation and could not see this real use.

The new `validated-provenance-v3` option retains `strict-v1` as default and retains
v2 behavior for historical comparisons. It keeps the unavailable-source and
unchosen-factual-origin guards before conversion. For a remaining unexplained
selection, it builds the unchanged draft and invokes the existing pure domain
interpreter. Only actual `correction` relation targets from the fully validated
decision can justify the selection. No raw choice, fact, reference or answer is
rewritten. Existing literal, scope, head, state, relation, reducer and navigation
checks still apply. Normal selections do not require this extra pure evaluation.
The caller still obtains the same draft and runs its normal authoritative path.

Alternatives rejected: silently dropping the selected source; accepting every
active ambiguity's source without proving the eventual relation; independently
reimplementing all reference/pending/topic ambiguity branches in the early guard;
and asking another model to judge or repair the response. None is needed to prove
this precise provenance relationship. Caching a second interpretation result or
changing the runtime return contract is unnecessary for this bounded repair.

There are no schema migrations, new persisted DTO fields, evidence changes,
prompt changes, extra model calls or byte/token/deadline increases. v3 retains
v2's check of actual clarification output size instead of internal metadata.
One additional pure interpretation is possible only for unexplained selected
sources. Its latency impact has not been measured; no performance claim is made.

Fixed positive/negative tests cover implicit pending ambiguity, empty-reference
ambiguity, unavailable or unretired sources, invalid corrections/current literals,
head conflicts and unchanged prior state. Exact original history/candidate input
and complete published-outline digest reproduce the Clarify18 failure in strict
and v2; v3 produces the existing CLARIFY with the original choice and validated
correction. This is not a new Run or successful final answer. It remains
insufficient to answer the user's complete final question. Further paid evaluation
of this repair alone would not prove the missing quality benefit and is not
scheduled. Interpreter self-contained-question choices and generation omissions
remain separate responsibilities; promotion still requires real final answers.
