# ADR 0110: Validate exclusive Agent read windows at the typed boundary

Status: Local correction. No new product answer or release promotion.

## Observed counterexample

The two actual quality55 CONNECT executions used authorized, previously observed
HTTP/3 anchors. Their failing native read proposals supplied both a nonzero
`adjacent_children=2` and `forward_children=16` (Q1) or `14` (Q2). Both fields
passed the original typed arguments and sent JSON Schema. The physical reader
then raised `agent_context_window_ambiguous`; the ordinary CoreConflict adapter
classified it as DENIED / `tool_scope_denied`, so the Agent correctly stopped on
what appeared to be an authorization denial.

An exact local replay seeded only earlier actual OK receipts, checked each
observed atom against a fresh owned restore of the Q1 dump, and reproduced both
complete public denial results. The first internal failure in both cases was
`agent_context.py`'s exclusive-window guard, after successful scope and anchor
checks. This proves a general argument-contract/classification defect, not an
out-of-scope source request. It does not prove that a corrected model would choose
the required TCP passage or produce a complete answer.

## Decision

`ResearchSpanArguments` rejects simultaneous nonzero windows. Its generated JSON
Schema adds two `anyOf` object branches: either the adjacent radius is zero or
the forward count is zero. An omitted property keeps its existing zero default;
both zero remains a valid exact-anchor read. `NeedSpanArguments` inherits the same
typed validation and schema. The existing strict JSON/schema boundary returns
INVALID_ARGUMENT before database access or need/source binding; it does not pick,
rewrite, merge or execute either requested window.

The existing DENIED classification and immediate stop remain intact for actual
scope failures. No generic exception-handler change is needed. The physical
exclusive-window guard remains defense in depth. Valid field names, defaults,
canonical DTO bytes, integer strictness and every read/decision/tool limit remain
unchanged. No Prompt, evidence Anchor, scope, ranking or context-capacity change.

The official [DeepSeek Tool Calls documentation](https://api-docs.deepseek.com/guides/tool_calls/)
lists object, enum and anyOf in its supported schema vocabulary. We use `anyOf`
rather than introducing `oneOf`, `not` or conditional keywords. The current client
still uses ordinary chat completions; this change does not enable strict beta or
change endpoints. Documentation support and local schema checks do not establish
remote acceptance or model adherence; no paid request was made for this repair.

## Alternatives, migration and validation

Rejected: choosing one window automatically, accepting a combined larger window,
weakening source checks, converting all DENIED results to recoverable errors,
adding a retry, or editing the Prompt around the specific CONNECT question.

No database, API type, Alembic, historical receipt, Gold, score or financial
migration. Tool-schema hashes change naturally for configurations exposing these
arguments; prior execution artifacts remain frozen. Rollback restores the prior
argument class without altering historical outcomes.

Authored controls cover every bounded integer/default combination, invalid types
and limits, inherited need schemas, pre-database rejection, unchanged valid DTO
bytes, and the existing finite loop. The two original illegal proposals are
locally replayed with the new INVALID_ARGUMENT classification. Zero Provider,
GPU, Qdrant or ledger operations; no claim of real answer recovery.

The quality55 Q1/Q2 actual read-call inventory contains one valid single-window
proposal and the two invalid double-window proposals. The valid proposal retains
identical canonical parsed DTO bytes. Both invalid proposals now return
`INVALID_ARGUMENT` / `tool_arguments_invalid` before any database access, citation
admission or need binding. This is argument compatibility, not equality of the
entire Provider request: the generated function schema intentionally changes.
