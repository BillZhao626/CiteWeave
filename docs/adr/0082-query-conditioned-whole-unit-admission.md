# ADR 0082: Optional query-conditioned whole-unit admission

Status: REJECTED after fixed-input control19; prototype removed from product.

## Cause and boundary

Claim16's migration candidate recalled the prerequisite atoms in its original
20-child pool, then lost their whole unit before BGE because earlier children
filled the 20-unit allowance. This is unit admission ownership. Expiry's separate
loss after BGE at the unique-anchor limit is outside this change.

A fixed-input one-unit-per-child proposal failed to recover the migration unit
and was rejected. A provider-free query-conditioned proposal recovered it within
20 units, but displaced 242 old unit occurrences over 36 routes. One of 12
positions lost four previously cited atoms in its proposed pool. These are
regression risks, not evidence of improved answers.

## Decision

Offer explicit `whole-unit-bm25-v1` admission alongside unchanged default
`recall-order-v1`. Group only original immutable atoms intersecting already
recalled children. Keep existing paragraph/conjunct eligibility, identifiers,
24-atom/1600-character bounds and complete source/geometry validation. Rank all
eligible whole groups with existing BM25 and the actual admitted composed query;
stable discovery order breaks ties. Offer at most 20 to unchanged BGE body-token
checks. Do not refill after token rejection or increase model pairs, Pack limits,
timeouts or source scope. Log dropped identities and the admission revision.

The tested prototype setting and CLI were explicit; its run manifest records the setting. Query
admission is reused for BGE. Its earlier validation time counts toward binding
preparation, so bounded failures remain observable. No Gold, aspect labels or
target IDs enter the algorithm. No schema migration or index rebuild is needed.

## Alternatives and validation

Increasing unit/model/Pack budgets would change the experiment constraints and
is rejected here. Child fairness already failed. A new learned router or framework
is unsupported by ownership evidence. BM25 relevance is only a finite proposal.

Before paid generation, compare complete actual source-validated Packs on fixed
captured routes, retaining every failure and checking old correctly cited clauses.
Only a preregistered same-condition real-answer comparison can justify promotion;
retrieval membership or engineering checks alone cannot. Stop this candidate if
full Packs fail to repair the demonstrated loss or damage protected evidence.

## Actual disposition

All 12 baseline branches completed. Only seven of 12 query-admission branches
completed; five failed under the unchanged binding budget. All 24 planned states
are retained. In position6, the new Pack lost the original normative requirement
to discard Session State when the connection is closed and the expiry interval
has passed, replacing it with ancillary material. No paid generation was sent.

The candidate therefore fails runtime and protected-evidence gates. Do not
iterate another admission route or enlarge/reassign budgets to salvage it.
Full uncommitted prototype bytes, patch, base identity and hashes were retained
under ignored control19/rejected-source before exact restoration of the Champion.
This ADR records the experiment; no new setting or CLI mode is shipped.
