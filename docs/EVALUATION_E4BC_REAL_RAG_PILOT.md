# E4BC real RAG Development Diagnostic — 2026-10-10

PARTIALLY_VERIFIED / PILOT_STOPPED. A distinct9-turn experiment admitted2 turns:
1 ACCEPTED,1 UNKNOWN,7 NOT_RUN,0 other failed executions. It is not a completed
semantic benchmark. No UNKNOWN retry, E2 restart, paid Judge or real Agent occurred.
The follow-up was planned against a new Accepted predecessor but never dispatched.

Source candidate2cfee0a and the saved certificate/configuration bind the run.
Manifest SHA256:
`7ae4d4f2ecfcc196b1f02536536e1856fd81bff5bee1a7b7f979c4f4e60e2b48`.
Raw receipts are ignored under `.runtime/evaluation/e3/e4bc-20261010/pilot-02/`.
The original E2 experiment remains1ACCEPTED/1UNKNOWN/66NOT_RUN with its original
manifest, receipts, costs and denominator. The two experiments are never pooled.

| Planned task | Result | Actual calls / explanation |
|---|---|---|
|e2-normative-must|ACCEPTED|Interpretation and Generation completed; durable answer/citations read back.|
|e2-combine-partials|UNKNOWN|Interpretation completed; validation raised conversation_context_overflow before Generation; KNOWN_RESULT_NOT_ACCEPTED.|
|Remaining7, including genuine follow-up|NOT_RUN|Batch stopped at the first UNKNOWN; no invented output or answer score.|

All6 source PDFs used the unchanged production ingestion path and achieved durable
PostgreSQL READY plus exact external child verification. Counts: RFC2119=77,
RFC3339=627,NIST=27,USGS=124,RFC2616=6735,RFC9111=206; total7796. E5/BGE ran
locally on CUDA with saved weight/tokenizer identities. Length warnings293>256
and1249>512 are retained; local model truncation limits are not full-text semantic
verification. A late stale heartbeat was fenced after RFC2616 READY; it did not
change the durable result or admit a stale write.

Interpretation → dense/BM25 → RRF → pool → BGE → Pack → Generation → physical
validation → PostgreSQL publication used the existing Runtime. The accepted MUST
answer contains2 proposed units and4 actual generation excerpts,2 cited. Physical
citations validate2/2; this proves authorized identity/spans, not semantic support.
The complete finite MUST conjunction survives dense/union/RRF, then disappears
at RRF→pool; BGE/Pack/actual context retain0 complete groups. This repeats the
historical finite cutoff observation, without establishing a population rate,
ranking optimum or calibrated semantic correctness.

The partial-response case reached dense40/BM2540/RRF68/pool20/BGE20/Pack46
observed candidates or spans. Generation-context observation is unavailable,
not an empty successful context. The validation-stage overflow precedes any
Generation phase or output. The saved trace proves the bounded-context rejection;
the exact rejected assembled byte count was not persisted and is NOT_MEASURED.
No raised byte ceiling, reduced evidence selection or changed Prompt was used to
force a successful answer. Existing exact-boundary overflow tests remain relevant.

Actual3 physical calls all completed transport and durable Provider Phases:
4370 input tokens,180 output tokens,8192 reserved output tokens. The phase-based
estimate is0.00433736CNY, conservative reservation0.074276CNY; actual bill
UNAVAILABLE. The combined ceiling was20CNY, maximum12 new turns/24calls; unused
budget is not permission to resume the stopped batch. Fresh official
[DeepSeek pricing](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) was
saved and matched the pinned rate revision. Requested/observed alias is
deepseek-flash; the official served-version alias is DeepSeek-V4.1-Flash.
Backend revision is NOT_PINNABLE. No newer runtime identity is inferred from it.

`receipt-audit.json` verifies all3 request hashes, response hashes, stream text,
UUID-derived call IDs, durable phase bindings, reservation token limits and the
append-only journal chain. These saved readbacks were captured before cleanup;
the removed UUID database is not presented as a later live verification.

Attempt01 remains an engineering failure:6 READY imports, then binding-list
serialization failed before budget creation and before any admitted turn/call.
Its9 tasks are NOT_RUN, not failed answers. The reproduced defect was repaired and
tested before attempt02. Failed receipts and intermediate projections remain;
only final projection-04 is the delivery. Final adapter metrics6-e4bc-pilot and
evaluation-e4bc-rubric@3 do not retrospectively certify or overwrite earlier views.

New UUID-scoped canonical hashes require explicit physical rebinding. All physical
blocks, character boxes, pages, source/parser identities and literal offsets were
compared exactly excluding scope UUIDs. Seven positive-evidence Gold copies have
new *-e4bc-bind1 versions and updated evidence refs; two empty-positive proposals
retain v1. Reference answers, questions, scopes,19 aspects and61 ranges are retained.
`source-rebinding.json` records each original and derived identity. Original6v1/
3E4A proposals remain immutable. These new copies are PROVISIONAL, not approvals.

Owned UUID databases and exact attempt collections were removed;264 original
collection configurations/counts match. The business PG was never started or
queried. Resource restoration is documented in final readiness; historical
DB_RECOVERY_PARTIALLY_VERIFIED is unchanged. Human Gold0, Human Assessment0,
Judge0, pairs0; no formal semantic aggregate or benchmark certification is claimed.
