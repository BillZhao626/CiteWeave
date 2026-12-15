# Mechanism problem register

2026-12-15. This register starts from M1/R1 closure, not the earlier RFC32 milestone.
Assessments inherited from those closures are implementer assessments, not
independent Human/Judge certification. Physical identity, needle coverage,
semantic sufficiency, answer correctness and durable publication are separate.

The zero-call entry is `python -m benchmarks.research_diagnosis`; state replay is
`python -m benchmarks.research_state_replay`; PG replay is
`python -m benchmarks.research_services_probe`. Full arguments and local receipts
are indexed in [run handover](RESEARCH_GIT_AND_RUN.md).

## C-B01 · P0 · Authority, selection, use and publication

**Failure.** M1 Memory Strict is frozen at 2/4→2/4, all-parent Strict 3/6→3/6.
Old L01/16 Run `610ff00f-4f48-4757-92d0-bb3209b6deaa` was published but failed to
apply the offered source-bound `pytest xfail(strict=False)`. Its Interpreter
declared shift/none with no source or state use. The original value was available;
the earliest failure was selection, before Writer.

The later exact-old-wire baseline selected restoration but invented an unoffered
navigation alias, so validation rejected it. The first decision-first version
still chose no state. The one repaired development output, Run
`a3ff83c3-2c21-4aa9-ac2f-d7313cd926db`, restored the original key and published the
False-based answer. This local success did not improve a frozen parent.

**Source and trace.** [History authority](../src/citeweave/conversation_history_pg.py),
[role decode](../src/citeweave/state_use_contract.py),
[restoration](../src/citeweave/state_restoration.py),
[decision organization](../src/citeweave/decision_context.py),
[M1 full result](M1_MEMORY_CLOSURE.md). Private positions:
`product-candidate-final-20261212/validation/L01/turn-16` and
`cw01-closure-20261213/positions/DEV-L01-16` under the existing Memory runtime root.

**Proved / open.** Seven original declarations replay through the guards; the
sealed correct declaration also validates against the original context. The
False restoration keeps `release_gate.pytest_xfail_strict`. This proves a legal
route exists. It does not establish reliable autonomous selection or new model use.
Authored False/0/disabled lifecycle controls pass separately; they are not model
trials. No Memory-off causal comparison was performed in M1.

**Negative result / effect.** Lexical recall and decision-first organization do
not establish a general weighting policy. Available state can still become an
"unknown setting" answer. More recall is not the identified repair at L01/16.

**Reproduce / falsify.** Run state replay and inspect `available_state`, actual
`state_uses`, validated query, proposed delta and original outcome separately.
Reject the selection hypothesis if source-bound correct selections do not change
Writer input/use, or if improvements disappear with matched repeated wires.

## C-B02 · P0 · Preserve task and distinguish identity from value

**Failure.** Frozen H3 withdraws a state correctly, yet the published technical
answer denies that there was a setting to withdraw. In the real L01 continuation,
withdrawal publishes; the following return/status question is rejected and remains
UNKNOWN. The latter is not a Provider-UNKNOWN event and must remain in the denominator.

**Earliest boundaries.** A state target used for invalidation is an identity, not
an inherited old value. Current `intent_context` and `generation_user_content`
project selected history, facts and active state, but do not provide a distinct
validated operation-effect receipt to Writer. That projection omission is
observable; its causal contribution to the wrong denial still needs a new Writer
control. Earlier condition loss during rewrite is a separate boundary: retaining
the complete raw Turn does not guarantee retaining every condition in the selected
query or task projection.

**Source and trace.** [Interpretation invariants](../src/citeweave/conversation_interpretation.py),
[generation projection](../src/citeweave/generation_context.py),
[intent context](../src/citeweave/conversation_evidence.py),
[role contract](../src/citeweave/state_use_contract.py).
Use M1 `CW-H3` in both arms and `GUI-L01-continuation/repair-v1` for actual
questions, role declarations, state and complete published answers. The new
replay retains `topic_return_provenance_required`, `navigation_alias_not_offered`
and `rewrite_required` as distinct stops.

**Negative result / effect.** Do not restore an old value to make withdrawal
readable; do not turn historical state events into semantic facts. Existing
mutually exclusive roles prevent stale revival but do not guarantee a useful
explanation of the transaction. Users may repeat already supplied settings or
receive contradictory explanations despite correct stored state.

