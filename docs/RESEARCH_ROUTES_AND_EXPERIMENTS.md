# Routes, falsifiable hypotheses and next experiments

2026-12-15. **Design only; no product mechanism implemented here.** Existing PG
events/state, immutable versions, E5/BM25/RRF/BGE, source-bound evidence, Agent
receipts and atomic Acceptance are inherited. No framework, vector store, model
replacement or new schema is required by these proposals.

## Three genuinely different routes

| Route | Mechanism and strongest comparison | Gain it could explain | Cost / reason to reject |
|---|---|---|---|
| A · Improve the existing projection/selection chain | Preserve full question and typed state roles; choose among existing legal state/source candidates. Compare unchanged `combined`/legacy-context baseline and a query-focused, equal-budget passage heuristic | L01 legal state not selected; necessary high-ranked RC02 condition not admitted | Small changes, but another ordering prompt can repeat M1's null result. Reject without full answer/publishing gain |
| B · Task-driven evidence assembly | Represent requested aspects, conditions, exceptions, version and evidence obligations; select complementary immutable bundles under existing capacity. Compare strong query-focused selection, source-window selection and equal-budget diversity/coverage heuristics | Necessary conditions and exceptions are complementary, unlike independent relevance scores | Errors in obligation extraction, omitted aspects, Gold leakage and source read cost. A weighted set-cover objective is a candidate, not a guarantee of entailment |
| C · Selective reacquisition / sufficiency check | If a declared obligation is unsupported, permit at most one scoped second lookup or one bounded source read; independently inspect final claims before Acceptance | RC02 aggregation absent from the complete ranked pool; failure despite a complete input; citation support gaps | Extra calls, delay, false abstention and feedback amplification. Compare an equal-total-budget single-pass baseline; no infinite repair loop |

An alternative worth retaining is a simpler source-window reader for small,
explicitly scoped technical sections. It may beat a larger Agent when the complete
authorized rule set fits. The 515/379/491-BGE source Oracles establish input
feasibility for three exposed cases, not that the reader works or that a whole
source should always be supplied.

None of these routes makes normal semantic history a source of business authority.
Do not install DSPy, GraphRAG or a new vector database to test the hypotheses.
MIPRO informs downstream credit assignment; it does not justify optimizing local
prompt scores or using the confirmation set as training data.

## Memory-specific choices

| Choice | Inherited / proposed boundary | Discriminating test |
|---|---|---|
| Existing mutually exclusive roles | `inherit_value`, `restore_value`, `replace_target`, `invalidate_target`; original IDs/source/keys and reducer guards remain | Correct declaration vs no declaration on the same authoritative context. False/0/disabled are values; withdrawn aliases remain unavailable |
| Decision separated from materialization | Already partly implemented by role decoding into proposed facts/delta; Acceptance alone materializes durable state | Hold the same accepted operation fixed. Test whether a machine-validated effect receipt helps Writer describe withdrawal without inheriting the old value |
| Task-relevant state projection | Candidate: project only still-legal values and identity/effect information needed by the current complete task, with exact provenance | Equal facts/roles and budget against full existing projection. Negative cases: different object, superseded value, withdrawn state and independent question |

Increasing semantic recall is not the default answer to a decision or read-stage
failure. Decision-first is retained off because M1's six frozen parents showed no
net gain. A task projection must retain the complete question, explicit unresolved
conditions and links back to events; it must not silently assign relevance or
change authority.

## E1 · First priority · Necessary-condition assembly (C-B04 / C-B05)

**Hypothesis.** With intent and source pool fixed, selecting complete condition /
exception bundles improves complete publishable answers beyond equal-budget
query-focused selection. A separate complete-source Oracle distinguishes selection
from missing acquisition and Writer utilization.

**Stage A, proposed 15 Writer calls.** Five exposed diagnostic tasks: RC02, RC03,
ASY05 and two source-checked negative/protection tasks to be specified before use.
Three inputs per task: strong unchanged/query-focused baseline, one task-driven
candidate, complete-source Oracle. Reuse the exact legal Interpreter decision and
same model/system prompt/facts/output cap. The candidate cannot inspect frozen
needle labels. The Oracle may, and is never scored as a deployable treatment.
If the negative tasks are not specified and frozen, the stage cannot start.

**Stage B, conditional 24 calls.** Only after Stage A separates a plausible cause:
six newly authored and pre-frozen parent families × two full autonomous arms ×
Interpreter/Writer. Include ordinary and insufficient-evidence protection. New
families are **not authored or frozen in this preparation**. Related asyncio tasks
count as one family for split purposes. Old exposed cohorts remain development.

