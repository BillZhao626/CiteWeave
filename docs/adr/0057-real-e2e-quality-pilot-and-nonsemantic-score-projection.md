# ADR 0057: finite real E2E quality pilot and explicit layout score projection

Date: 2026-10-16. Status: accepted for exposed Development diagnostics only.

The Owner supplied a new finite authorization: at most 44 logical executions,
180 generation/interpreter/Agent requests, 44 Judge requests, CNY50 conservative
reservations, eight generation requests per logical task, and eight hours after
first paid dispatch. Historical balances and UNKNOWN requests are excluded.

Use the existing upload/ingestion, durable Conversation runtime, AgentService,
Provider ledger, campaign journal and Evaluation Core. A local orchestration
adapter freezes 33 baseline cases and eight single-turn pool60 candidates, with
eight baseline cases serving as the initial smoke, without a second execution.
The implementation deliberately narrows Judge admission to 30 requests, within
the existing CampaignGrant contract. It does not enlarge that contract.
Multi-turn fixed user prefixes become actual sequential product turns; every
new model response is recorded. A failed prefix blocks dependent target turns.
These newly generated histories must not be confused with original fixed-prefix
benchmark executions or controlled single-turn comparisons.

For comparable single-turn candidates, reuse only the baseline's actual validated
USE_ORIGINAL generation intent with empty history/state and the exact original
question. The existing explicit `RuntimePolicy.reviewed_interpretation` seam
revalidates the derived DTO; the harness records its real request provenance and
correctly labels its first/only paid phase as generation. No Gold or new rewrite
is supplied. Compare all non-Pack messages and generation parameters exactly;
ineligible or differing pairs remain visible as noncomparable. Baseline runs
still perform their own real paid interpretation. This avoids a second random
Interpreter decision becoming an uncontrolled experimental factor.

The default RC interpretation/refusal/answer contracts and pool20 remain unchanged.
Agent A13-2048/ClosureTools is explicitly enabled only inside the owned experiment.
Its existing four-decision, six-tool and byte-budget limits remain effective.
All sends retain the existing global unresolved-outcome campaign lock.

MQTT scoring gains a separate `mqtt-nonsemantic-margin-score-projection-v1`.
Exactly 45 diagnosed numeric label occurrences in ten original Gold ranges are
individually matched to their PDF SHA, block, offsets, quote SHA and left-margin
geometry. Nine physical pages were rendered and inspected. Only those pieces
are excluded from the derivative scoring requirement; the remaining body must
have complete exact Child membership. Original PDF, Gold ranges, hashes and
product canonical/index contents remain untouched. The derivative is provisional
and receives no inherited Human approval. Strict and derivative scores remain
separate.

Alternatives: waiting for all Human Gold approvals would unnecessarily block an
expressly authorized provisional pilot; generic digit stripping/fuzzy matching
could erase semantic numbers; changing the parser would alter product identities;
rebuilding an evaluation platform would add no actual answer evidence. Those
alternatives are rejected for this task.

Migration impact: none. No durable schema, production defaults, release, push,
tag, merge or publication. All raw data, credentials and local review artifacts
stay ignored. New labelled loopback services preserve the historical 35
containers/21 volumes stopped. Review delivery must retain complete denominators,
actual answers/messages/tools, blank Human forms and five portable formats.