**Reproduce / falsify.** Compare the raw question, declared task, selected query,
state role, accepted delta and actual Writer user content. Under a fixed legal
withdrawal, add only its validated effect projection in a future Writer control.
If this does not remove false denial without reviving values or leaking objects,
reject the projection hypothesis. See E2; no new state service is proposed.

## C-B03 · P1 · Local evidence improvement is not whole-answer improvement

**Failure.** ASY05's exposed sentence repair improves necessary aspects 2/3→3/3.
The frozen eight-parent cohort remains 7/8 Strict while aspects fall 20/21→18/21;
the separate three-parent cohort stays 1/3 while aspects fall 7/10→3/10. Publication
falls 8/8→7/8 and 3/3→1/3. Cohorts and mechanism versions must not be pooled.

**Source and trace.** [R1 result and denominators](R1_RETRIEVAL_RESULT.md),
[sentence extension](../src/citeweave/source_corridor_sentence.py),
[bounded paragraph candidate](../src/citeweave/ranked_paragraph_context.py),
[actual selection](../src/citeweave/evidence_selection.py).
R1 positions `ASY05/baseline-fixed-intent`, `ASY05/sentence`, `RR02/*` contain
exact wires, raw output/terminal and immutable evidence. The seven PG Pack
reassemblies are exact; all four length terminals are re-proved without ledger writes.

**Earliest failure / open hypothesis.** For ASY05, a source continuation is lost
before Writer; physical sentence completion recovers it. Other tasks lose a
different condition or terminate during generation. RR02's two arms have an
identical Writer request but different output/publication; no retrieval treatment
can be assigned that output difference. More context is a plausible noise or
utilization factor, not a proved universal cause.

**Negative result / effect.** Two/three additional ranked paragraphs did not
increase cohort necessary-group coverage. Stop increasing arbitrary paragraph
count. Current atom relevance/noise ratios and exhaustive MRR/nDCG are unassessed.

**Reproduce / falsify.** The diagnosis reports every stage and actual request hash.
Use same-wire repeats and source-complete controls (E1/E3). Reject a packing benefit
if only local group presence rises, complete published Strict does not, or any
protected parent regresses.

## C-B04 · P0 · Admit the necessary condition, not just a relevant passage

**Failure.** RC02 asks about an ordinary child failure versus SystemExit. The
prohibition on adding tasks is BM25 rank 3 / BGE rank 9, with `seed_count_limit`
and no seed admission. It is absent from baseline, mechanism-1 and mechanism-2
actual Packs and Writer evidence. Baseline wrongly applies the normal waiting
case's permission to the failure case. Mechanism-1 reaches a 4096-token length
terminal; the exposed mechanism-2 answer refuses the missing point and remains partial.

**Per-group path.** The prohibition survives BM25/fusion/full BGE/Top-10 and first
loses admission at seed selection, remaining absent after expansion. A different
RC02 group about post-completion exception aggregation is absent even from the
full ranked pool. These are different failures; neither permits a blanket
"reranker failed" explanation. All three actual Pack sizes are 31/38/41 atoms and
1331/1621/1753 BGE proxy units. The two-paragraph admission cap can bind before
the overall token envelope is full.

**Source and trace.** [Structural retrieval](../src/citeweave/structural_retrieval.py),
[selection](../src/citeweave/evidence_selection.py),
[paragraph admission](../src/citeweave/ranked_paragraph_context.py),
R1 `positions/RC02/{baseline,mechanism-1,mechanism-2}` and their hashed
`runs/*/retrieval/*.json`, actual `provider/*/request.json` and terminal files.

**Oracle / limitation.** Candidate-only append reaches 3/4 groups, still incomplete.
Reading the complete immutable PG source constructs a 10-atom, 515-BGE replacement
Oracle with all 4/4 frozen groups inside the old envelope. It uses frozen labels,
replaces the old Pack and has no new Writer answer. It is a feasibility bound;
it is neither a deployable selector nor proof of semantic sufficiency.

**Negative result / effect.** Increasing seed counts, replacing old evidence or
adding arbitrary third paragraphs lacks demonstrated protected end-to-end gain.
The product can confidently answer the opposite condition with authentic citations.