**Budget proposal.** 39 new requests at most, 64k conservative input and 4096
output reservation per call, proposed new cap ¥6.30. The pinned peak/cache-miss
reservation is ¥6.269952 for the full envelope. This is an estimate under the
historical fixed Flash rate card, not authorization or a current price promise;
recheck pricing and policy before issuing any fresh grant. No old slots transfer.

**Falsifier / stop.** Stop if the Oracle still fails under matched repeats, if only
needle coverage rises, if the candidate uses Gold/source-specific answer rules,
or if any false condition, scope/version error, stale-value revival or material
ordinary regression occurs. Do not respond by adding arbitrary paragraphs.

## E2 · Second priority · State effect reaching Writer (C-B01 / C-B02)

**Hypothesis.** When the operation and legal state are already correct, an explicit
validated operation/effect projection reduces false denial or requests to repeat
known settings. This tests utilization, not memory-write admission or recall.

**Stage A, proposed 10 Writer calls.** Four source-checked tasks covering valid
False, zero, disabled and withdrawal. Two inputs each: original projection versus
the same facts plus the already validated effect/role receipt. Two additional
identical-wire baseline repetitions on the failure cases measure generation
variation. The state value is never authored into an old model response. Withdrawal
receipts identify the operation; they do not turn the withdrawn value into a fact.

The sealed correct L01 declaration is an offline state Oracle only. A new Writer
reading a different state/effect input remains a real future inference experiment.
An additional correct-state arm is required if future failures occur before a
legal operation can be held fixed; do not charge that to the projection comparison.

**Conditional confirmation.** Six pre-frozen new parent families, two full arms,
two phases = 24 further calls; proposed total 34, new cap ¥5.50 (full peak reservation
¥5.466112) under the same
historical accounting assumptions. All turns and publication outcomes count.

**Falsifier / stop.** Stop if denial persists with the correct effect, if the gain
depends on restoring withdrawn information, or if task/object identity or source
legality regresses. No new semantic-memory store is warranted by this hypothesis.

## E3 · Third priority · Evidence sufficiency × Writer budget (C-B03 / C-B06)

**Hypothesis.** A subset of failures is caused by non-use or reasoning-budget
termination even after necessary conditions are available, rather than by retrieval.

**Proposed 32 Writer calls.** Four diagnostic tasks, including one legitimately
unanswerable task, × two evidence inputs (original vs source-complete) × two
output caps (4096 vs 8192) × two exact-wire repetitions. Same DeepSeek Flash,
thinking level, system prompt, facts, question, state and source scope. Randomize
paired order; record cache/usage and every length terminal. Changing output cap is
one factorial factor, not a retrospective repair of an old score.

Proposed fresh cap ¥6.20; conservative input limit 64k and highest output 8192.
Reserving that highest output for all 32 calls costs at most ¥6.193152 under the
locked historical peak card; the specified mixed-cap factorial reserves less.
Prices must be revalidated. A correct complete-source answer at 8192 does not
prove a deployable packing method or meet a release gate. A retained failure with
complete evidence weakens a retrieval-only explanation. If all variants fail,
stop this path and retain the negative result; do not switch models implicitly.

## Shared measurement and acceptance protocol

The machine-readable [experiment specification](../benchmarks/research_experiments.json)
is a **NOT_RUN specification**, not a dispatcher. All three proposed budgets are
alternatives/separately gated stages, not a combined approved allocation.

1. Verify checkout, source hashes, PG state, physical index contents and tokenizer
   identities. Check requests are independently authorized; never open a sealed
   launcher or ledger. Keep one attempt identity and no automatic resend of UNKNOWN.
2. Freeze task families, necessary aspects, condition/exception/source criteria,
   rights/exposure, forbidden claims and denominators before any candidate run.
   Split by family and keep development, exposed confirmation and new confirmation
   results separate. A self-authored label is not independent Human evidence.
3. Save actual raw question, Interpreter wire/output, role binding, selected query,
   full ranked pool, seed, Pack, full Writer wire/output, terminal/usage and actual
   Acceptance. Do not substitute an Oracle, Gold or an unpublished draft for a Final.
4. Score separately: necessary-aspect correctness, claim-level local support,
   elsewhere support, source/state legality, full published parent Strict,
   publication rate, material errors, actual cost and latency. Keep all planned
   failures/UNKNOWN/unexecuted positions in denominators. Report actual usage,
   BGE proxy and reservations with their own units.
5. For any eventual candidate, require at least two net-improved independent frozen
   parents, non-regression of necessary aspects/support, no material ordinary
   regression or forbidden state/source behavior, and acceptable measured cost /
   latency. A small diagnostic win permits confirmation, not default promotion.
   Failed gates mean HOLD/REJECT; no automatic new iteration, M2/R2 or merge.
