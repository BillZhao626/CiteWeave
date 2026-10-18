# ADR0066 — Opt-in published outline navigation with independent query ranks

Status: experimental, defaults off; authored diagnostics only until fresh model execution.

One search phrase can miss separate conditions in a compound technical question.
Restricting a BGE diagnostic to the first20 children of a published clause also
lost a later MUST statement. The text was indexed: RFC9293 section3.5 has79/79
content spans represented through published partition descendants. Neither a
missing-index nor a page-fallback diagnosis is supported by that observation.

Add an explicit relevance-v8 / navigation-v1 candidate. The existing Interpreter
request receives authorized, current-READY, verified published section/clause/annex
titles. Titles are untrusted locators, never answer evidence or instructions.
Offer at most512 aliases in a64KB metadata projection, retaining omission counts;
fairly interleave documents. The application keeps exact immutable bindings,
node identities and content membership hashes separately from the model projection.
The model may select at most3 offered aliases with distinct short ASCII search
queries. The same node may serve distinct question components. Original question,
scope, history, intent facts, ambiguity and correction guards remain authoritative.
No evaluation case IDs, Gold, answer rules or fixed protocol sections enter this path.

Revalidate every selected node against its captured artifact and content hash.
Map its original spans to actual published children through ChildSpan membership,
including partition descendants without promoting structural confidence. Search
all indexed members up to512; reject an oversized node before vector/model work
rather than silently choosing a prefix. Dense/BM25 each retain the original five
scope predicates plus an explicit child-ID predicate, limit40. Verify actual hit
payloads against PostgreSQL. RRF selects20 per query, BGE evaluates at most60
pairs total. Keep scores/ranks query-local, then round-robin their ordered results;
never compare raw BGE scores from different queries. Existing whole-atom Pack
selection,6400chars/2048BGE-token bounds, exact citations and durable validation
remain in force. An empty route selection uses the existing scoped retrieval path.

Use a separate evaluation-navigation-components-v1 observation with actual route
branches, local fusion/pools/BGE and interleave stages. Do not fabricate global
legacy RRF ranks. Reuse the existing immutable Pack/context verifier and existing
HUMAN_REVIEW_DELTA_PACK. No new evaluation platform, provider call phase, business
schema, migration, infrastructure, tool registry, default activation or publication.

Alternatives: another global vocabulary tweak has no universal improvement in
the retained diagnostics; full-clause stuffing violates current context limits;
Gold-directed runtime routing would invalidate development evidence. Increasing
budgets or hiding missing clauses would not establish answer quality.

Authored nonblind navigation-mechanism07 completed six real local retrieval Packs,
without paid calls, model routing or generation. It recovered HTTP/3 setting rules,
the QUIC stream-ID formula and TCP simultaneous-open MUST text. TCP no-ACK state
transition/data delivery remained incomplete. Native exact-range counts are not
semantic coverage: a Pack may contain relevant rules without every frozen native
range. Attempts04(logging API),05/06(Qdrant context-manager misuse) remain failed.
Owned UUID database/eight-index cleanup and unchanged source/root journal verified.
The isolated candidate passed73 boundary tests; applied candidate79 focused tests
passed. Fresh Interpreter selections, complete answers and generalization still
require actual runs; formal Human and independent Test remain pending.
