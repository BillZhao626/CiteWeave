# ADR0086: explicit request modes with origin-derived history selection

Status: real Development control rejected; retained opt-in, default off. 2026-10-20.

## Problem and actual cause

Reference21 real Interpreter replies independently declared topic_relation,
dependency and relevant_sources while providing no inherited facts/references or
correction use. All15 actual input history-fact catalogues were empty. A complete
current question could therefore select an old source and require a rewrite that
cannot exist. The domain correctly refused. Validated-provenance-v3 replay still
rejects the QUIC final with rewrite_required and TCP with return-provenance failure;
removing the early guard would not recover an answer. Historical raw outputs and
Run states are immutable.

## Decision

Add explicit `relevance-mode-v1`, default off and selectable only for the existing
navigation-v7 Development runner. It changes the versioned wire Schema, system
prompt and pure representation adapter. It does not repair a legacy reply.

The two top-level fields are the exact current turn_task and a discriminated
request union:

- independent: no inherited fact. Current exact facts, state put and corrections
  remain expressible. An explicit shift/continue relation retains the distinction
  between an independent retrieval query and a legal current-only state correction.
  The relation is required; an omitted field cannot silently retire old state.
  Shift with correction still fails under the original domain rule.
- contextual: at least one exact history/state fact binding, optional exact current
  reference mention, continue/return, current facts and authorized state actions.
  Historical source selection derives from actual fact origins and explicit state
  correction targets; no separate unused-source declaration can be emitted.
- clarify: nonempty typed missing/competing/intent/pending ambiguity. Competing
  candidates must be distinct and may have exact current or historical origins;
  ambiguity within the current question cannot be erased merely because the
  historical catalogue is empty. Pending requires real active ambiguity state.
  It cannot carry documentary navigation, resolved mutations or a final answer.

The existing RelevanceRouteOnlyDraft/domain/reducer still validate exact current
literals, catalogued historical signals, source availability, complete provenance
groups, K, Scope/version/head, state identity, correction closure, strict rewrite
fidelity and authorized navigation. The pure adapter uses these existing paths;
it does not guess a mode, choose a referent, inherit original_question as a fact,
delete an invalid declaration or convert failed old raw into new success.

The model Schema binds inherited choices to the exact supplied catalogue; with no
available typed fact the contextual branch is structurally impossible. Runtime
semantic validation remains authoritative if a provider ignores that Schema.
The raw new wire is returned for receipts, preserving the actually declared mode.
Prior v10/v12 wire and captured user payload/validation remain unchanged.

## Alternatives and limits

More wording variants were rejected after v12 protected-runtime regression.
Passing unused sources, converting required to none, or inventing a history signal
would hide invalid proposals. Removing only relevant_sources leaves impossible
required/return cases. A mandatory uncalibrated Judge, extra model phase, larger
token/time limits, framework migration or retrieval expansion do not address this
contract error and are not introduced.

This is a representation constraint, not semantic proof: a model can still call a
genuine missing antecedent independent or request unnecessary clarification. The
initial three-branch implementation would also have lost legal current-only
corrections; review found this before freezing or dispatch, and explicit relation/
corrections were retained and tested. Independent review additionally found that
current-only competing candidates could not be represented and that relation had
an implicit default; both require repair before the final frozen checks. Do not
narrow authorized semantics to make a simpler candidate appear successful.

## Validation and promotion

The initial29 mode-boundary tests and219 focused contract checks passed before the
additional review findings. These intermediate results are retained. Final repair
passes35 mode tests and all nine gates33:1,940 backend tests,495 exclusions including
the two protected-label readers,74 frontend tests and two existing dependency
warnings. All737 gate-input file hashes remain identical throughout those gates.
Gate32 passed before the fixes and is explicitly not the final source gate. Tests
include true history reference, missing/competing antecedents, current persistence,
current-only correction/replace, partial correction group closure, inactive values,
legal return, invalid origins/literals/Scope/head/corrections and K overflow.
Fifteen captured real inputs construct new requests changing only system/schema.
The final r3 maximum38,956bytes/41,004 conservative input accounting fits the
unchanged65,536/100,000 limits, output2048. New r3 receipts preserve earlier attempts.
All15 legacy replies fail the new Schema, as required;
no replay-created Run or model call follows. Old v10/v12 bytes/outcomes are protected.

Complete engineering gates, independent review and a preregistered bounded real
answer comparison are required before advancement. Runtime alone, schema exclusion
or successful CLARIFY does not qualify. Require final-task/necessary-aspect gains,
no protected answer/support/runtime regression and bounded actual cost. Failures
stay recorded and Champion stays active. This small nonblind Development control
does not certify Human, Independent Test or formal release.

## Actual frozen comparison outcome

Pair22 executed all three complete multi-turn histories per arm at frozen
f247e15; both processes exited0 and all441 product/script/prompt hashes remained
unchanged. The only experimental bundle is the Interpreter system, wire Schema
and representation adapter; initial user data apart from output_schema and all
other configuration are fixed. Actual downstream routes/Packs/history differ.
Twenty-six Provider calls completed without retry, Judge or Agent. This is not
an isolated Prompt efficacy result.

Baseline has1ACCEPTED/1BLOCKED/1UNKNOWN, candidate2ACCEPTED/1UNKNOWN. Nonblind
AI task quality changes from1PARTIAL/2FAIL to2PARTIAL/1FAIL, with no taskPASS;
aspects1PASS/1PARTIAL/6UNSURE become4PASS/1PARTIAL/3UNSURE out of8 each. All53
actual nonempty lines have separate own-bound Claim Support assessments. Failed
aspects remain in the denominator and Human remains pending.

TCP's final Interpreter now validates, but retrieval then times out before any
generation; no actual answer recovery is proved. QUIC's final arithmetic and
rules are correct, but its prefix falsely calls consistent bit rules conflicting
and over-refuses type inference; three key lines lack citations. Cache preserves
the exception/SHOULD but withdraws a previously correct direct conditional answer.
These protected semantic regressions reject advancement despite fewer Interpreter
failures. Keep Champion/defaults, stop wording variants, and do not run full33 on
this unstable candidate. Product estimates0.03884884/0.07673028CNY are not an
invoice or comparable performance win. Exact TCP timeout attribution remains a
separate local diagnostic, with no larger limit or paid retry inferred.

## Operational impact retained

No business schema/Alembic migration, API type change, immutable source/index
mutation, default activation or publication. Existing contracts retain identity;
new Run/candidate/configuration captures record the explicit new contract. Existing
grant and every subcap, including exhausted Agent pilot, apply before dispatch.
No Provider retry, extra output quota or automatic historical Run re-execution.
