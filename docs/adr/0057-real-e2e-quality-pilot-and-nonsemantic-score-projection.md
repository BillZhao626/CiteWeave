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

## Actual Judge preparation recovery

Twelve v1 Judge inputs exceeded the existing 32k-token ceiling before reservation
or send. Citation geometry appeared twice in authorized excerpts. A separate
`judge-geometry-elision-v2` removes only `boxes` audit coordinates from Judge
excerpts. Exact quote text, source/version, offsets, hashes and the full actual
generation `prompt_json` remain. Removed values and paths are retained; restoring
them must equal the original structure. Original plans/inputs remain immutable;
the v2 evidence artifact and plan version are distinct. This does not revise Gold,
Rubric, output segmentation or any product acceptance rule.

The recovery reopens the same validated hash-chained CampaignBudget and grant;
no money, task, request or deadline resets. It only scores immutable actual
receipts after owned product execution and database cleanup. Its guard checks
the frozen original sources/receipts, its own source and the original deadline;
there is no new business database operation. Only previously unsent BLOCKED
slots are eligible; already sent INVALID/UNKNOWN slots cannot be reissued.

The first v2 call consumed the 4096-token output allowance, produced INVALID
structured scoring and the existing transport classifier recorded UNKNOWN
(`llm_output_length`). The unresolved-outcome guard stopped further paid work.
Eleven original BLOCKED positions, all previous INVALID attempts and the new
UNKNOWN reservation remain. No retry or budget recovery was attempted.

Alternatives were raising input/output budgets in place, sending silent truncated
contexts, or omitting blocked positions. Those would change frozen execution
semantics or hide missing assessments. The explicit reversible audit projection
addresses input inflation only; it does not claim to fix Judge output length or
calibration. Future finite validation requires a new reviewed scoring protocol
and applicable authority. Migration/default/publication impact remains none.