**Reproduce / falsify.** Run archived-rank diagnosis plus PG reassembly. Compare a
strong equal-budget query-focused baseline, task obligations and the source Oracle.
Reject E1 if necessary source-supported conditions still do not yield complete
published answers, or if the selector needs Gold wording/unbounded source reads.

## C-B05 · P1 · Local citation closure and source support

**Failure.** RC03 correctly distinguishes the two restic destination paths and
provides usable ls/find advice. Local E25/E26 support stops before the relevant
continuation; related examples elsewhere in the actual Pack do not make that local
citation fully supporting. Missing the literal word "verbatim" is not by itself
an answer error. A true path, legal quote offsets and entailment answer different questions.

**Source and trace.** R1 `positions/RC03/{baseline,mechanism-1}`; their full
published answers, citation spans, source `restic v0.17.3` and Pack are unchanged.
[Source corridors](../src/citeweave/source_corridors.py),
[citation construction](../src/citeweave/answering.py),
[durable revalidation](../src/citeweave/conversation_evidence_pg.py).

**Earliest failure / controls.** Discovery-path group coverage falls from complete
BGE to seed/Pack, while the useful example is available elsewhere. The exact
physical citation check is not a semantic repair. An append-only candidate bundle
reaches 3/3 groups at 2287 BGE, exceeding the ordinary 2048 envelope; the separate
PG-source replacement Oracle needs 6 atoms / 379 BGE. This contrast motivates
selection under constraints, not a blind global capacity increase.

**Negative result / effect.** Do not manufacture a Strict failure from omitted
terminology, or credit global Pack presence as local claim support. Cross-page
tails need source identity, adjacency and complete conditions; proximity alone
does not establish entailment.

**Reproduce / falsify.** Read the entire answer, then each local quoted span, then
the rest of the Pack and original source. Report answer correctness, necessary
conditions, local support, elsewhere support and physical identity separately.
Reject a citation repair that only moves labels or enlarges ranges without
covering the actual assertion and its conditions.

## C-B06 · P1 · Resource, environment, semantic and publication failures

**Actual preparation controls.** Docker was initially unavailable. After it was
opened, the two verified existing containers restarted with different dynamic
ports; the old temporary campaign DB was absent and Qdrant contained zero
collections/aliases. The original configs and seals were not edited. A hash-checked
existing D-drive snapshot was restored into one temporary owned database for source
checks; no dump was exported. All four versions are READY and index rows PUBLISHED,
but the four bound Qdrant collections return 404. Report this as index unavailability,
not Dense Recall=0. Existing E5/BGE/index identities are recorded in the private receipt.

**Writer.** Four archived raw responses prove finish_reason=length, DONE and matching
usage. Output caps are 4096; three receipts use all 4096 as reasoning tokens. The
fourth records 3777 reasoning tokens. A received SSE terminal does not prove HTTP
iterator EOF. No old UNKNOWN is resent or changed into a business success.

**Acceptance.** For native Run `cf92709d-3aff-438f-8657-25bbe8cd1ae8`, four original
seeds plus three derived anchors were mistaken for too many original seeds.
Current code revalidates the same native text/Pack on restored PG; preceding code
rejects it. Disabled candidate and cap=2 still reject. This is a real adapter
control; it does not supply semantic grading or create the absent Acceptance.
The native text hash is `32e8df701d63344dad4b7ec78adc4f4182d194e5994bb6df8a20b805768b3774`.

**Agent boundary.** The retained historical CONNECT control records a working set
of 29548 bytes versus 32000−4096=27904 available. This preparation checks that
archived arithmetic/provenance; it does not re-run an Agent or claim autonomous gain.
Tool receipts, bytes, model tokens and final publication are separate budgets.
[Working-set enforcement](../src/citeweave/agent_closure.py),
[runtime](../src/citeweave/agent_runtime.py),
[terminal proof](../src/citeweave/evaluation/foundation/terminal_rejection.py),
[transaction](../src/citeweave/conversations.py).

**Reproduce / falsify.** Use the three safe diagnostics and the source-restore
helper. A future experiment must pass index/PG/budget preflight first. Replace only
one layer at a time: raw native output, evidence input or validation adapter. Reject
an alleged semantic fix if it merely changes infrastructure availability or bypasses
scope/source validation. Never remove failed or unpublished planned positions.
