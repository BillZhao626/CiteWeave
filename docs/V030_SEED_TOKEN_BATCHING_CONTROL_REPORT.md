# Exact seed-token prefetch: actual controlled retrieval

Status: DEFAULT_OFF / PRE_SELECTION_BINDING_INCOMPLETE / RELEASE_NO_GO, 2026-10-19.

Navigation-v6 adds exact token-count prefetch to the otherwise unchanged experimental v5 retriever. It keeps every source/quote/anchor and byte/atom/token/deadline bound. See ADR0075. No Generator, paid Provider, Judge, Human submission, independent Test or publication ran in this stage.

The applied implementation passed116 meaningful navigation/selection controls, including exact Pack and candidate-state equality, forced token rejection and unforeseen-prefix acquisition, cache/planning bounds, actual-count validation/error propagation, state isolation, no speculative Pack construction and actual navigation trace integration. The private prototype remains a separately retained earlier attempt; it is not substituted for the applied source.

Full gate22 passes all nine configured checks:1792 backend offline tests,495 deselected including the two protected-content readers,74 frontend tests and two existing dependency warnings. These checks do not prove answer quality or release GO.

## Actual whole-retrieval comparison

All36 actual prior navigation turns run both arms:72 recorded executions. Odd positions execute v5 then v6; even positions execute v6 then v5. Each uses its original English queries, source scope/immutable versions and pinned local models. All8 READY sources and7546 indexed children are verified. No Gold enters runtime retrieval; exposed reference counting occurs only after terminal cleanup.

Baseline v5 completes36/36; batch v6 completes35/36. The failed batch position1 reaches the existing2-second binding/selection budget after2.156seconds of binding, before the batched selector begins. Exact deeper causality (cold cache, memory or other state) is NOT_DETERMINED. It remains FAILED; it is not retried, filled from baseline, or relabelled as accepted. The earlier terminal shorthand COLD is clarified in a separate hash-bound receipt.

All35 complete paired positions have identical committed selector inputs: original snapshot, ordered candidates, real anchors/parents/span membership, original atom text/offset/pages and selection options. Their entire Pack objects and prompt strings are equal, not merely citation counts. Actual candidate-state maps also match for all35 pairs: selection reason, rank, canonical anchor and Evidence membership. No added/removed span or changed candidate selection state is claimed as an answer improvement.

For those35 equal-input complete pairs, measured selector count() invocations fall403to35 (median11to1). Median instrumented selection duration is437ms versus141ms. These are local selector-stage samples, not complete product E2E latency or an overall reliability winner. The product ContextTokenizer can split one count() invocation into several HTTP requests, and ModelGateway may retry; this corpus experiment did not capture actual HTTP attempt totals, so do not call403to35 an HTTP reduction. The separate earlier9 authored pinned-Tokenizer controls did directly record64to14 local HTTP requests. Do not merge those denominators.

This run does not show improved runtime success:36/36 baseline versus35/36 batch. Earlier v5 runs with5or8 timeouts have different environment/instrumentation conditions and cannot be used to manufacture a new paired reliability comparison. The remaining pre-selection binding cost must be diagnosed and repaired without expanding the2-second limit.

## All planned states

COMPLETE means local retrieval and strict source/component observation finished. No row below has a generated final answer or formal semantic PASS.

| Position | Source execution | Actual turn | First arm | Baseline v5 | Batch v6 | Exact input / whole Pack for completed pair |
|---:|---|---|---|---|---|---|
| 1 | final-validation-02 | cw-primary-tcp-version-source-identity | v5 | COMPLETE | FAILED:TimeoutError | NOT_AVAILABLE: batch failed before selector |
| 2 | final-validation-02 | cw-primary-h3-goaway-retry | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 3 | final-validation-02 | cw-primary-h3-early-response | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 4 | final-validation-02 | cw-primary-h3-content-length-exception | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 5 | final-validation-02 | cw-primary-h3-control-stream | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 6 | final-validation-02 | cw-primary-h3-push-credit-safety | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 7 | final-validation-02 | cw-primary-h3-0rtt-settings | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 8 | final-validation-02 | cw-primary-h3-settings-unknown-reserved__T2 | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 9 | final-validation-02 | cw-primary-h3-settings-unknown-reserved | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 10 | final-validation-02 | cw-primary-quic-amplification-pto | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 11 | final-validation-02 | cw-primary-quic-reset-directions | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 12 | final-validation-02 | cw-primary-quic-final-size | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 13 | final-validation-02 | cw-primary-quic-stream-limit__T1 | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 14 | final-validation-02 | cw-primary-quic-stream-limit__T2 | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 15 | final-validation-02 | cw-primary-quic-stream-limit | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 16 | final-validation-02 | cw-primary-quic-migration-confirmation | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 17 | final-validation-02 | cw-primary-quic-stream-order | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 18 | final-validation-02 | cw-primary-quic-latency-guarantee | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 19 | final-validation-02 | cw-primary-quic-rtt-sample | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 20 | final-validation-02 | cw-primary-quic-pto-calculation | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 21 | final-validation-02 | cw-primary-quic-probe-window | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 22 | final-validation-02 | cw-primary-quic-0rtt-replay-business | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 23 | final-validation-02 | cw-primary-quic-post-handshake-auth | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 24 | final-validation-02 | cw-primary-tcp-zero-window__T2 | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 25 | final-validation-02 | cw-primary-tcp-zero-window | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 26 | final-validation-02 | cw-primary-tcp-simultaneous-open | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 27 | final-validation-02 | cw-primary-tcp-effective-mss | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 28 | final-validation-02 | cw-primary-cache-auth-stale | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 29 | final-validation-02 | cw-primary-cache-must-understand | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 30 | final-validation-02 | cw-primary-cache-qualified-no-cache | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 31 | final-validation-02 | cw-primary-mqtt-receive-quota | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 32 | final-validation-02 | cw-primary-mqtt-expiry-separation | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 33 | develop-12 | cw-primary-h3-control-stream | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 34 | develop-12 | cw-primary-quic-rtt-sample | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 35 | develop-12 | cw-primary-quic-key-discard-recovery | v5 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |
| 36 | develop-12 | cw-primary-tcp-zero-window | v6 | COMPLETE | COMPLETE | IDENTICAL / IDENTICAL |

