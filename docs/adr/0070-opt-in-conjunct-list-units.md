# ADR 0070 — Opt-in conjunct-list units

Status: accepted for controlled Development retrieval, 2026-10-18. Default off;
answer-generation effectiveness remains unverified.

The second frozen RTT run accepted an answer with the wrong sampling permission.
Its actual retrieval trace shows that the colon introducer and the first condition,
ending in `and`, were rejected by the terminal-punctuation heuristic. The second
condition was eligible and entered the final Pack. Original source membership and
the failure are preserved independently of Gold and later repairs.

Add an explicit Boolean `conjunct_lists` option to the existing navigation unit
retriever; enabling it requires the existing unit profile. Within one complete
immutable published parent, join literal adjacent bullet items connected by a
trailing English `and` or `or`, including their directly adjacent colon introducer.
Preserve every original Evidence/Span ID and original order. Never invent an item,
skip an intervening atom, rewrite a quote, cross a document version, or read Gold,
case identity or question text to form these groups. Independent bullet obligations
stay separate. A missing continuation remains unfinished and unavailable.

Keep existing whole-unit limits: at most 24 atoms/1600 characters and measured BGE
body eligibility. Oversized groups are rejected whole. The published-node scope
and 512-child route admission checks, at most 60 reranker pairs, six selected units,
64 seed atoms/3200 characters/1024 token proxy and 96 final atoms/6400 serialized
characters/2048 token proxy are unchanged. No wider seed or final budget is implied.

Derived units use content-addressed parent/member identities. An unchanged group
retains its ID and therefore its deterministic score tie break; a joined group has
different membership and naturally a different ID. Internal candidate/Pack traces
declare `navigation-conjunct-units-v1`. Durable anchors still refer to actual
published children, and additional exact parent atoms remain explicitly siblings.
The existing default path keeps its previous unit identities and trace fields.

Alternatives rejected: accepting an unfinished list item alone; appending guessed
words; merging every independent obligation into one oversized section; changing
all unit IDs when the feature flag changes; increasing budgets without attributing
the loss; using question-specific keywords or Gold evidence to choose units.

Tests cover connectors, complete parent membership/order, missing continuations,
cross-version rejection, whole-group size rejection, actual child anchors and
stable unchanged identities. A provider-free native-parent replay joins the
actual introducer and both conditions into five original atoms, 269 characters.
Real local retrieval controls must retain fixed actual routes and all failed
attempts, and remain distinct from fresh Interpreter/Generator E2E. Source range
membership is not semantic answer quality. No old failed output is repaired in
place or reclassified as successful.

No business schema migration, tool registry, public API operation or default
activation. Before any paid new candidate, finish controlled retrieval, explicit
configuration/profile binding and applicable gates, then freeze a new source
identity under the same persistent grant. Real Human and isolated Test gates remain
separate and cannot be replaced by these controls.