## Reference metrics and missing assessments

Scorable matched historical targets cover26/27 positions: both arms57/90 exact reference ranges and45/75 reference aspects; governance position1 is missing because the batch arm failed. The4 recent develop12 targets match at12/14 ranges and10/12 reference aspects. The numerator/denominator are identical across the two arms because their complete Packs match. They are not Human coverage scores, do not prove valid alternatives absent, and do not cover all33 final tasks. D3 original-question/sender-Gold mismatch and prefix inputs are explicitly excluded only from target reference counting; actual runs remain in all36 planned records.

Existing source-quality tradeoffs are unchanged: the current control-stream Pack contains its independent DATA rule but omits flow-control SHOULD; RTT cap support is present but local min_rtt text is missing. Earlier actual generated answers remain untouched. New quality effectiveness is NOT_MEASURED because Generator NOT_SENT. Do not use these local retrieved Packs as answers the user saw.

## Trace and identity limits

Runtime source425 files are byte-identical before and after the experiment. The original unified-exec handle14032 was no longer available when terminal status was inspected; actual process enumeration found no live control process. Complete comparison and database/index cleanup receipts independently prove the finite run reached its terminal path. Original OS exit status is NOT_AVAILABLE, not fabricated zero. No evaluation or Provider request was restarted because the handle expired.

A later cleanup check found Docker Desktop and the matched model-owner09 processes absent; causeNOT_DETERMINED. The initial cleanup-attempt failure and diagnosis are retained. Docker Desktop was restored, historical39 container states and all27 volumes matched, and only the two exact owned root containers were briefly started for read-only empty PG/index checks. They were stopped afterward. Current resource-final06 proves ownedUUIDDB0/collections0/no model listener, all41 containers stopped/all27 volumes retained/historical39 unchanged; Desktop is left running. Historical database recovery remains PARTIALLY_VERIFIED.

Private receipt root `.runtime/evaluation/release-quality-20261017` contains `seed-batch-retrieval-control-12` with all72 execution states, raw Packs before observation, partial failure routes, actual BGE inputs/results, source/snapshot manifests, selection input commitments and timing records. `seed-batch-control12-terminal.json`, its binding-cause clarification, post-terminal reference counts and `resource-review-final-06.json` bind this report. Source PDFs and raw quote/context materials stay Git-ignored, not in this tracked report.

Additional read-only Agent audit reconstructs the historical persistent-congestion failure from the actual serialized request:52 anchors were actually sent; the proposed valid-looking UUID was not among them, while its document version was in the requested scope. Historical DENIED remains unchanged and no unauthorized evidence was returned. The normalized receipt does not expose the exact PG subcause. `agent-unobserved-anchor-causal-audit-01.json` retains the exact actual rows/proposal/request SHA. Any future observed-anchor preflight must revalidate current authorization and must not downgrade real authorization failures, widen scope, add tools/decisions or invent an ID. No Agent repair was installed here.

Same persistent authority/journal remains110 logical admissions/294 generation-related reservations/90 Judge reservations,354 COMPLETED/30 historical KNOWN_NOT_SENT,39 pilot reservations and CNY31.611830 reserved/invoice unavailable. No balance/grant reset or paid dispatch. The original full33 pair28/33then32/33 remains GateAFAIL, Human0/HUMAN_PENDING, Judge semantic calibration absent and independent Test NOT_RUN with no authorized entry per Owner. No personnel or Test-entry re-request blocks Development.

Next: diagnose exact immutable-geometry binding costs and preserve evidence completeness under current limits, then run bounded real Development E2E and deliver complete actual-answer review. Batching alone does not close necessary-aspect coverage, Agent quality or final frozen33x2 gates. Defaults remain off; no business schema change or publication.
